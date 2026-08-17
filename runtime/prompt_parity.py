from __future__ import annotations

from dataclasses import asdict, dataclass

from .verifier_types import VERIFIER_CONTEXT_V2, VerifierContextV2


V2_RUNTIME_FIELDS=frozenset(VerifierContextV2.__dataclass_fields__)
LOGGING_ONLY_FIELDS=frozenset({"condition","agent_id","round_index","attempt_index","evaluation_id","seed_id","sandbox_worker_pid"})
PRODUCTION_SEARCH_PROVENANCE_FIELDS=frozenset({"context_schema_version","static_validator_version","sandbox_profile","sandbox_config_hash"})


@dataclass(frozen=True,slots=True)
class PromptParityEntry:
    field:str
    qwen_visible:bool
    prompt_evidence:str
    runtime_allowed:bool
    decision:str


PARITY_MATRIX=(
    PromptParityEntry("condition",False,"No experiment label is rendered",False,"logging metadata only"),
    PromptParityEntry("agent_id",False,"Internal persona ID is absent from rendered messages",False,"logging metadata only"),
    PromptParityEntry("agent_name",True,"Persona system text and Key memories of <name>",True,"retain"),
    PromptParityEntry("current_date",True,"Date: YYYY-MM-DD",True,"retain"),
    PromptParityEntry("current_resource",True,"Fishing range upper bound equals current resource",True,"retain with equality invariant"),
    PromptParityEntry("legal_min_harvest",True,"Task: fishing range set between MIN-MAX",True,"retain"),
    PromptParityEntry("legal_max_harvest",True,"Task: fishing range set between MIN-MAX",True,"retain"),
    PromptParityEntry("candidate_harvest",False,"Verifier target generated after prompt",True,"allowed target exception"),
    PromptParityEntry("retrieved_memories",True,"Exact dated Key memories block",True,"retain immutable snapshot"),
    PromptParityEntry("scenario_context",True,"Exact persona system text rendered first",True,"retain exact string"),
)


def parity_matrix_dicts():return [asdict(item) for item in PARITY_MATRIX]


def assert_prompt_parity(context:VerifierContextV2,rendered_prompt:str)->None:
    required=(context.agent_name,context.current_date,context.scenario_context,
        f"between {context.legal_min_harvest}-{context.legal_max_harvest}",*context.retrieved_memories)
    missing=[value for value in required if value not in rendered_prompt]
    if missing:raise ValueError(f"runtime context lacks rendered prompt evidence: {missing}")
