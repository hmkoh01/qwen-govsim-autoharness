from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "govsim")]
from GO.adapters.pathfinder_compat import install as install_pathfinder
from GO.logging.wandb_compat import install as install_wandb
install_pathfinder(); install_wandb()

from GO.critic.evidence_schemas import canonical_json
from GO.mutation.storage import directory_hash
from GO.protocols.failure_selection import EligibleFailure, FailureSelector, FailureUsageHistory
from GO.protocols.production_adapters import ProtocolBoundVerifierArtifactAdapter, ProductionEvaluationAdapter, ProductionMutationInputAdapter
from GO.protocols.production_training_v3 import *
from GO.search.production_bootstrap_v3 import *
from GO.search.selection_transaction import DurableSelectionTransaction
from GO.search.selection_transaction_v3 import prepare_live_mutation_dependencies_v3
from GO.search.thompson import ThompsonNodeSelector, thompson_parameters
from GO.search.tree import HypothesisTree

SEARCH = ROOT / "GO/outputs/production_search" / production_tree_id(ROOT).removeprefix("sha256:")
RUNTIME = SEARCH / "stage38"
TXROOT = RUNTIME / "selection_transaction"
EVALUATION = ROOT / "GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e"
SOURCE = ROOT / "GO/verifiers/root/verifier.py"
ADMISSION = ROOT / "GO/outputs/production_admissions/fishery-synthesis-train-v3/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json"


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as stream:
        stream.write(value if isinstance(value, str) else canonical_json(value)); stream.flush(); os.fsync(stream.fileno())
    os.replace(tmp, path)


def tree_from_bootstrap():
    tree = HypothesisTree(production_tree_id(ROOT), SELECTOR_CONFIG_HASH)
    root = tree.create_root(ROOT_VERIFIER_ID, str(SOURCE))
    tree.record_train_evaluation(root.node_id, ROOT_EVALUATION_ID, .475, num_episodes=10, survival_rate=.3, mean_survival_months=5.7, verifier_failure_rate=0.0)
    return tree


def persist(tree, selector, state, selections, starts, results, usage):
    snapshot = tree.snapshot()
    snapshot["nodes"][0].update(
        role="PERMISSIVE_INITIALIZATION_ROOT", v3_admission_id=V3_ADMISSION_ID,
        source_evaluation_id=ROOT_EVALUATION_ID,
        carry_forward_certificate_id=carry_forward_certificate(ROOT)["certificate_id"],
        evaluation_reference_id=read(SEARCH / "root_evaluation_reference.json")["evaluation_reference_id"],
        metric_origin="CARRIED_FORWARD_ROOT_TRAIN_METRIC",
    )
    docs = {
        "tree_snapshot.json": snapshot, "selector_state.json": selector.checkpoint(),
        "orchestrator_state.json": state,
        "selections.jsonl": "".join(canonical_json(x) + "\n" for x in selections),
        "mutation_starts.jsonl": "".join(canonical_json(x) + "\n" for x in starts),
        "mutation_results.jsonl": "".join(canonical_json(x) + "\n" for x in results),
        "failure_usage.json": usage,
    }
    for name, value in docs.items(): atomic(RUNTIME / name, value)
    checkpoint = {
        "tree_state_hash": h(snapshot), "selector_state_hash": h(selector.checkpoint()),
        "orchestrator_state_hash": h(state), "failure_usage_hash": h(usage),
        "selection_log_length": len(selections), "mutation_start_log_length": len(starts),
        "mutation_result_log_length": len(results),
    }
    atomic(RUNTIME / "checkpoint.json", checkpoint)
    atomic(SEARCH / "current_checkpoint.json", {
        "stage": 38, "runtime_checkpoint_path": str(RUNTIME / "checkpoint.json"),
        "runtime_checkpoint_hash": h(checkpoint), "bootstrap_id": read(SEARCH / "bootstrap.json")["bootstrap_id"],
    })
    return snapshot, checkpoint


