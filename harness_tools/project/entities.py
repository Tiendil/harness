"""Checkout context and the harness configuration schema."""

from dataclasses import dataclass
from pathlib import Path
from typing import NewType

CatalogPath = NewType("CatalogPath", str)
WorkerRoleName = NewType("WorkerRoleName", str)


@dataclass(frozen=True, slots=True)
class Checkout:
    """Roots of the harness sources and the checkout receiving them."""

    harness_root: Path
    project_root: Path


@dataclass(frozen=True, slots=True)
class SpecificationsConfig:
    """Shared specification selections and their installation root."""

    root: Path = Path("specs")
    specs: tuple[CatalogPath, ...] = ()


@dataclass(frozen=True, slots=True)
class WorkflowsConfig:
    """Shared workflow fragment selections and their installation root."""

    root: Path = Path(".harness/workflows")
    fragments: tuple[CatalogPath, ...] = ()


@dataclass(frozen=True, slots=True)
class AgentsMdConfig:
    """Instruction fragment and specification index settings."""

    fragments: tuple[Path, ...]
    skipped_fragments: tuple[Path, ...]
    embedded_specs: tuple[Path, ...] = ()
    index_goal_prefixes_to_remove: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CodexConfig:
    """Settings for generating Codex configuration."""

    enabled_mcp_servers: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class InlineWorkerRoleConfig:
    """A complete worker role definition with unresolved file references."""

    name: WorkerRoleName
    description: str | Path
    fragments: tuple[Path, ...]


@dataclass(frozen=True, slots=True)
class ImportedWorkerRoleConfig:
    """A reference to a worker preset with optional whole-field overrides."""

    preset: Path
    name: WorkerRoleName | None = None
    description: str | Path | None = None
    fragments: tuple[Path, ...] | None = None


type WorkerRoleConfig = InlineWorkerRoleConfig | ImportedWorkerRoleConfig


@dataclass(frozen=True, slots=True)
class WorkersConfig:
    """Worker role entries in configuration order."""

    roles: tuple[WorkerRoleConfig, ...] = ()


@dataclass(frozen=True, slots=True)
class RepositoryConfig:
    """The repository and reference used to bootstrap a vendored harness."""

    url: str
    ref: str


@dataclass(frozen=True, slots=True)
class HarnessConfig:
    """Typed settings from a target checkout's harness configuration."""

    skills: tuple[CatalogPath, ...] = ()
    specifications: SpecificationsConfig = SpecificationsConfig()
    workflows: WorkflowsConfig = WorkflowsConfig()
    agents_md: AgentsMdConfig | None = None
    codex: CodexConfig = CodexConfig()
    workers: WorkersConfig = WorkersConfig()
    repository: RepositoryConfig | None = None
