from difflib import SequenceMatcher

from .normalization import jaccard, match_key, tokens

JACCARD_WEIGHT = 0.7
SEQUENCE_RATIO_WEIGHT = 0.3


def best_similarity(a: str, b: str) -> float:
    """Calculate combined Jaccard + sequence similarity."""
    a_tokens, b_tokens = tokens(a), tokens(b)
    j = jaccard(a_tokens, b_tokens)
    r = SequenceMatcher(None, match_key(a), match_key(b)).ratio()
    return JACCARD_WEIGHT * j + SEQUENCE_RATIO_WEIGHT * r


def coverage(sub: set[str], sup: set[str]) -> float:
    """Calculate what fraction of sub appears in sup."""
    if not sub:
        return 0.0
    return len(sub & sup) / len(sub)
