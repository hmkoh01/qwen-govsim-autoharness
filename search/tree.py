from __future__ import annotations

import hashlib
from dataclasses import asdict
from typing import Any

from GO.critic.evidence_schemas import canonical_json
from GO.mutation import MutationResult, MutationStatus

from .schemas import EvaluationStatus, HypothesisNode, MutationAttemptRecord, SearchStopReason, TrainEvaluationRecord


class TreeIntegrityError(ValueError): pass
class EvaluationIntegrityError(TreeIntegrityError): pass


class HypothesisTree:
    def __init__(self, tree_id: str, search_config_hash: str):
        self.tree_id, self.search_config_hash = tree_id, search_config_hash
        self.root_node_id: str | None = None
        self.nodes: dict[str, HypothesisNode] = {}
        self.mutation_attempts: list[MutationAttemptRecord] = []
        self.evaluations: list[TrainEvaluationRecord] = []

    def create_root(self, verifier_id: str, source_artifact_ref: str) -> HypothesisNode:
        if self.root_node_id is not None or self.nodes: raise TreeIntegrityError("tree already has a root")
        node=HypothesisNode(verifier_id,verifier_id,None,0,source_artifact_ref,None,created_sequence=0)
        self.nodes[node.node_id]=node;self.root_node_id=node.node_id;return node

    def get_node(self,node_id:str)->HypothesisNode:
        try:return self.nodes[node_id]
        except KeyError as exc:raise TreeIntegrityError("unknown node") from exc

    def record_train_evaluation(self,node_id:str,evaluation_id:str,heuristic:float|None,*,num_episodes:int|None,
                                survival_rate:float|None,mean_survival_months:float|None,
                                verifier_failure_rate:float|None,status:str=EvaluationStatus.EVALUATED.value)->TrainEvaluationRecord:
        node=self.get_node(node_id)
        if status==EvaluationStatus.EVALUATED.value and (heuristic is None or isinstance(heuristic,bool) or not 0<=heuristic<=1):
            raise EvaluationIntegrityError("evaluated heuristic must be within [0,1]")
        if status!=EvaluationStatus.EVALUATED.value and heuristic is not None:raise EvaluationIntegrityError("non-evaluated node cannot have heuristic")
        candidate=(evaluation_id,heuristic,num_episodes,survival_rate,mean_survival_months,verifier_failure_rate,status)
        if node.train_evaluation_id is not None:
            existing=(node.train_evaluation_id,node.train_heuristic,node.train_num_episodes,node.train_survival_rate,node.train_mean_survival_months,node.train_verifier_failure_rate,node.evaluation_status)
            if existing==candidate:return next(item for item in self.evaluations if item.node_id==node_id)
            raise EvaluationIntegrityError("canonical train evaluation cannot be overwritten")
        record=TrainEvaluationRecord(len(self.evaluations)+1,node_id,*candidate)
        self.evaluations.append(record)
        node.train_evaluation_id=evaluation_id;node.train_heuristic=heuristic;node.train_num_episodes=num_episodes
        node.train_survival_rate=survival_rate;node.train_mean_survival_months=mean_survival_months
        node.train_verifier_failure_rate=verifier_failure_rate;node.evaluation_status=status
        self.validate_invariants();return record

    def record_mutation_result(self,parent_node_id:str,result:MutationResult)->MutationAttemptRecord:
        parent=self.get_node(parent_node_id)
        if result.parent_verifier_id!=parent.verifier_id:raise TreeIntegrityError("mutation parent provenance mismatch")
        proposed=(result.status,result.failure_stage,result.failure_code,result.child_verifier_id,result.admitted,result.mutation_is_noop,result.artifact_path)
        for old in self.mutation_attempts:
            if old.mutation_id==result.mutation_id:
                prior=(old.status,old.failure_stage,old.failure_code,old.child_verifier_id,old.admitted,old.mutation_is_noop,old.artifact_path)
                if prior==proposed:return old
                raise TreeIntegrityError("mutation ID was replayed with different content")
        created=duplicate=False
        if result.status==MutationStatus.SUCCESS.value and result.admitted and result.child_verifier_id and not result.mutation_is_noop:
            child_id=result.child_verifier_id
            if child_id in self.nodes:duplicate=True
            else:
                child=HypothesisNode(child_id,child_id,parent_node_id,parent.depth+1,
                    f"{result.artifact_path}/refiner/generation/candidate_verifier.py",result.mutation_id,
                    created_sequence=len(self.nodes))
                self.nodes[child_id]=child;parent.child_node_ids.append(child_id);created=True
        record=MutationAttemptRecord(len(self.mutation_attempts)+1,result.mutation_id,parent_node_id,result.status,
            result.failure_stage,result.failure_code,result.child_verifier_id,result.admitted,result.mutation_is_noop,
            created,duplicate,result.artifact_path)
        self.mutation_attempts.append(record);parent.pull_count+=1;parent.selected_for_refinement_count+=1
        self.validate_invariants();return record

    def eligible_nodes(self)->tuple[HypothesisNode,...]:
        return tuple(sorted((n for n in self.nodes.values() if n.evaluation_status==EvaluationStatus.EVALUATED.value and n.train_heuristic is not None),key=lambda n:n.node_id))

    def search_stop_reason(self)->str|None:
        return SearchStopReason.HEURISTIC_ONE.value if any(n.evaluation_status==EvaluationStatus.EVALUATED.value and n.train_heuristic==1.0 for n in self.nodes.values()) else None

    def validate_invariants(self)->None:
        if self.root_node_id is None or self.root_node_id not in self.nodes:raise TreeIntegrityError("exactly one root is required")
        roots=[n for n in self.nodes.values() if n.parent_node_id is None]
        if len(roots)!=1 or roots[0].node_id!=self.root_node_id:raise TreeIntegrityError("exactly one root is required")
        for node in self.nodes.values():
            if node.node_id!=node.verifier_id or node.pull_count<0 or len(node.child_node_ids)!=len(set(node.child_node_ids)):raise TreeIntegrityError("node identity/count invariant failed")
            if node.evaluation_status==EvaluationStatus.PENDING_EVALUATION.value and node.train_heuristic is not None:raise TreeIntegrityError("pending node has heuristic")
            if node.evaluation_status==EvaluationStatus.EVALUATED.value and (node.train_heuristic is None or not 0<=node.train_heuristic<=1):raise TreeIntegrityError("evaluated node has invalid heuristic")
            if node.parent_node_id is not None:
                if node.parent_node_id==node.node_id or node.parent_node_id not in self.nodes:raise TreeIntegrityError("invalid parent")
                parent=self.nodes[node.parent_node_id]
                if node.node_id not in parent.child_node_ids or node.depth!=parent.depth+1:raise TreeIntegrityError("parent/child relation is inconsistent")
            for child_id in node.child_node_ids:
                if child_id not in self.nodes or self.nodes[child_id].parent_node_id!=node.node_id:raise TreeIntegrityError("child relation is inconsistent")
            seen=set();current=node
            while current.parent_node_id is not None:
                if current.node_id in seen:raise TreeIntegrityError("cycle detected")
                seen.add(current.node_id);current=self.nodes[current.parent_node_id]
            pulls=sum(1 for attempt in self.mutation_attempts if attempt.parent_node_id==node.node_id)
            if pulls!=node.pull_count or node.selected_for_refinement_count!=node.pull_count:raise TreeIntegrityError("pull count disagrees with unique mutation attempts")

    def snapshot(self)->dict[str,Any]:
        return {"tree_id":self.tree_id,"root_node_id":self.root_node_id,
            "nodes":[self.nodes[key].to_dict() for key in sorted(self.nodes)],
            "mutation_attempts":[asdict(x) for x in self.mutation_attempts],
            "evaluations":[asdict(x) for x in self.evaluations],"selection_count":0,
            "search_config_hash":self.search_config_hash}
    def canonical_json(self)->str:return canonical_json(self.snapshot())
    def state_hash(self)->str:return hashlib.sha256(self.canonical_json().encode()).hexdigest()
