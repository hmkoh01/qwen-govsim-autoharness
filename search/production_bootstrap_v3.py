from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from pathlib import Path

from GO.critic.evidence_schemas import canonical_json
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward
from GO.protocols.production_adapters import (
    ProductionEvaluationAdapter,
    ProtocolBoundVerifierArtifactAdapter,
)
from GO.protocols.production_training_v3 import (
    CONTEXT_SCHEMA_VERSION,
    CRITIC_PROMPT_VERSION,
    CRITIC_SCHEMA_VERSION,
    MUTATION_CONFIG_HASH,
    PROTOCOL_VERSION,
    RENDERER_VERSION,
    REFINER_PROMPT_VERSION,
    ROOT_AGGREGATE_HASH,
    ROOT_EVALUATION_ID,
    ROOT_FAILURE_POOL_HASH,
    ROOT_RUNTIME_DEBIT_SECONDS,
    ROOT_VERIFIER_ID,
    SANDBOX_CONFIG_HASH,
    SELECTOR_CONFIG_HASH,
    STATIC_VALIDATOR_VERSION,
    OUTPUT_SCHEMA_VERSION,
    carry_forward_certificate,
    evaluation_equivalence_hash,
    production_provenance_hash,
    production_provenance_manifest,
    production_tree_id,
)
from GO.search.production_recovery import selector_rng_hash
from GO.search.thompson import ThompsonNodeSelector, thompson_parameters
from GO.search.tree import HypothesisTree


class ProductionBootstrapV3IntegrityError(RuntimeError):
    pass


V3_ADMISSION_ID = "sha256:2b2dfee9296b0c68abcbf2cd00ca2efb3472b05b1fe4c270a9af1fa42c47a96f"
INITIAL_RNG_HASH = "d6c9a7bf243a1a6354991df096c14a8395587a0b4571f57c21ba5d08bfce0ba2"
ELIGIBLE_SEEDS = (1000, 1002, 1003, 1006, 1007, 1008, 1009)


