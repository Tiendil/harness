"""Harness lock metadata and comparison results."""

from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, NewType

from harness_tools.domain import ProjectPath

LOCK_PATH = Path(".harness/version.lock")
APPLY_HINT = "Run mise run harness:initialize and commit the resulting harness changes."

Sha256Digest = NewType("Sha256Digest", str)


@dataclass(frozen=True, slots=True)
class HarnessLock:
    """Source inventory for the currently supported persisted lock format."""

    format_version: ClassVar[int] = 1
    files: dict[ProjectPath, Sha256Digest]


@dataclass(frozen=True, slots=True)
class LockComparison:
    """Changes in source hashes since the last recorded lock."""

    source_count: int
    added: tuple[ProjectPath, ...]
    removed: tuple[ProjectPath, ...]
    changed: tuple[ProjectPath, ...]
