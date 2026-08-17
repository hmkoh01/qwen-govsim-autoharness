from __future__ import annotations
import hashlib
from dataclasses import dataclass
from GO.critic.evidence_schemas import canonical_json
from GO.refiner.prompt_v7 import RefinerV7Envelope
ASSEMBLER_VERSION="refiner-v7-source-lines-assembler-v1";ASSEMBLER_ALGORITHM='"\\n".join(source_lines) + "\\n"'
@dataclass(frozen=True,slots=True)
class AssembledSource:
 source:str;raw_source_lines_json_hash:str;assembled_source_sha256:str;assembled_character_count:int;line_count:int;assembler_version:str=ASSEMBLER_VERSION
def assemble_source_lines(value:RefinerV7Envelope)->AssembledSource:
 source="\n".join(value.source_lines)+"\n"
 return AssembledSource(source,hashlib.sha256(canonical_json(list(value.source_lines)).encode()).hexdigest(),hashlib.sha256(source.encode()).hexdigest(),len(source),len(value.source_lines))