def read(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def h(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def _node(source: Path):
    return type("Node", (), {"source_artifact_ref": str(source), "verifier_id": ROOT_VERIFIER_ID})()


def _paths(workspace: Path) -> dict[str, Path]:
    w = Path(workspace).resolve()
    return {
        "workspace": w,
        "source": w / "GO/verifiers/root/verifier.py",
        "protocol": w / "GO/protocols/fishery_synthesis_train_v3.json",
        "freeze": w / "GO/protocols/fishery_synthesis_train_v3_freeze.json",
        "certificate": w / "GO/protocols/fishery_synthesis_train_v3_root_carry_forward.json",
        "admission": w / "GO/outputs/production_admissions/fishery-synthesis-train-v3/root_9eba2c20461105e4d4efdb5c94d67746d39cb7794bff7a855ce0859999395311/production_admission.json",
        "evaluation": w / "GO/outputs/production_evaluations/root_9eba2c204611/33294aa748f034c03e3cac59a7167b3b7ea91a285e820f95787c4c400659540e",
    }


def bootstrap_documents(workspace: Path, overrides: dict | None = None) -> dict[str, object]:
    p = _paths(workspace)
    w = p["workspace"]
    o = overrides or {}
    admission_path = Path(o.get("admission_path", p["admission"]))
    provenance = read(p["protocol"])
    freeze = read(p["freeze"])
    certificate = read(p["certificate"])
    if (
        provenance != production_provenance_manifest(w)
        or h(provenance) != production_provenance_hash(w)
        or freeze.get("status") != "FROZEN_BEFORE_EXECUTION"
        or freeze.get("precomputed_tree_id") != production_tree_id(w)
    ):
        raise ProductionBootstrapV3IntegrityError("V3 protocol/freeze mismatch")
    try:
        ProtocolBoundVerifierArtifactAdapter(
            protocol_version=PROTOCOL_VERSION,
            provenance_hash=production_provenance_hash(w),
            tree_id=production_tree_id(w),
            context_schema_version=CONTEXT_SCHEMA_VERSION,
            static_validator_version=STATIC_VALIDATOR_VERSION,
            sandbox_config_hash=SANDBOX_CONFIG_HASH,
        ).resolve(_node(p["source"]), admission_path)
        validate_actual_root_carry_forward(w, certificate)
        evaluation = ProductionEvaluationAdapter().resolve(p["evaluation"], ROOT_VERIFIER_ID)
    except Exception as exc:
        raise ProductionBootstrapV3IntegrityError("V3 approval/evaluation preflight failed") from exc

    aggregate = read(p["evaluation"] / "aggregate.json")
    pool = read(p["evaluation"] / "failure_pool.json")
    actual = {
        "admission_id": read(admission_path)["admission_id"],
        "certificate_id": certificate["certificate_id"],
        "aggregate_hash": sha_file(p["evaluation"] / "aggregate.json"),
        "failure_pool_hash": pool["failure_pool_hash"],
        "root_h": aggregate["heuristic"],
        "root_n": 0,
        "root_role": "PERMISSIVE_INITIALIZATION_ROOT",
        "root_status": "EVALUATED",
        "seed_count": aggregate["num_episodes"],
        "eligible_count": len(evaluation.eligible_failures),
        "failure_usage": {str(seed): 0 for seed in ELIGIBLE_SEEDS},
        "evaluations_consumed": 1,
        "mutation_starts": 0,
        "active_runtime": ROOT_RUNTIME_DEBIT_SECONDS,
        "selector_seed": 0,
        "selection_count": 0,
    }
    actual.update({key: value for key, value in o.items() if key in actual})
    expected = {
        "admission_id": V3_ADMISSION_ID,
        "certificate_id": carry_forward_certificate(w)["certificate_id"],
        "aggregate_hash": ROOT_AGGREGATE_HASH,
        "failure_pool_hash": ROOT_FAILURE_POOL_HASH,
        "root_h": 0.475,
        "root_n": 0,
        "root_role": "PERMISSIVE_INITIALIZATION_ROOT",
        "root_status": "EVALUATED",
        "seed_count": 10,
        "eligible_count": 7,
        "failure_usage": {str(seed): 0 for seed in ELIGIBLE_SEEDS},
        "evaluations_consumed": 1,
        "mutation_starts": 0,
        "active_runtime": ROOT_RUNTIME_DEBIT_SECONDS,
        "selector_seed": 0,
        "selection_count": 0,
    }
    if actual != expected or tuple(x.seed_id for x in evaluation.eligible_failures) != ELIGIBLE_SEEDS:
        raise ProductionBootstrapV3IntegrityError("exact V3 initial state mismatch")

    selector = ThompsonNodeSelector(rng_seed=0, heuristic_weight=1.0)
    selector_state = o.get("selector_state", selector.checkpoint())
    rng_hash = selector_rng_hash(selector_state)
    if (
        selector_state.get("selection_count") != 0
        or selector_state.get("config") != {"selector": "thompson", "heuristic_weight": 1.0, "rng_seed": 0}
        or rng_hash != INITIAL_RNG_HASH
    ):
        raise ProductionBootstrapV3IntegrityError("contaminated selector state")

    reference_identity = {
        "schema_version": "root-evaluation-reference-v1",
        "target_protocol_version": PROTOCOL_VERSION,
        "target_tree_id": production_tree_id(w),
        "root_verifier_id": ROOT_VERIFIER_ID,
        "source_protocol_version": certificate["source_protocol_version"],
        "source_tree_id": certificate["source_tree_id"],
        "source_evaluation_id": ROOT_EVALUATION_ID,
        "source_aggregate_hash": ROOT_AGGREGATE_HASH,
        "source_failure_pool_hash": ROOT_FAILURE_POOL_HASH,
        "carry_forward_certificate_id": certificate["certificate_id"],
        "evaluation_equivalence_hash": evaluation_equivalence_hash(w),
        "train_h": 0.475,
        "budget_evaluation_debit": 1,
        "budget_active_runtime_debit_seconds": ROOT_RUNTIME_DEBIT_SECONDS,
    }
    reference = {**reference_identity, "evaluation_reference_id": "sha256:" + h(reference_identity)}
    budget = {
        "mutation_starts": 0,
        "max_mutation_starts": 6,
        "evaluations_consumed": 1,
        "max_train_evaluations": 7,
        "active_runtime_seconds": ROOT_RUNTIME_DEBIT_SECONDS,
        "max_active_runtime_hours": 48,
    }
    bootstrap_identity = {
        "tree_id": production_tree_id(w),
        "production_provenance_hash": production_provenance_hash(w),
        "root_verifier_id": ROOT_VERIFIER_ID,
        "v3_admission_id": actual["admission_id"],
        "carry_forward_certificate_id": certificate["certificate_id"],
        "evaluation_reference_id": reference["evaluation_reference_id"],
        "root_h": 0.475,
        "initial_root_n": 0,
        "failure_usage": actual["failure_usage"],
        "budget": budget,
        "selector": {"seed": 0, "config_hash": SELECTOR_CONFIG_HASH, "initial_rng_state_hash": rng_hash},
    }
    bootstrap = {
        "schema_version": "production-tree-bootstrap-v3",
        "bootstrap_id": "sha256:" + h(bootstrap_identity),
        "status": "COMPLETED",
        **bootstrap_identity,
    }
    tree = HypothesisTree(production_tree_id(w), SELECTOR_CONFIG_HASH)
    root = tree.create_root(ROOT_VERIFIER_ID, str(p["source"]))
    tree.record_train_evaluation(root.node_id, ROOT_EVALUATION_ID, 0.475, num_episodes=10, survival_rate=0.3, mean_survival_months=5.7, verifier_failure_rate=0.0)
    snapshot = tree.snapshot()
    snapshot["nodes"][0].update(
        role="PERMISSIVE_INITIALIZATION_ROOT",
        v3_admission_id=actual["admission_id"],
        source_evaluation_id=ROOT_EVALUATION_ID,
        carry_forward_certificate_id=certificate["certificate_id"],
        evaluation_reference_id=reference["evaluation_reference_id"],
        metric_origin="CARRIED_FORWARD_ROOT_TRAIN_METRIC",
    )
    usage = {
        "schema_version": "failure-usage-state-v1",
        "source_failure_pool_hash": ROOT_FAILURE_POOL_HASH,
        "entries": [{"seed_id": seed, "usage_count": 0} for seed in ELIGIBLE_SEEDS],
        "state_hash": h(actual["failure_usage"]),
    }
    state = {
        "schema_version": "production-orchestrator-state-v3",
        "status": "READY_FOR_FIRST_THOMPSON_SELECTION",
        "tree_initialized": True,
        "selection_count": 0,
        "mutation_starts": 0,
        "completed_mutations": 0,
        "evaluations_consumed": 1,
        "pending_selection": False,
        "pending_mutation": False,
        "pending_recovery": False,
        "pending_child_evaluation": False,
        "active_runtime_consumed_seconds": ROOT_RUNTIME_DEBIT_SECONDS,
        "remaining_active_runtime_seconds": 156949.452351,
        "stop_reason": None,
        "next_required_action": "FIRST_THOMPSON_SELECTION",
        "operator": {
            "critic": CRITIC_PROMPT_VERSION,
            "critic_schema": CRITIC_SCHEMA_VERSION,
            "renderer": RENDERER_VERSION,
            "refiner": REFINER_PROMPT_VERSION,
            "refiner_schema": OUTPUT_SCHEMA_VERSION,
            "mutation_config_hash": MUTATION_CONFIG_HASH,
        },
    }
    docs: dict[str, object] = {
        "provenance.json": provenance,
        "root_evaluation_reference.json": reference,
        "bootstrap.json": bootstrap,
        "tree_snapshot.json": snapshot,
        "selector_state.json": selector_state,
        "failure_usage.json": usage,
        "orchestrator_state.json": state,
        "selections.jsonl": "",
        "mutation_starts.jsonl": "",
        "mutation_results.jsonl": "",
    }
    checkpoint = {
        "tree_state_hash": h(snapshot),
        "selector_state_hash": h(selector_state),
        "orchestrator_state_hash": h(state),
        "failure_usage_state_hash": h(usage),
        "bootstrap_hash": h(bootstrap),
        "evaluation_reference_hash": h(reference),
        "selection_log_length": 0,
        "mutation_start_log_length": 0,
        "mutation_result_log_length": 0,
    }
    docs["checkpoint.json"] = checkpoint
    docs["V3_READY_FOR_FIRST_THOMPSON_SELECTION.json"] = {
        "schema_version": "v3-search-readiness-v1",
        "protocol_version": PROTOCOL_VERSION,
        "tree_id": production_tree_id(w),
        "bootstrap_id": bootstrap["bootstrap_id"],
        "status": "V3_READY_FOR_FIRST_THOMPSON_SELECTION",
        "next_required_action": "FIRST_THOMPSON_SELECTION",
    }
    return docs


def verify_bootstrap(root: Path, expected_docs: dict[str, object]) -> dict:
    root = Path(root)
    if not root.is_dir():
        raise ProductionBootstrapV3IntegrityError("bootstrap directory missing")
    manifest = read(root / "artifact_manifest.json")
    for name, value in expected_docs.items():
        expected = value if isinstance(value, str) else canonical_json(value)
        path = root / name
        if not path.is_file() or path.read_text(encoding="utf-8") != expected or manifest["files"].get(name) != sha_file(path):
            raise ProductionBootstrapV3IntegrityError(f"conflicting bootstrap artifact: {name}")
    return read(root / "bootstrap.json")


def bootstrap_v3(workspace: Path) -> dict:
    w = Path(workspace).resolve()
    docs = bootstrap_documents(w)
    root = w / "GO/outputs/production_search" / production_tree_id(w).removeprefix("sha256:")
    if root.exists():
        return verify_bootstrap(root, docs) | {"reused": True}
    tmp = root.parent / (".bootstrap-tmp-" + uuid.uuid4().hex[:16])
    tmp.mkdir(parents=True)
    for name, value in docs.items():
        (tmp / name).write_text(value if isinstance(value, str) else canonical_json(value), encoding="utf-8")
    files = {name: sha_file(tmp / name) for name in docs}
    p = _paths(w)
    manifest = {
        "schema_version": "initial-search-artifact-manifest-v1",
        "tree_id": production_tree_id(w),
        "files": files,
        "immutable_references": {
            "protocol": sha_file(p["protocol"]),
            "freeze": sha_file(p["freeze"]),
            "admission": sha_file(p["admission"]),
            "carry_forward_certificate": sha_file(p["certificate"]),
        },
    }
    (tmp / "artifact_manifest.json").write_text(canonical_json(manifest), encoding="utf-8")
    try:
        os.replace(tmp, root)
    except FileExistsError:
        shutil.rmtree(tmp)
        return verify_bootstrap(root, docs) | {"reused": True}
    return read(root / "bootstrap.json") | {"reused": False}


def load_protocol_tree(root: Path, protocol_version: str, tree_id: str) -> dict:
    provenance = read(Path(root) / "provenance.json")
    tree = read(Path(root) / "tree_snapshot.json")
    if provenance.get("protocol_version") != protocol_version or tree.get("tree_id") != tree_id:
        raise ProductionBootstrapV3IntegrityError("cross-protocol tree namespace mismatch")
    return tree
