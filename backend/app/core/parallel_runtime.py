from collections.abc import Callable
from threading import Lock
from typing import TypeVar

ResultT = TypeVar("ResultT")

_NUMBA_PARALLEL_LOCK = Lock()


def run_numba_parallel(operation: Callable[[], ResultT]) -> ResultT:
    """Run a Numba-backed operation without overlapping FastAPI worker threads."""
    with _NUMBA_PARALLEL_LOCK:
        return operation()
