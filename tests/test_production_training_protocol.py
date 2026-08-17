from __future__ import annotations
import dataclasses,json
from pathlib import Path
import pytest
from GO.protocols import *
from GO.protocols.production_training import sha

def episodes(vid="sha256:"+"a"*64,scores=None):
 scores=scores or [1]*10
 return [SeedEpisodeResult(seed,vid,score,12 if score==1 else 0,"max_rounds" if score==1 else "verifier_timeout",CONTEXT_SCHEMA_VERSION,vid.removeprefix("sha256:"),ACTING_MODEL_CONFIG_HASH,EVALUATION_PROTOCOL_HASH) for seed,score in zip(TRAIN_SEEDS,scores)]

def test_seed_manifest_and_per_seed_configs_are_frozen():
 assert TRAIN_SEEDS==tuple(range(1000,1010)) and TRAIN_SEED_MANIFEST_HASH==sha(train_seed_manifest())
 for seed in TRAIN_SEEDS:
  cfg=per_seed_evaluator_config(seed,"v");assert cfg["experiment_seed"]==cfg["env_seed"]==cfg["model_seed"]==seed
  assert cfg["max_rounds"]==12 and cfg["inject_universalization"] is False and cfg["max_retries"]==3 and cfg["context_schema_version"]==CONTEXT_SCHEMA_VERSION

def test_complete_aggregate_partial_rejection_and_failure_denominator():
 vid="sha256:"+"a"*64;value=aggregate_train(vid,episodes(vid,[1]*9+[0]))
 assert value.heuristic==.9 and value.survival_rate==.9 and len(value.episodes)==10
 with pytest.raises(ProductionProtocolError):aggregate_train(vid,episodes(vid)[:9])

def test_failure_selection_usage_score_survival_seed_and_crash_semantics():
 p="parent";history=FailureUsageHistory();selector=FailureSelector()
 failures=[EligibleFailure(p,1000,"a",.25,3,"x"),EligibleFailure(p,1001,"b",0,0,"x"),EligibleFailure(p,1002,"c",0,0,"x"),EligibleFailure(p,1003,"d",.5,6,"x")]
 history.consume_at_mutation_start(failures[2],"prior")
 first=selector.select(p,.2,failures,history);assert first.seed_id==1001
 # Selection alone (crash before start) does not consume usage.
 assert history.count(first)==0 and selector.select(p,.2,failures,history)==first
 history.consume_at_mutation_start(first,"start-1");assert history.count(first)==1
 assert selector.select(p,.2,failures,history).seed_id==1000
 tie=[EligibleFailure(p,1005,"x",0,0,"x"),EligibleFailure(p,1004,"y",0,0,"x")]
 assert selector.select(p,.2,tie,FailureUsageHistory()).seed_id==1004

def test_failure_rotation_all_once_then_second_cycle():
 p="p";items=[EligibleFailure(p,s,str(s),0,0,"x") for s in (1000,1001,1002)];history=FailureUsageHistory();selector=FailureSelector();chosen=[]
 for i in range(4):
  item=selector.select(p,.2,items,history);chosen.append(item.seed_id);history.consume_at_mutation_start(item,f"m{i}")
 assert chosen[:3]==[1000,1001,1002] and chosen[3]==1000

def write_evaluation(root,vid,context_version=CONTEXT_SCHEMA_VERSION,seed_hash=TRAIN_SEED_MANIFEST_HASH,protocol_hash=EVALUATION_PROTOCOL_HASH):
 root.mkdir();eps=episodes(vid)
 if context_version!=CONTEXT_SCHEMA_VERSION:eps=[dataclasses.replace(x,context_schema_version=context_version) for x in eps]
 (root/"episode_results.jsonl").write_text("".join(json.dumps(dataclasses.asdict(x))+"\n" for x in eps))
 agg={"evaluation_id":"eval","verifier_id":vid,"split":"train","train_seed_manifest_hash":seed_hash,"evaluation_protocol_hash":protocol_hash,"eligible_failures":[]}
 (root/"aggregate.json").write_text(json.dumps(agg));return root

def test_production_evaluation_adapter_firewalls(tmp_path):
 vid="sha256:"+"a"*64;adapter=ProductionEvaluationAdapter();assert adapter.resolve(write_evaluation(tmp_path/"ok",vid),vid).verifier_id==vid
 for name,kwargs in [("v1",{"context_version":"verifier-context-v1"}),("seed",{"seed_hash":"bad"}),("protocol",{"protocol_hash":"bad"})]:
  with pytest.raises(ProductionAdapterError):adapter.resolve(write_evaluation(tmp_path/name,vid,**kwargs),vid)
 with pytest.raises(ProductionAdapterError):adapter.resolve(write_evaluation(tmp_path/"wrong",vid),"sha256:"+"b"*64)

