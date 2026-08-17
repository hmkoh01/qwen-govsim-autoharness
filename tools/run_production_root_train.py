from __future__ import annotations
import hashlib,json,os,shutil,sys,time
from dataclasses import asdict
from pathlib import Path
os.environ.setdefault("HF_HUB_OFFLINE","1");os.environ.setdefault("TRANSFORMERS_OFFLINE","1")
WORKSPACE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(WORKSPACE));sys.path.insert(0,str(WORKSPACE/"govsim"))
from GO.adapters.pathfinder_compat import install as p
from GO.logging.wandb_compat import install as w
p();w()
from GO.critic import CriticEvidenceBuilder,stable_verifier_source_id
from GO.critic.evidence_builder import is_critic_eligible_episode
from GO.evaluation import RolloutEvaluator
from GO.evaluation.evaluator import aggregate_results
from GO.evaluation.seeds import SeedEntry
from GO.protocols import *

SOURCE=WORKSPACE/"GO/verifiers/root/verifier.py";CONFIG=WORKSPACE/"GO/configs/sandbox.yaml"
ADMISSION=WORKSPACE/"GO/outputs/production_admissions/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"
PROTOCOL=WORKSPACE/"GO/protocols/fishery_synthesis_train_v1.json"
IDENTITY={"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,
 "evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,
 "verifier_id":ROOT_VERIFIER_ID,"source_hash":ROOT_VERIFIER_ID.removeprefix("sha256:"),
 "production_admission_id":"sha256:629a4c8ab0812199722c4d3b596bbed3d75b6cc3b4739418295803970b232ce7"}
EVALUATION_ID="sha256:"+sha(IDENTITY)
ROOT=WORKSPACE/"GO/outputs/production_evaluations"/f"root_{ROOT_VERIFIER_ID[7:19]}"/EVALUATION_ID.removeprefix("sha256:")
def write(path,value):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text(canonical_json(value),encoding="utf-8");tmp.replace(path)
def jsonl(path,values):path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+".tmp");tmp.write_text("".join(canonical_json(x)+"\n" for x in values),encoding="utf-8");tmp.replace(path)
def preflight():
 load_frozen_protocol(PROTOCOL);ad=json.loads(ADMISSION.read_text(encoding="utf-8"))
 if stable_verifier_source_id(SOURCE.read_text(encoding="utf-8"))!=ROOT_VERIFIER_ID or ad.get("admission_id")!=IDENTITY["production_admission_id"] or ad.get("certification_status")!="APPROVED":raise RuntimeError("root admission preflight failed")
 if hashlib.sha256(CONFIG.read_bytes()).hexdigest()!=SANDBOX_CONFIG_HASH:raise RuntimeError("sandbox hash mismatch")
 ProductionVerifierArtifactAdapter().resolve(type("N",(),{"source_artifact_ref":str(SOURCE),"verifier_id":ROOT_VERIFIER_ID})(),ADMISSION)
def validate_contexts(rollout):
 count=0
 for path in (rollout/"contexts").glob("*.json"):
  value=json.loads(path.read_text(encoding="utf-8"));count+=1
  if set(value)!=V2_FIELDS or value.get("schema_version")!=CONTEXT_SCHEMA_VERSION or any(x in value for x in ("condition","agent_id","round_index","attempt_index","seed","evaluation_id","sandbox_pid")):raise RuntimeError("non-V2 runtime context")
 return count
