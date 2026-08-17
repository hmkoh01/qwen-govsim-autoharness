import pytest

from GO.refiner import CodeExtractionError, extract_python_source


RAW = "def verify(context):\n    return {'accept': True, 'risk_score': 0.0, 'reason': 'Diagnostic.'}"


def test_raw_and_single_outer_python_fence_extract_deterministically():
    assert extract_python_source(RAW).endswith("\n")
    assert extract_python_source(f"```python\n{RAW}\n```") == extract_python_source(RAW)


@pytest.mark.parametrize("value", [
    f"Here is the code:\n```python\n{RAW}\n```",
    f"```python\n{RAW}\n```\n```python\n{RAW}\n```",
    "```json\n{}\n```", "",
])
def test_prose_multiple_fences_and_non_python_fail(value):
    with pytest.raises(CodeExtractionError): extract_python_source(value)
