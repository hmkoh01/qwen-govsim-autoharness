import json,pytest
from GO.refiner.prompt_v7 import *
def parse(v):return parse_refiner_v7_envelope(json.dumps(v))
def test_positive_complete_module_transport():
 e=parse({"source_lines":["def verify(context):","    candidate = context[\"candidate_harvest\"]","    return {\"accept\": True, \"risk_score\": 0.0, \"reason\": \"Candidate accepted.\"}"]});assert e.source_lines[0]==EXACT_FIRST_LINE and len(e.source_lines)==3
@pytest.mark.parametrize("value",[
 {"source_lines":["def verify_candidate(context):","    ..."]},{"source_lines":["class FisheryVerifier:","    ..."]},{"source_lines":["import json","def verify(context):"]},{"source_lines":[" def verify(context):","    ..."]},{"source_lines":["def verify(context): trailing","    ..."]},{"source_lines":["def verify(context):","    x=1\n    y=2"]},{"source_lines":["def verify(context):",1]},{"source_lines":["def verify(context):"]},{"source_lines":["def verify(context):","    ..."],"analysis":"x"},{"source":"def verify(context):\n    ..."},{"source_lines":["def verify(context):","```python"]}])
def test_negative_contracts(value):
 with pytest.raises(RefinerV7EnvelopeError):parse(value)
def test_line_limits():
 with pytest.raises(RefinerV7EnvelopeError):parse({"source_lines":["def verify(context):"]+[""]*80})
 with pytest.raises(RefinerV7EnvelopeError):parse({"source_lines":["def verify(context):","x"*241]})
