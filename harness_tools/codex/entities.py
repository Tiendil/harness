"""Resolved worker role definitions."""

from dataclasses import dataclass
from pathlib import Path

from harness_tools.project import WorkerRoleName


@dataclass(frozen=True, slots=True)
class WorkerRole:
    """Role resolved from inline settings or a preset."""

    name: WorkerRoleName
    description: str | Path
    fragments: tuple[Path, ...]
    preset: Path | None = None
