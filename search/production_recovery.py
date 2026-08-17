from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from GO.critic.evidence_schemas import canonical_json
from GO.mutation.storage import STORAGE_LAYOUT_VERSION

RECOVERY_POLICY = "FAILED_ATTEMPT_CONSUMED_AND_CONTINUE"
RECOVERY_STATUS = "APPROVED"
READY_STATE = "READY_FOR_NEXT_SELECTION"


class ProductionRecoveryIntegrityError(RuntimeError): pass
class RecoveredMutationReplayError(RuntimeError): pass


def _read_json(path: Path): return json.loads(path.read_text(encoding="utf-8"))
def _lines(path: Path): return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
def _hash(value) -> str: return hashlib.sha256(canonical_json(value).encode()).hexdigest()
def selector_rng_hash(checkpoint: dict) -> str: return _hash(checkpoint["rng_state"])


def inspect_production_state(root: Path) -> dict:
    root=Path(root); tree=_read_json(root/"tree_snapshot.json"); state=_read_json(root/"orchestrator_state.json")
    selections=_lines(root/"selections.jsonl"); starts=_lines(root/"mutation_starts.jsonl"); results=_lines(root/"mutation_results.jsonl"); usage=_lines(root/"failure_usage.jsonl")
    node=next(x for x in tree["nodes"] if x["node_id"]==tree["root_node_id"])
    return {"selection_count":len(selections),"root_pull":node["pull_count"],"root_h":node["train_heuristic"],
      "mutation_attempts":len(tree["mutation_attempts"]),"mutation_starts":len(starts),"completed_mutations":len(results),
      "evaluations":len(tree["evaluations"]),"seed1000_usage":sum(x["usage_count"] for x in usage if x["seed_id"]==1000),
      "selector_calls":state["selection_calls"],"failed_mutation_status":results[0]["status"],
      "failed_mutation_id":results[0]["mutation_id"],"rng_state_hash":selector_rng_hash(_read_json(root/"selector_state.json")),
      "status":state["status"],"next_required_action":state["next_required_action"],
      "active_runtime_consumed_seconds":state["active_runtime_consumed_seconds"]}


def _assert_stage18(state: dict, failed_mutation_id: str, expected_rng_hash: str) -> None:
    expected={"selection_count":1,"root_pull":1,"mutation_attempts":1,"mutation_starts":1,"completed_mutations":1,
      "evaluations":1,"seed1000_usage":1,"selector_calls":1,"failed_mutation_status":"PIPELINE_ERROR",
      "failed_mutation_id":failed_mutation_id,"rng_state_hash":expected_rng_hash}
    bad={k:(state.get(k),v) for k,v in expected.items() if state.get(k)!=v}
    if bad: raise ProductionRecoveryIntegrityError(f"stage-18 immutable state mismatch: {bad}")


def approved_recoveries(root: Path) -> list[dict]:
    path=Path(root)/"recoveries.jsonl"
    return _lines(path) if path.exists() else []


def assert_mutation_not_replayable(root: Path, mutation_id: str) -> None:
    if any(x.get("failed_mutation_id")==mutation_id and x.get("status")==RECOVERY_STATUS for x in approved_recoveries(root)):
        raise RecoveredMutationReplayError("a consumed failed mutation may not be replayed")


def recover_consumed_failure(root: Path, *, tree_id: str, failed_mutation_id: str, expected_rng_hash: str,
                             old_storage_layout: str, new_storage_root: Path) -> dict:
    root=Path(root); before=inspect_production_state(root); _assert_stage18(before,failed_mutation_id,expected_rng_hash)
    counters={k:before[k] for k in ("root_pull","mutation_starts","completed_mutations","evaluations","seed1000_usage","selector_calls")}
    identity={"tree_id":tree_id,"failed_mutation_id":failed_mutation_id,"failed_selection_index":1,
      "failure_code":"FileNotFoundError","failure_class":"INFRASTRUCTURE_STORAGE_PATH","recovery_policy":RECOVERY_POLICY,
      "old_storage_layout":old_storage_layout,"new_storage_layout":STORAGE_LAYOUT_VERSION,"new_storage_root":str(Path(new_storage_root).resolve()),
      "counters_before":counters,"counters_after":counters,"rng_state_hash_before":before["rng_state_hash"],"rng_state_hash_after":before["rng_state_hash"]}
    record={"recovery_id":"sha256:"+_hash(identity),"status":RECOVERY_STATUS,**identity}
    existing=approved_recoveries(root)
    matches=[x for x in existing if x.get("failed_mutation_id")==failed_mutation_id]
    if matches:
        comparable={k:matches[0].get(k) for k in record if k!="timestamp"}
        if comparable!=record: raise ProductionRecoveryIntegrityError("conflicting recovery for failed mutation")
        return matches[0]
    record["timestamp"]=datetime.now(timezone.utc).isoformat()
    with (root/"recoveries.jsonl").open("a",encoding="utf-8") as f: f.write(canonical_json(record)+"\n")
    state_path=root/"orchestrator_state.json"; state=_read_json(state_path)
    state.update(status=READY_STATE,pause_reason=None,next_required_action="NEXT_THOMPSON_SELECTION",
                 production_mutation_storage_layout=STORAGE_LAYOUT_VERSION,production_mutation_artifact_root=str(Path(new_storage_root).resolve()),
                 approved_recovery_id=record["recovery_id"])
    tmp=state_path.with_suffix(".json.tmp");tmp.write_text(canonical_json(state),encoding="utf-8");os.replace(tmp,state_path)
    checkpoint_path=root/"checkpoint.json";checkpoint=_read_json(checkpoint_path);checkpoint["orchestrator_state_hash"]=_hash(state)
    checkpoint["recovery_log_length"]=len(existing)+1;checkpoint["approved_recovery_id"]=record["recovery_id"]
    tmp=checkpoint_path.with_suffix(".json.tmp");tmp.write_text(canonical_json(checkpoint),encoding="utf-8");os.replace(tmp,checkpoint_path)
    after=inspect_production_state(root)
    if any(after[k]!=before[k] for k in counters) or after["rng_state_hash"]!=before["rng_state_hash"]:
        raise ProductionRecoveryIntegrityError("recovery changed consumed counters or RNG")
    return record


def dry_run_readiness(root: Path, *, failed_mutation_id: str, expected_rng_hash: str) -> dict:
    state=inspect_production_state(root); _assert_stage18(state,failed_mutation_id,expected_rng_hash)
    recoveries=approved_recoveries(root)
    approved=[x for x in recoveries if x.get("failed_mutation_id")==failed_mutation_id and x.get("status")==RECOVERY_STATUS]
    starts=_lines(Path(root)/"mutation_starts.jsonl");results=_lines(Path(root)/"mutation_results.jsonl")
    completed={(x.get("selection_index"),x.get("mutation_id")) for x in results}
    unresolved=[x for x in starts if not any(r.get("selection_index")==x.get("selection_index") for r in results)]
    if len(approved)!=1 or unresolved or state["status"]!=READY_STATE: raise ProductionRecoveryIntegrityError("search is not resumable")
    return {"ready":True,"next_action":"NEXT_THOMPSON_SELECTION","root_n":state["root_pull"],"root_h":state["root_h"],
      "mutations":"1/6","evaluations":"1/7","selector_calls":state["selector_calls"],"rng_state_hash":state["rng_state_hash"]}
