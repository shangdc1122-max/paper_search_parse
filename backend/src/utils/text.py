"""Text utilities."""
import re


def clean_text(text: str) -> str:
    """Simple whitespace normalization."""
    return re.sub(r"\s+", " ", text).strip()
