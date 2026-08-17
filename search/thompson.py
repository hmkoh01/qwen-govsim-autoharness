from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict
from typing import Any, Callable

from GO.critic.evidence_schemas import canonical_json

from .schemas import NodeSample, SelectionDecision
from .tree import HypothesisTree


class SearchConvergedError(RuntimeError): pass
class NoEligibleHypothesisError(RuntimeError): pass


def thompson_parameters(heuristic:float,pull_count:int,heuristic_weight:float=1.0)->tuple[float,float]:
    if isinstance(heuristic,bool) or not 0<=heuristic<=1:raise ValueError("heuristic must be within [0,1]")
    if isinstance(pull_count,bool) or not isinstance(pull_count,int) or pull_count<0:raise ValueError("pull_count must be a non-negative integer")
    if heuristic_weight<=0:raise ValueError("heuristic_weight must be positive")
    return 1+heuristic_weight*heuristic,1+heuristic_weight*(1-heuristic)+pull_count


def _json_state(value:Any)->Any:
    return [_json_state(x) for x in value] if isinstance(value,tuple) else value
def _tuple_state(value:Any)->Any:
    return tuple(_tuple_state(x) for x in value) if isinstance(value,list) else value
def _state_hash(value:Any)->str:
    return hashlib.sha256(canonical_json(_json_state(value)).encode()).hexdigest()


class ThompsonNodeSelector:
    def __init__(self,*,rng_seed:int=0,heuristic_weight:float=1.0,beta_sampler:Callable[[float,float],float]|None=None):
        if heuristic_weight<=0:raise ValueError("heuristic_weight must be positive")
        self.rng=random.Random(rng_seed);self.heuristic_weight=heuristic_weight
        self._sampler=beta_sampler;self.decisions:list[SelectionDecision]=[]
        self.config={"selector":"thompson","heuristic_weight":heuristic_weight,"rng_seed":rng_seed}
        self.config_hash=hashlib.sha256(canonical_json(self.config).encode()).hexdigest()

    def select(self,tree:HypothesisTree)->SelectionDecision:
        if tree.search_stop_reason() is not None:raise SearchConvergedError("train heuristic one stops refinement selection")
        eligible=tree.eligible_nodes()
        if not eligible:raise NoEligibleHypothesisError("no evaluated hypothesis is eligible")
        before=self.rng.getstate();samples=[];best_id=None;best_theta=None
        for node in eligible:
            alpha,beta=thompson_parameters(float(node.train_heuristic),node.pull_count,self.heuristic_weight)
            theta=self._sampler(alpha,beta) if self._sampler else self.rng.betavariate(alpha,beta)
            samples.append(NodeSample(node.node_id,float(node.train_heuristic),node.pull_count,alpha,beta,theta))
            if best_theta is None or theta>best_theta:best_id,best_theta=node.node_id,theta
        decision=SelectionDecision(len(self.decisions)+1,tree.state_hash(),tuple(n.node_id for n in eligible),tuple(samples),
            str(best_id),self.config_hash,_state_hash(before),_state_hash(self.rng.getstate()))
        self.decisions.append(decision);return decision

    def checkpoint(self)->dict[str,Any]:
        return {"format":"python-random-state-v1","config":self.config,"config_hash":self.config_hash,
            "selection_count":len(self.decisions),"rng_state":_json_state(self.rng.getstate())}

    def restore(self,checkpoint:dict[str,Any])->None:
        if checkpoint.get("format")!="python-random-state-v1" or checkpoint.get("config_hash")!=self.config_hash:
            raise ValueError("selector checkpoint is incompatible")
        self.rng.setstate(_tuple_state(checkpoint["rng_state"]));self.decisions=[]
        # Preserve the next audit index without fabricating prior decision records.
        count=int(checkpoint["selection_count"])
        if count:
            self.decisions=[None]*count  # type: ignore[list-item]
