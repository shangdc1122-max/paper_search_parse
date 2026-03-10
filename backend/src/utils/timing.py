"""Timing helpers."""
import time
from typing import Callable, TypeVar

F = TypeVar("F", bound=Callable)


def timeit(func: F) -> F:
    """Decorator to log execution time of a function."""
    def wrapper(*args, **kwargs):  # type: ignore[override]
        start = time.perf_counter()
        result = func(*args, **kwargs)
        duration_ms = (time.perf_counter() - start) * 1000
        # Lazy import to avoid cycles
        from loguru import logger

        logger.debug("Function duration", function=func.__name__, duration_ms=duration_ms)
        return result

    return wrapper  # type: ignore[return-value]
