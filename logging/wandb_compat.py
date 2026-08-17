"""No-op W&B import surface for local runs that never instantiate WandbLogger."""

from __future__ import annotations

import sys
import types


class _SpanKind:
    AGENT = "agent"
    CHAIN = "chain"
    LLM = "llm"


class _Trace:
    def __init__(self, *args, **kwargs):
        self._span = types.SimpleNamespace(
            end_time_ms=0,
            start_time_ms=0,
            add_named_result=lambda **_: None,
            status_code=None,
            status_message=None,
        )
        self._model_dict = {}

    def add_child(self, child):
        return None


class _WBTraceTree:
    def __init__(self, *args, **kwargs):
        pass


def install() -> None:
    if "wandb" in sys.modules:
        return
    wandb = types.ModuleType("wandb")
    wandb.init = lambda *args, **kwargs: types.SimpleNamespace(name="disabled", id="disabled")
    wandb.log = lambda *args, **kwargs: None
    wandb.run = types.SimpleNamespace(log_artifact=lambda *args, **kwargs: None)
    wandb.Artifact = lambda *args, **kwargs: types.SimpleNamespace(
        add_dir=lambda *a, **k: None, add_file=lambda *a, **k: None
    )
    sdk = types.ModuleType("wandb.sdk")
    data_types = types.ModuleType("wandb.sdk.data_types")
    trace_tree = types.ModuleType("wandb.sdk.data_types.trace_tree")
    trace_tree.Trace = _Trace
    trace_tree.SpanKind = _SpanKind
    trace_tree.WBTraceTree = _WBTraceTree
    data_types.trace_tree = trace_tree
    sdk.data_types = data_types
    wandb.sdk = sdk
    sys.modules.update(
        {
            "wandb": wandb,
            "wandb.sdk": sdk,
            "wandb.sdk.data_types": data_types,
            "wandb.sdk.data_types.trace_tree": trace_tree,
        }
    )