def test_verifier_artifact_source_and_approval_preflight(tmp_path):
 source=Path(__file__).resolve().parents[1]/"verifiers/root/verifier.py";vid=ROOT_VERIFIER_ID
 node=type("Node",(),{"source_artifact_ref":str(source),"verifier_id":vid})()
 adapter=ProductionVerifierArtifactAdapter();missing=tmp_path/"missing.json"
 with pytest.raises((ProductionAdapterError,FileNotFoundError)):adapter.resolve(node,missing)
 identity={"verifier_id":vid,"source_sha256":vid.removeprefix("sha256:"),"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"context_schema_version":CONTEXT_SCHEMA_VERSION,"static_validator_version":STATIC_VALIDATOR_VERSION,"static_validation_report_hash":"s","sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"sandbox_validation_report_hash":"b"}
 approval={**identity,"admission_id":"sha256:"+sha(identity),"schema_version":"production-verifier-admission-v1","production_tree_id":PRODUCTION_TREE_ID,"certification_status":"APPROVED","static_validation_passed":True,"sandbox_validation_passed":True,"parent_verifier_id":None,"mutation_id":None}
 path=tmp_path/"approval.json";path.write_text(json.dumps(approval));assert adapter.resolve(node,path).verifier_id==vid
 approval["sandbox_validation_passed"]=False;path.write_text(json.dumps(approval))
 with pytest.raises(ProductionAdapterError):adapter.resolve(node,path)
 bad=type("Node",(),{"source_artifact_ref":str(source),"verifier_id":"sha256:"+"0"*64})()
 approval["sandbox_validation_passed"]=True;path.write_text(json.dumps(approval))
 with pytest.raises(ProductionAdapterError):adapter.resolve(bad,path)

def test_seed_resume_requires_canonical_prefix_and_integrity():
 vid="sha256:"+"a"*64;state=SeedResumeState(vid,vid.removeprefix("sha256:"),TRAIN_SEEDS[:5],ACTING_MODEL_CONFIG_HASH,EVALUATION_PROTOCOL_HASH,CONTEXT_SCHEMA_VERSION)
 assert next_resume_seed(state)==1005
 with pytest.raises(ProductionAdapterError):next_resume_seed(dataclasses.replace(state,completed_seeds=(1000,1002)))

def test_frozen_provenance_no_placeholders_and_hash_sensitivity():
 manifest=production_provenance_manifest();validate_no_placeholders(manifest);assert PRODUCTION_PROVENANCE_HASH==sha(manifest) and PRODUCTION_TREE_ID=="sha256:"+PRODUCTION_PROVENANCE_HASH
 for key,value in [("budget",{"max_mutation_starts":7}),("failure_selection_version","v2"),("train_seed_manifest_hash","x"),("context_schema_version","v1"),("sandbox_config_hash","x"),("critic_prompt_version","x"),("refiner_prompt_version","x"),("acting_model_digest","x")]:
  changed=dict(manifest);changed[key]=value;assert sha(changed)!=PRODUCTION_PROVENANCE_HASH

def test_budget_contract_and_stop_precedence():
 assert production_stop_reason(1.0,ProductionBudgetState(6,7,48*3600))=="HEURISTIC_ONE"
 assert production_stop_reason(.5,ProductionBudgetState(mutation_starts=6))=="MUTATION_BUDGET_EXHAUSTED"
 assert production_stop_reason(.5,ProductionBudgetState(train_evaluations_started=7))=="EVALUATION_BUDGET_EXHAUSTED"
 assert production_stop_reason(.5,ProductionBudgetState(active_runtime_seconds=48*3600))=="ACTIVE_RUNTIME_EXHAUSTED"
 assert production_stop_reason(.5,ProductionBudgetState()) is None
 validate_expected_protocol_hash(PRODUCTION_PROVENANCE_HASH)
 with pytest.raises(ProductionProtocolError):validate_expected_protocol_hash("bad")

def test_production_mutation_input_adapter_provenance(tmp_path):
 vid="sha256:"+"a"*64
 parent=__import__("GO.mutation",fromlist=["VerifierArtifact"]).VerifierArtifact(vid,"source","source.py",None,"passed","admission_passed",{})
 evaluation=ProductionEvaluationView("eval",vid,str(tmp_path),tuple(episodes(vid)),())
 failure=EligibleFailure(vid,1001,"bundle",0,0,"evaluation",CONTEXT_SCHEMA_VERSION)
 with pytest.raises(ProductionAdapterError):ProductionMutationInputAdapter().build(parent,evaluation,failure)
 with pytest.raises(ProductionAdapterError):ProductionMutationInputAdapter().build(dataclasses.replace(parent,verifier_id="wrong"),evaluation,failure)
