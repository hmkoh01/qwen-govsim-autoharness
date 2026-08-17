import copy
from pathlib import Path
import pytest
from GO.protocols.production_training_v3 import *
from GO.protocols.evaluation_carry_forward import validate_actual_root_carry_forward,CarryForwardIntegrityError
W=Path(__file__).resolve().parents[2]
def test_actual_v3_carry_forward_positive():
 c=carry_forward_certificate(W);validate_actual_root_carry_forward(W,c);assert c["target_protocol_version"]=="fishery-synthesis-train-v3" and c["reuse_allowed"] and c["budget_evaluation_debit"]==1 and c["budget_active_runtime_debit_seconds"]==15850.547649
@pytest.mark.parametrize("field",["root_verifier_id","source_aggregate_hash","source_failure_pool_hash","target_evaluation_equivalence_hash","source_hash"])
def test_v3_carry_forward_tamper(field):
 c=carry_forward_certificate(W);c[field]="bad"
 with pytest.raises(CarryForwardIntegrityError):validate_actual_root_carry_forward(W,c)
def test_mutation_only_changes_do_not_affect_equivalence():
 assert evaluation_equivalence_hash(W)=="46a456ee6923574e07103e457d755562f3a4558d1a1cf65211cf07e2639fae6e"
