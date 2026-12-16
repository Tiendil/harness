"""Shared harness value types."""

from enum import StrEnum
from typing import NewType

ProjectPath = NewType("ProjectPath", str)
Sha256Digest = NewType("Sha256Digest", str)


class AssetKind(StrEnum):
    """Collections available to install from the catalog."""

    SPECS = "specs"
    WORKFLOWS = "workflows"
    SKILLS = "skills"
    AGENTS_MD = "agents.md.d"
    WORKERS = "workers"
