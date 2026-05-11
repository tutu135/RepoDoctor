from __future__ import annotations


def estimate_tokens(text: str) -> int:
    """Estimate token count with a conservative chars/4 heuristic."""
    if not text:
        return 0
    return max(1, round(len(text) / 4))