def main():
 preflight();ROOT.mkdir(parents=True,exist_ok=True);write(ROOT/"evaluation_provenance.json",{**IDENTITY,"evaluation_id":EVALUATION_ID,"production_tree_id":PRODUCTION_TREE_ID,"status":"INCOMPLETE"});write(ROOT/"seed_manifest.json",train_seed_manifest())
 factory=ProductionSandboxedVerifierFactory(SOURCE,ROOT_VERIFIER_ID,CONFIG,ADMISSION);episodes=[];started=time.perf_counter();reused=[]
 for seed in TRAIN_SEEDS:
  checkpoint=ROOT/"seed_checkpoints"/f"seed_{seed}.json";seed_root=WORKSPACE/"GO/outputs/pe_seed_runs"
  if checkpoint.exists():
   item=json.loads(checkpoint.read_text(encoding="utf-8"));required={**IDENTITY,"seed_id":seed,"experiment_seed":seed,"env_seed":seed,"model_seed":seed,"context_schema_version":CONTEXT_SCHEMA_VERSION,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH}
   if any(item.get(k)!=v for k,v in required.items()):raise RuntimeError(f"seed {seed} checkpoint provenance mismatch")
   episodes.append(item["episode"]);reused.append(seed);continue
  one_id=f"p{seed}"
  salvage=WORKSPACE/"GO/outputs/s1000_seed_1000" if seed==1000 else None
  evaluator=RolloutEvaluator(output_root=seed_root,episode_runner=(lambda *_:(salvage,json.loads((salvage/"run_summary.json").read_text(encoding="utf-8")))) if salvage and salvage.exists() else None)
  result,_,one_root=evaluator.evaluate_verifier(factory,ROOT_VERIFIER_ID,"train",profile="full",max_rounds=12,seeds=[SeedEntry.paired(seed)],evaluation_id=one_id)
  episode=result[0].to_dict();rollout=one_root/"rollouts"/f"seed_{seed}";target=ROOT/"rollouts"/f"seed_{seed}"
  if episode["terminal_reason"]=="runner_error":raise RuntimeError(f"seed {seed} evaluation infrastructure failure: {episode.get('failure_detail')}")
  if target.exists():raise RuntimeError("immutable rollout target already exists")
  shutil.copytree(rollout,target);contexts=validate_contexts(target)
  summary=json.loads((target/"run_summary.json").read_text(encoding="utf-8"));events=Path(summary.get("events_path",""))
  if events.exists():shutil.copytree(events.parent,target/"original_govsim")
  record={**IDENTITY,"seed_id":seed,"experiment_seed":seed,"env_seed":seed,"model_seed":seed,"context_schema_version":CONTEXT_SCHEMA_VERSION,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"sandbox_profile":"admission","sandbox_config_hash":SANDBOX_CONFIG_HASH,"episode":episode,"context_count":contexts,"completed":True}
  write(checkpoint,record);episodes.append(episode);write(ROOT/"progress.json",{"status":"INCOMPLETE","completed_seeds":[x["seed_id"] for x in episodes],"next_seed":seed+1 if seed<1009 else None,"active_runtime_seconds":time.perf_counter()-started})
  print(canonical_json({"completed_seed":seed,"terminal_reason":episode["terminal_reason"],"survival_months":episode["survival_months"],"next_seed":seed+1 if seed<1009 else None}),flush=True)
 if len(episodes)!=10:raise RuntimeError("partial evaluation cannot finalize")
 episode_objects=[]
 from GO.evaluation.schemas import EpisodeResult
 for x in episodes:episode_objects.append(EpisodeResult(**x))
 aggregate=aggregate_results("train",episode_objects);active=sum(float(x.get("runtime_seconds") or 0) for x in episodes)
 aggregate_value={**aggregate.to_dict(),"evaluation_id":EVALUATION_ID,"verifier_id":ROOT_VERIFIER_ID,"split":"train","profile":"full","max_rounds":12,"source_hash":IDENTITY["source_hash"],"production_admission_id":IDENTITY["production_admission_id"],"protocol_version":PROTOCOL_VERSION,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"production_tree_id":PRODUCTION_TREE_ID,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,"evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH,"context_schema_version":CONTEXT_SCHEMA_VERSION,"acting_model_config_hash":ACTING_MODEL_CONFIG_HASH,"active_runtime_seconds":active,"status":"COMPLETE"}
 jsonl(ROOT/"episode_results.jsonl",episodes);write(ROOT/"aggregate.json",aggregate_value)
 builder=CriticEvidenceBuilder();pool=[];eligibility=[]
 for x in episodes:
  eligible=is_critic_eligible_episode(x["terminal_reason"],x["survival_months"],12,"full");eligibility.append({"seed_id":x["seed_id"],"terminal_reason":x["terminal_reason"],"survival_months":x["survival_months"],"episode_score":x["episode_score"],"eligible_for_critic":eligible,"eligibility_reason":"eligible production failure" if eligible else "full success or ineligible terminal"})
  if eligible:
   bundle=builder.build(ROOT,x["seed_id"],split="train",write_artifact=True);target=ROOT/"evidence"/f"seed_{x['seed_id']}";target.mkdir(parents=True,exist_ok=True);write(target/"critic_evidence_bundle.json",bundle.to_dict())
   pool.append({"parent_verifier_id":ROOT_VERIFIER_ID,"seed_id":x["seed_id"],"episode_score":x["episode_score"],"survival_months":x["survival_months"],"terminal_reason":x["terminal_reason"],"evidence_bundle_hash":bundle.sha256(),"evidence_count":len(bundle.evidence_items),"evaluation_artifact_path":str(ROOT),"context_schema_version":CONTEXT_SCHEMA_VERSION,"verifier_id":ROOT_VERIFIER_ID,"usage_count":0})
 write(ROOT/"critic_eligibility.json",eligibility);pool_hash=sha(pool);write(ROOT/"failure_pool.json",{"failure_pool_hash":pool_hash,"entries":pool})
 preview=None
 if pool:
  failures=[EligibleFailure(ROOT_VERIFIER_ID,x["seed_id"],x["evidence_bundle_hash"],x["episode_score"],x["survival_months"],str(ROOT),CONTEXT_SCHEMA_VERSION) for x in pool];chosen=FailureSelector().select(ROOT_VERIFIER_ID,aggregate.heuristic,failures,FailureUsageHistory());preview={"selected_seed":chosen.seed_id,"sort_key":[0,chosen.episode_score,chosen.survival_months,chosen.seed_id],"usage_incremented":False}
 elif aggregate.heuristic<1:raise RuntimeError("H<1 but no eligible failure")
 write(ROOT/"failure_selection_preview.json",preview or {"selected_seed":None,"stop_reason":"HEURISTIC_ONE","usage_incremented":False})
 aggregate_hash=sha(aggregate_value);reference={"evaluation_id":EVALUATION_ID,"verifier_id":ROOT_VERIFIER_ID,"aggregate_hash":aggregate_hash,"failure_pool_hash":pool_hash,"heuristic":aggregate.heuristic,"num_episodes":10,"survival_rate":aggregate.survival_rate,"mean_survival_months":aggregate.mean_survival_months,"verifier_failure_rate":aggregate.verifier_failure_rate,"train_seed_manifest_hash":TRAIN_SEED_MANIFEST_HASH,"evaluation_protocol_hash":EVALUATION_PROTOCOL_HASH,"production_provenance_hash":PRODUCTION_PROVENANCE_HASH,"context_schema_version":CONTEXT_SCHEMA_VERSION,"root_evaluation_active_runtime_seconds":active,"future_evaluation_budget_usage":"1/7","production_tree_initialized":False}
 write(ROOT/"root_train_evaluation_reference.json",reference);write(ROOT/"evaluation_provenance.json",{**IDENTITY,"evaluation_id":EVALUATION_ID,"production_tree_id":PRODUCTION_TREE_ID,"status":"COMPLETE","reused_completed_seeds":reused});print(canonical_json(reference))
if __name__=="__main__":main()
