"""Harness lock metadata and comparison results."""

from dataclasses import dataclass
from typing import ClassVar, NewType

from harness_tools.domain import ProjectPath, Sha256Digest

APPLY_HINT = (
    "Review the changes and regenerate with mise run harness:generate. "
    "Once approved, use mise run harness:lock:record."
)
CatalogDrift = NewType("CatalogDrift", str)


@dataclass(frozen=True, slots=True)
class HarnessLock:
    """Source inventory for the currently supported persisted lock format."""

    format_version: ClassVar[int] = 1
    files: dict[ProjectPath, Sha256Digest]


@dataclass(frozen=True, slots=True)
class SourceInventory:
    """Current source hashes and any differences between selected copies."""

    files: dict[ProjectPath, Sha256Digest]
    catalog_drift: CatalogDrift | None


@dataclass(frozen=True, slots=True)
class LockComparison:
    """Changes in source hashes since the last recorded lock."""

    source_count: int
    added: tuple[ProjectPath, ...]
    removed: tuple[ProjectPath, ...]
    changed: tuple[ProjectPath, ...]
    catalog_drift: CatalogDrift | None = None
