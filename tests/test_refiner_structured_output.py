import pytest

from GO.refiner.structured_output import RefinerEnvelopeError, parse_refiner_generation_envelope


def test_structured_envelope_accepts_exact_source_and_normalizes_newlines():
    envelope = parse_refiner_generation_envelope('{"source":"def verify(context):\\r\\n    return {}"}')
    assert envelope.source == "def verify(context):\n    return {}"


@pytest.mark.parametrize("content,code", [
    ('{}', "INVALID_ENVELOPE_FIELDS"),
    ('{"source":123}', "SOURCE_NOT_STRING"),
    ('{"source":""}', "EMPTY_SOURCE"),
    ('{"source":"x","explanation":"y"}', "INVALID_ENVELOPE_FIELDS"),
    ('not json', "INVALID_JSON"),
    ('{"source":"```python\\ndef verify(context): pass\\n```"}', "MARKDOWN_FENCE_IN_SOURCE"),
])
def test_structured_envelope_rejects_invalid_transport(content, code):
    with pytest.raises(RefinerEnvelopeError) as caught:
        parse_refiner_generation_envelope(content)
    assert caught.value.code == code
