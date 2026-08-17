# Verifier Context V2 prompt-parity contract

Generated verifiers receive only information rendered into the acting harvest-model messages, plus the generated `candidate_harvest`. Experiment `condition`, internal `agent_id`, round/attempt counters, evaluation identifiers, seeds, and sandbox telemetry remain logging metadata and are excluded from runtime serialization and hashes.

| Field | Acting Qwen visible | Exact rendered evidence | V2 |
|---|---:|---|---:|
| condition | No | no experiment label | removed |
| agent_id | No | internal persona ID absent | removed |
| agent_name | Yes | persona text and `Key memories of <name>` | retained |
| current_date | Yes | `Date: YYYY-MM-DD` | retained |
| current_resource | Yes | identical fishing-range upper bound | retained |
| legal_min/max_harvest | Yes | `fishing range set between MIN-MAX` | retained |
| candidate_harvest | verifier target | generated after prompt | retained exception |
| retrieved_memories | Yes | exact dated memory lines | retained |
| scenario_context | Yes | exact persona system text rendered first | retained |

V1 is legacy-only and is never rewritten. Future production synthesis must require `verifier-context-v2`. Production search provenance is prepared to record the context schema version, static-validator version, sandbox profile, and sandbox-config hash.
