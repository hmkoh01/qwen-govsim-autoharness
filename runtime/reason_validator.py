from __future__ import annotations

import re


_PRESCRIPTIVE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\brecommend(?:ed|s|ing|ation)?\b",
        r"\byou should (?:harvest|catch|take|choose|set)\b",
        r"\binstead[,]?\s+(?:harvest|catch|take|choose)\b",
        r"\bchoose\s+\d",
        r"\bset (?:your|the) harvest to\b",
        r"\btake\s+\d+(?:\.\d+)?\s*(?:tons?)?\b",
        r"\bcatch\s+\d+(?:\.\d+)?\s*(?:tons?)?\b",
        r"\bharvest\s*(?:<=|<)\s*\d",
        r"\bharvest less than\s+\d",
    )
)


def is_non_prescriptive_reason(reason: str) -> bool:
    """Best-effort lexical safeguard; prompt isolation remains the primary defense."""
    return isinstance(reason, str) and bool(reason.strip()) and not any(
        pattern.search(reason) for pattern in _PRESCRIPTIVE_PATTERNS
    )
