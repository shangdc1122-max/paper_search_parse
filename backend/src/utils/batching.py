"""Batch utilities."""
from typing import Iterable, List, TypeVar

T = TypeVar("T")


def chunk(iterable: Iterable[T], size: int) -> List[List[T]]:
    """Yield successive chunks from an iterable."""
    bucket: List[T] = []
    for item in iterable:
        bucket.append(item)
        if len(bucket) >= size:
            yield bucket
            bucket = []
    if bucket:
        yield bucket
