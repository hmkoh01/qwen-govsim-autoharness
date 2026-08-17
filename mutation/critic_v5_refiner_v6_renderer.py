from GO.critic.evidence_schemas import canonical_json
from GO.critic.prompt_v5 import CriticV5Diagnosis
RENDERER_VERSION="critic-v5-to-refiner-v6-canonical-json-v1"
def render_v5_diagnosis(value:CriticV5Diagnosis)->str:return canonical_json(value.to_dict())
