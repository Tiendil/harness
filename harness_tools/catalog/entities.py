"""Kinds and mappings in the shared catalog."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from harness_tools.project import CatalogPath


class AssetKind(StrEnum):
    """Collections available to install from the catalog."""

    SPECS = "specs"
    WORKFLOWS = "workflows"
    SKILLS = "skills"
    AGENTS_MD = "agents.md.d"
    WORKERS = "workers"


class CopyDirection(StrEnum):
    """Direction of a catalog synchronization."""

    INSTALL = "install"
    RETURN = "return"


@dataclass(frozen=True, slots=True)
class CatalogCollectionMapping:
    """Selected catalog entries mapped between their source and installed roots."""

    source_directory: Path
    installed_directory: Path
    names: tuple[CatalogPath, ...]


@dataclass(frozen=True, slots=True)
class CatalogFileMapping:
    """Paths of a catalog file and its installed counterpart."""

    source: Path
    installed: Path
