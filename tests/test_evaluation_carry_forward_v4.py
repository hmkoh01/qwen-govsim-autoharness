import copy
from pathlib import Path
import pytest
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward,CarryForwardIntegrityError
from GO.protocols.production_training_v4 import *
W=Path(__file__).resolve().parents[2]
def test_equivalence_and_positive_carry_forward():
 c=carry_forward_certificate(W);validate_actual_root_carry_forward(W,c);assert evaluation_equivalence_hash(W)=="46a456ee6923574e07103e457d755562f3a4558d1a1cf65211cf07e2639fae6e" and c["target_protocol"]==PROTOCOL_VERSION and c["equivalent"] and c["reuse_allowed"] and c["budget_evaluation_debit"]==1
@pytest.mark.parametrize("field",["root_verifier_id","source_aggregate_hash","source_failure_pool_hash","target_evaluation_equivalence_hash","source_evaluation_equivalence_hash"])
def test_carry_forward_tamper_rejected(field):
 c=carry_forward_certificate(W);c[field]="bad"
 with pytest.raises(CarryForwardIntegrityError):validate_actual_root_carry_forward(W,c)
def test_evaluation_equivalence_is_mutation_transport_independent():
 assert evaluation_equivalence_hash(W)=="46a456ee6923574e07103e457d755562f3a4558d1a1cf65211cf07e2639fae6e" and evaluation_equivalence_manifest(W)==__import__('GO.protocols.production_training_v3',fromlist=['evaluation_equivalence_manifest']).evaluation_equivalence_manifest(W)