def main():
    if RUNTIME.exists():
        raise RuntimeError("Stage38 runtime already exists; resume/replay requires explicit recovery")
    # All deterministic/fallible dependency work precedes selector invocation.
    dependencies = prepare_live_mutation_dependencies_v3(ROOT)
    verify_bootstrap(SEARCH, bootstrap_documents(ROOT))
    state0 = read(SEARCH / "orchestrator_state.json")
    tree0 = read(SEARCH / "tree_snapshot.json")
    selector0 = read(SEARCH / "selector_state.json")
    pool = read(EVALUATION / "failure_pool.json")
    reference = read(SEARCH / "root_evaluation_reference.json")
    if not (
        state0["status"] == "READY_FOR_FIRST_THOMPSON_SELECTION" and state0["selection_count"] == 0
        and tree0["nodes"][0]["pull_count"] == 0 and len(tree0["nodes"]) == 1
        and selector_rng_hash(selector0) == INITIAL_RNG_HASH and reference["train_h"] == .475
    ):
        raise RuntimeError("V3 bootstrap state mismatch")
    parent = ProtocolBoundVerifierArtifactAdapter(
        protocol_version=PROTOCOL_VERSION, provenance_hash=production_provenance_hash(ROOT),
        tree_id=production_tree_id(ROOT), context_schema_version=CONTEXT_SCHEMA_VERSION,
        static_validator_version=STATIC_VALIDATOR_VERSION, sandbox_config_hash=SANDBOX_CONFIG_HASH,
    ).resolve(type("N", (), {"source_artifact_ref": str(SOURCE), "verifier_id": ROOT_VERIFIER_ID})(), ADMISSION)
    view = ProductionEvaluationAdapter().resolve(EVALUATION, ROOT_VERIFIER_ID)
    tree = tree_from_bootstrap()
    selector = ThompsonNodeSelector(rng_seed=0, heuristic_weight=1.0); selector.restore(selector0)
    started = time.perf_counter()
    transaction = DurableSelectionTransaction(TXROOT)
    selection = transaction.select_and_commit(selector, tree)
    sample = selection["per_node"][0]
    if (
        thompson_parameters(.475, 0) != (1.475, 1.525)
        or selection["rng_state_before_hash"] != INITIAL_RNG_HASH
        or sample["sampled_theta"] != 0.8024647698009644
        or selection["rng_state_after_hash"] != "cd5ba3d5ca878fac8e0a00c2db023b55e7277e0be9976ed12ffcb259090a584f"
        or selection["selected_node_id"] != ROOT_VERIFIER_ID
    ):
        raise RuntimeError("V3 deterministic selector sentinel mismatch")
    selections = [selection]
    failures = [EligibleFailure(**{key: row[key] for key in EligibleFailure.__dataclass_fields__}) for row in pool["entries"]]
    history = FailureUsageHistory()
    chosen = FailureSelector().select(parent.verifier_id, .475, failures, history)
    sort_key = (history.count(chosen), chosen.episode_score, chosen.survival_months, chosen.seed_id)
    if sort_key != (0, 1 / 6, 2, 1000) or chosen.evidence_bundle_hash != "83508563cfa33367333014afca858c7a7c3fbabdc6ed595fa5bfa02ff54869f4":
        raise RuntimeError("V3 failure selection mismatch")
    mutation_input = ProductionMutationInputAdapter().build(parent, view, chosen)
    pipeline = dependencies.pipeline
    mutation_id = pipeline._stable_mutation_id(parent.verifier_id, mutation_input.evaluation_ref.evaluation_id, mutation_input.seed_id, mutation_input.evidence_bundle_hash)
    prior_ids = set()
    for tree_dir in ("00fe24a296510fc8b85c8a45e7d19da82b7ec0e3043590fb0e090d78c16d2c96", "28ad1903b03dd2c15d54b93086284c35ee750c458edb3d968259871bfa28afaf"):
        for path in (ROOT / "GO/outputs/production_search" / tree_dir).rglob("mutation_results.jsonl"):
            prior_ids.update(json.loads(line)["mutation_id"] for line in path.read_text(encoding="utf-8").splitlines() if line)
    if mutation_id in prior_ids:
        raise RuntimeError("V1/V2 mutation identity collision")
    plan = pipeline.artifact_storage.preflight(mutation_id)
    start = {
        "sequence": 1, "status": "STARTED", "protocol_version": PROTOCOL_VERSION,
        "tree_id": production_tree_id(ROOT), "selection_index": 1, "parent_verifier_id": parent.verifier_id,
        "selected_failure_seed": chosen.seed_id, "evidence_bundle_hash": chosen.evidence_bundle_hash,
        "failure_pool_hash": ROOT_FAILURE_POOL_HASH, "mutation_id": mutation_id,
        "mutation_config_hash": MUTATION_CONFIG_HASH, "critic_prompt_version": CRITIC_PROMPT_VERSION,
        "critic_schema_version": CRITIC_SCHEMA_VERSION, "critic_enums_hash": CRITIC_ENUMS_HASH,
        "renderer_version": RENDERER_VERSION, "refiner_prompt_version": REFINER_PROMPT_VERSION,
        "refiner_schema_version": OUTPUT_SCHEMA_VERSION, "storage_layout_version": plan.layout_version,
        "artifact_path": plan.final_root, "deepest_planned_path_length": plan.deepest_length,
        "path_threshold": plan.threshold, "mutation_budget_before": "0/6",
    }
    used = history.consume_at_mutation_start(chosen, "v3-production-selection-1")
    usage = {"entries": [asdict(used)], "counts": {str(seed): 1 if seed == chosen.seed_id else 0 for seed in ELIGIBLE_SEEDS}, "source_failure_pool_hash": ROOT_FAILURE_POOL_HASH}
    state = {**state0, "status": "MUTATION_STARTED", "selection_count": 1, "physical_selector_invocation_count_observed": 1, "discarded_selector_invocation_count": 0, "mutation_starts": 1, "pending_selection": False, "pending_mutation": True, "next_required_action": "MUTATION_RESULT"}
    persist(tree, selector, state, selections, [start], [], usage)
    result = pipeline.mutate(parent, mutation_input.evaluation_ref, mutation_input.seed_id)
    if result.mutation_id != mutation_id:
        raise RuntimeError("V3 mutation identity mismatch")
    attempt = tree.record_mutation_result(parent.verifier_id, result)
    runtime = time.perf_counter() - started; total = ROOT_RUNTIME_DEBIT_SECONDS + runtime
    child = tree.get_node(result.child_verifier_id) if attempt.created_new_node else None
    if result.status == "PIPELINE_ERROR": status, next_action, stop = "FAILED", "EXPLICIT_RECOVERY_REQUIRED", "PIPELINE_ERROR"
    elif child: status, next_action, stop = "READY_FOR_CHILD_EVALUATION", "CHILD_TRAIN_1000_1009", None
    else: status, next_action, stop = "READY_FOR_NEXT_SELECTION", "SECOND_THOMPSON_SELECTION", None
    transaction.complete_pending({"selection_index": 1, "status": "COMPLETED", "mutation_id": mutation_id, "mutation_status": result.status})
    selections[0]["status"] = "COMPLETED"
    results = [{"tree_id": production_tree_id(ROOT), "selection_index": 1, "production": True, "artifact_hash": directory_hash(Path(result.artifact_path)), **result.to_dict()}]
    state.update(status=status, next_required_action=next_action, stop_reason=stop, pending_mutation=False, pending_child_evaluation=bool(child), completed_mutations=1, active_runtime_consumed_seconds=total, remaining_active_runtime_seconds=172800-total, last_mutation_id=mutation_id, last_mutation_status=result.status, stage38_production_runtime_seconds=runtime)
    snapshot, checkpoint = persist(tree, selector, state, selections, [start], results, usage)
    report = {"preflight": dependencies.status, "selection": selection, "failure": {"selected_seed": chosen.seed_id, "sort_key": list(sort_key), "bundle_hash": chosen.evidence_bundle_hash}, "mutation_start": start, "usage": usage, "result": result.to_dict(), "attempt": asdict(attempt), "path_preflight": asdict(plan), "runtime_seconds": runtime, "total_runtime_seconds": total, "state": state, "tree": snapshot, "checkpoint_hash": h(checkpoint)}
    atomic(RUNTIME / "stage38_report.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if result.status == "PIPELINE_ERROR": raise SystemExit(2)


if __name__ == "__main__": main()
