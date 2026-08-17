from __future__ import annotations
import hashlib,json,os,shutil,uuid
from pathlib import Path
from GO.critic.evidence_schemas import canonical_json
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter,ProductionEvaluationAdapter
from GO.protocols.production_training_v2 import *
from GO.search.production_recovery import selector_rng_hash
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters
from GO.search.tree import HypothesisTree

class ProductionBootstrapV2IntegrityError(RuntimeError):pass
SEARCH_DIR_NAME=production_tree_id(Path(__file__).resolve().parents[2]).removeprefix("sha256:")
ELIGIBLE_SEEDS=(1000,1002,1003,1006,1007,1008,1009)
def read(path):return json.loads(Path(path).read_text(encoding="utf-8"))
def sha_file(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def h(value):return hashlib.sha256(canonical_json(value).encode()).hexdigest()
def _node(path):return type("Node",(),{"source_artifact_ref":str(path),"verifier_id":ROOT_VERIFIER_ID})()

def bootstrap_documents(workspace:Path,overrides:dict|None=None):
 w=Path(workspace).resolve();o=overrides or {};source=w/"GO/verifiers/root/verifier.py";protocol=w/"GO/protocols/fishery_synthesis_train_v2.json";freeze=w/"GO/protocols/fishery_synthesis_train_v2_freeze.json";cert_path=w/"GO/protocols/fishery_synthesis_train_v2_root_carry_forward.json";admission=o.get("admission_path",w/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json");evaluation=w/"GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e"
 provenance=read(protocol);frozen=read(freeze);cert=read(cert_path)
 if provenance!=production_provenance_manifest(w) or h(provenance)!=production_provenance_hash(w) or frozen.get("precomputed_tree_id")!=production_tree_id(w) or frozen.get("status")!="FROZEN_BEFORE_EXECUTION":raise ProductionBootstrapV2IntegrityError("V2 protocol/freeze mismatch")
 try:
  artifact=ProtocolBoundVerifierArtifactAdapter(protocol_version=PROTOCOL_VERSION,provenance_hash=production_provenance_hash(w),tree_id=production_tree_id(w),context_schema_version=CONTEXT_SCHEMA_VERSION,static_validator_version=STATIC_VALIDATOR_VERSION,sandbox_config_hash=SANDBOX_CONFIG_HASH).resolve(_node(source),admission)
  validate_actual_root_carry_forward(w,cert);view=ProductionEvaluationAdapter().resolve(evaluation,ROOT_VERIFIER_ID)
 except Exception as exc:raise ProductionBootstrapV2IntegrityError("bootstrap approval/evaluation preflight failed") from exc
 aggregate=read(evaluation/"aggregate.json");pool=read(evaluation/"failure_pool.json")
 actual={"admission_id":read(admission)["admission_id"],"certificate_id":cert["certificate_id"],"aggregate_hash":sha_file(evaluation/"aggregate.json"),"failure_pool_hash":pool["failure_pool_hash"],"root_h":aggregate["heuristic"],"root_n":0,"failure_usage":{str(s):0 for s in ELIGIBLE_SEEDS},"evaluations_consumed":1,"mutation_starts":0,"active_runtime":ROOT_RUNTIME_DEBIT_SECONDS,"selector_seed":0,"selection_count":0}
 expected={"admission_id":"sha256:68bbeb92fc13d04bc0839694ba43f432069703cafcc660934b133cd9de374c7d","certificate_id":carry_forward_certificate(w)["certificate_id"],"aggregate_hash":ROOT_AGGREGATE_HASH,"failure_pool_hash":ROOT_FAILURE_POOL_HASH,"root_h":.475,"root_n":0,"failure_usage":{str(s):0 for s in ELIGIBLE_SEEDS},"evaluations_consumed":1,"mutation_starts":0,"active_runtime":ROOT_RUNTIME_DEBIT_SECONDS,"selector_seed":0,"selection_count":0}
 actual.update({k:v for k,v in o.items() if k in actual})
 if actual!=expected or tuple(x.seed_id for x in view.eligible_failures)!=ELIGIBLE_SEEDS or aggregate["num_episodes"]!=10:raise ProductionBootstrapV2IntegrityError("exact V2 initial state mismatch")
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0);selector_state=selector.checkpoint();rng_hash=selector_rng_hash(selector_state)
 if o.get("selector_state") is not None:selector_state=o["selector_state"]
 if selector_state.get("selection_count")!=0 or selector_state.get("config")!={"selector":"thompson","heuristic_weight":1.0,"rng_seed":0}:raise ProductionBootstrapV2IntegrityError("contaminated selector state")
 reference_identity={"schema_version":"root-evaluation-reference-v1","target_protocol_version":PROTOCOL_VERSION,"target_tree_id":production_tree_id(w),"root_verifier_id":ROOT_VERIFIER_ID,"source_protocol_version":"fishery-synthesis-train-v1","source_tree_id":PREDECESSOR["predecessor_tree_id"],"source_evaluation_id":ROOT_EVALUATION_ID,"source_aggregate_hash":ROOT_AGGREGATE_HASH,"source_failure_pool_hash":ROOT_FAILURE_POOL_HASH,"carry_forward_certificate_id":cert["certificate_id"],"evaluation_equivalence_hash":evaluation_equivalence_hash(w),"train_h":.475,"budget_evaluation_debit":1,"budget_active_runtime_debit_seconds":ROOT_RUNTIME_DEBIT_SECONDS};reference={**reference_identity,"evaluation_reference_id":"sha256:"+h(reference_identity)}
 bootstrap_identity={"tree_id":production_tree_id(w),"production_provenance_hash":production_provenance_hash(w),"root_verifier_id":ROOT_VERIFIER_ID,"v2_admission_id":actual["admission_id"],"carry_forward_certificate_id":cert["certificate_id"],"source_evaluation_id":ROOT_EVALUATION_ID,"root_h":.475,"initial_root_n":0,"failure_usage":actual["failure_usage"],"budget":{"mutation_starts":0,"max_mutation_starts":6,"evaluations_consumed":1,"max_train_evaluations":7,"active_runtime_seconds":ROOT_RUNTIME_DEBIT_SECONDS,"max_active_runtime_hours":48},"selector":{"seed":0,"config_hash":SELECTOR_CONFIG_HASH,"initial_rng_state_hash":rng_hash}}
 bootstrap={"schema_version":"production-tree-bootstrap-v2","bootstrap_id":"sha256:"+h(bootstrap_identity),"status":"COMPLETED",**bootstrap_identity}
 tree=HypothesisTree(production_tree_id(w),SELECTOR_CONFIG_HASH);root=tree.create_root(ROOT_VERIFIER_ID,str(source));tree.record_train_evaluation(root.node_id,ROOT_EVALUATION_ID,.475,num_episodes=10,survival_rate=.3,mean_survival_months=5.7,verifier_failure_rate=0.0);snapshot=tree.snapshot();snapshot["nodes"][0].update(role="PERMISSIVE_INITIALIZATION_ROOT",v2_admission_id=actual["admission_id"],source_evaluation_id=ROOT_EVALUATION_ID,carry_forward_certificate_id=cert["certificate_id"],evaluation_reference_id=reference["evaluation_reference_id"],metric_origin="CARRIED_FORWARD_ROOT_TRAIN_METRIC")
 usage={"schema_version":"failure-usage-state-v1","source_failure_pool_hash":ROOT_FAILURE_POOL_HASH,"entries":[{"seed_id":s,"usage_count":0} for s in ELIGIBLE_SEEDS],"state_hash":h(actual["failure_usage"])}
 state={"schema_version":"production-orchestrator-state-v2","status":"READY_FOR_FIRST_THOMPSON_SELECTION","tree_initialized":True,"selection_count":0,"mutation_starts":0,"completed_mutations":0,"evaluations_consumed":1,"pending_selection":False,"pending_mutation":False,"pending_child_evaluation":False,"active_runtime_consumed_seconds":ROOT_RUNTIME_DEBIT_SECONDS,"remaining_active_runtime_seconds":172800-ROOT_RUNTIME_DEBIT_SECONDS,"stop_reason":None,"next_required_action":"FIRST_THOMPSON_SELECTION"}
 docs={"provenance.json":provenance,"root_evaluation_reference.json":reference,"bootstrap.json":bootstrap,"tree_snapshot.json":snapshot,"selector_state.json":selector_state,"failure_usage.json":usage,"orchestrator_state.json":state,"selections.jsonl":"","mutation_starts.jsonl":"","mutation_results.jsonl":""}
 checkpoint={"tree_state_hash":h(snapshot),"selector_state_hash":h(selector_state),"orchestrator_state_hash":h(state),"failure_usage_state_hash":h(usage),"bootstrap_hash":h(bootstrap),"evaluation_reference_hash":h(reference),"selection_log_length":0,"mutation_start_log_length":0,"mutation_result_log_length":0};docs["checkpoint.json"]=checkpoint
 return docs

def verify_bootstrap(root:Path,expected_docs:dict):
 root=Path(root)
 if not root.is_dir():raise ProductionBootstrapV2IntegrityError("bootstrap directory missing")
 manifest=read(root/"artifact_manifest.json")
 for name,value in expected_docs.items():
  path=root/name;expected=value if isinstance(value,str) else canonical_json(value)
  if not path.is_file() or path.read_text(encoding="utf-8")!=expected or manifest["files"].get(name)!=sha_file(path):raise ProductionBootstrapV2IntegrityError(f"conflicting bootstrap artifact: {name}")
 return read(root/"bootstrap.json")
def bootstrap_v2(workspace:Path):
 w=Path(workspace).resolve();docs=bootstrap_documents(w);root=w/"GO/outputs/production_search"/SEARCH_DIR_NAME
 if root.exists():return verify_bootstrap(root,docs)|{"reused":True}
 tmp=root.parent/(".bootstrap-tmp-"+uuid.uuid4().hex[:16]);tmp.mkdir(parents=True)
 for name,value in docs.items():(tmp/name).write_text(value if isinstance(value,str) else canonical_json(value),encoding="utf-8")
 files={name:sha_file(tmp/name) for name in docs};external={"protocol":sha_file(w/"GO/protocols/fishery_synthesis_train_v2.json"),"freeze":sha_file(w/"GO/protocols/fishery_synthesis_train_v2_freeze.json"),"admission":sha_file(w/"GO/outputs/production_admissions/fishery-synthesis-train-v2/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"),"carry_forward_certificate":sha_file(w/"GO/protocols/fishery_synthesis_train_v2_root_carry_forward.json")};manifest={"schema_version":"initial-search-artifact-manifest-v1","tree_id":production_tree_id(w),"files":files,"immutable_references":external};(tmp/"artifact_manifest.json").write_text(canonical_json(manifest),encoding="utf-8")
 try:os.replace(tmp,root)
 except FileExistsError:
  shutil.rmtree(tmp);return verify_bootstrap(root,docs)|{"reused":True}
 return read(root/"bootstrap.json")|{"reused":False}
def load_protocol_tree(root:Path,protocol_version:str,tree_id:str):
 p=read(Path(root)/"provenance.json");tree=read(Path(root)/"tree_snapshot.json")
 if p.get("protocol_version")!=protocol_version or tree.get("tree_id")!=tree_id:raise ProductionBootstrapV2IntegrityError("cross-protocol tree namespace mismatch")
 return tree
