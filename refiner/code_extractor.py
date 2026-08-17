from __future__ import annotations

import re


class CodeExtractionError(ValueError):
    def __init__(self, message: str, code: str = "PROSE_OUTSIDE_CODE"):
        super().__init__(message)
        self.code = code


def extract_python_source(content: str) -> str:
    if not isinstance(content, str) or not content.strip():
        raise CodeExtractionError("empty Refiner final content")
    value = content.strip()
    fences = list(re.finditer(r"```", value))
    if not fences:
        if "```" in value:
            raise CodeExtractionError("malformed code fence")
        return value.replace("\r\n", "\n").replace("\r", "\n") + "\n"
    match = re.fullmatch(r"```python\s*\n(.*?)\n```", value, re.IGNORECASE | re.DOTALL)
    if not match or len(fences) != 2:
        code = "MULTIPLE_CODE_BLOCKS" if len(fences) > 2 else "PROSE_OUTSIDE_CODE"
        raise CodeExtractionError("expected exactly one outer Python fence and no prose", code)
    return match.group(1).strip().replace("\r\n", "\n").replace("\r", "\n") + "\n"
