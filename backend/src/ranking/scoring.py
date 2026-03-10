"""Combined scoring logic."""
from typing import Dict, List

from loguru import logger


def score_candidates(candidates: List[Dict], recency_weight: float = 0.2) -> List[Dict]:
    """Blend multiple signals (placeholder)."""
    logger.debug("Scoring candidates", count=len(candidates))
    for candidate in candidates:
        candidate["score"] = candidate.get("similarity", 0.0) + recency_weight
    return sorted(candidates, key=lambda c: c.get("score", 0.0), reverse=True)
