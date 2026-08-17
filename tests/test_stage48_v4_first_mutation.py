from pathlib import Path
import pytest
from GO.mutation.operator_v4 import _mid
from GO.mutation.refiner_v7_source_assembler import assemble_source_lines
from GO.protocols.production_training_v4 import MUTATION_CONFIG_HASH,PROTOCOL_VERSION
from GO.refiner.prompt_v7 import RefinerV7EnvelopeError,parse_refiner_v7_envelope
from GO.search.production_bootstrap_v4 import INITIAL_RNG_HASH
from GO.search.production_recovery import selector_rng_hash
from GO.search.thompson import ThompsonNodeSelector,thompson_parameters

def test_first_v4_thompson_sentinel():
 selector=ThompsonNodeSelector(rng_seed=0,heuristic_weight=1.0)
 assert thompson_parameters(.475,0)==(1.475,1.525)
 assert selector_rng_hash(selector.checkpoint())==INITIAL_RNG_HASH

@pytest.mark.parametrize("raw",[
 '{"source":"def verify(context): pass"}',
 '{"source_lines":["def wrong(context):","    pass"]}',
 '{"source_lines":["def verify(context):"]}',
 '{"source_lines":["def verify(context):","    x=1\\n    y=2"]}',
 '{"source_lines":["def verify(context):","    pass"],"analysis":"x"}',
])
def test_v7_fail_closed_transport(raw):
 with pytest.raises(RefinerV7EnvelopeError):parse_refiner_v7_envelope(raw)

def test_assembler_exact_and_nonrepairing():
 env=parse_refiner_v7_envelope('{"source_lines":["def verify(context):","      return {}"]}')
 result=assemble_source_lines(env)
 assert result.source=='def verify(context):\n      return {}\n'
 assert result.line_count==2

def test_v4_mutation_identity_is_protocol_bound():
 value=_mid("sha256:"+"a"*64,"sha256:"+"b"*64,1000,"c"*64)
 assert value.startswith("sha256:") and len(value)==71
 assert PROTOCOL_VERSION=="fishery-synthesis-train-v4"
 assert MUTATION_CONFIG_HASH=="2f4c44a1801fe08e17e6c87c2e6f0f4a7e66013fb1790fc4d6afa314477dffe3"
