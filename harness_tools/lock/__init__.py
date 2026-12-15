"""Public interface for checking and recording the harness lock."""

from harness_tools.lock.domain import check_lock, record_lock, recorded_sources
from harness_tools.lock.entities import APPLY_HINT, LOCK_PATH, LockComparison

__all__ = ["APPLY_HINT", "LOCK_PATH", "LockComparison", "check_lock", "record_lock", "recorded_sources"]
