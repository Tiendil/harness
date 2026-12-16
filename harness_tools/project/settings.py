"""Resolve checkout roots and load shared configuration."""

import re
from pathlib import Path
from typing import cast

from harness_tools.core import HarnessError, read_toml
from harness_tools.domain import AssetKind
from harness_tools.project.entities import (
    AGENTS_MD_ROOT,
    SKILLS_ROOT,
    SPECIFICATIONS_ROOT,
    WORKERS_ROOT,
    WORKFLOWS_ROOT,
    AgentsMdConfig,
    CatalogPath,
    Checkout,
    CodexConfig,
    HarnessConfig,
    ImportedWorkerRoleConfig,
    InlineWorkerRoleConfig,
    RepositoryConfig,
    SkillsConfig,
    SpecificationsConfig,
    WorkerRoleConfig,
    WorkerRoleName,
    WorkersConfig,
    WorkflowsConfig,
)

CONFIG_PATH = Path(".harness/config.toml")
LOCK_PATH = Path(".harness/version.lock")


def discover_checkout(project_root: Path) -> Checkout:
    """Find the harness checkout from the location of this package."""
    return Checkout(harness_root=Path(__file__).resolve().parents[2], project_root=project_root.resolve())


def _table(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be a table")
    return cast(dict[str, object], value)


def _nonempty_text(value: object, message: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(message)
    return value


def _strings(value: object, message: str, *, nonempty: bool = False) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ValueError(message)
    entries = cast(list[object], value)
    if not all(isinstance(entry, str) for entry in entries):
        raise ValueError(message)
    strings = tuple(cast(list[str], entries))
    if nonempty and any(not entry.strip() for entry in strings):
        raise ValueError(message)
    return strings


def _paths(value: object, message: str) -> tuple[Path, ...]:
    return tuple(Path(entry) for entry in _strings(value, message, nonempty=True))


def _catalog_paths(value: object, kind: str) -> tuple[CatalogPath, ...]:
    names = _strings(value, f"{kind} selection must be an array of non-empty paths", nonempty=True)
    for name in names:
        path = Path(name)
        if path.is_absolute() or path == Path(".") or ".." in path.parts:
            raise ValueError(f"{kind} catalog path must be relative to its collection: {name!r}")
    return tuple(CatalogPath(name) for name in names)


def _catalog_root(value: object, kind: str, project_root: Path) -> Path:
    root = _nonempty_text(value, f"{kind} install root must be a non-empty path")
    path = Path(root)
    if path.is_absolute() or not (project_root / path).resolve().is_relative_to(project_root):
        raise ValueError(f"{kind} install root must be relative to the project checkout: {root!r}")
    return path


def _specifications(config: dict[str, object], project_root: Path) -> SpecificationsConfig:
    section = _table(config.get("specifications", {}), "specifications")
    return SpecificationsConfig(
        root=_catalog_root(section.get("root", SPECIFICATIONS_ROOT), "specs", project_root),
        specs=_catalog_paths(section.get("specs", []), "specs"),
    )


def _workflows(config: dict[str, object], project_root: Path) -> WorkflowsConfig:
    section = _table(config.get("workflows", {}), "workflows")
    return WorkflowsConfig(
        root=_catalog_root(section.get("root", WORKFLOWS_ROOT), "workflows", project_root),
        fragments=_catalog_paths(section.get("fragments", []), "workflows"),
    )


def _skills(config: dict[str, object], project_root: Path) -> SkillsConfig:
    section = _table(config.get("skills", {}), "skills")
    return SkillsConfig(
        root=_catalog_root(section.get("root", SKILLS_ROOT), "skills", project_root),
        shared=_catalog_paths(section.get("shared", []), "skills"),
    )


def _agents_md(config: dict[str, object], project_root: Path) -> AgentsMdConfig:
    section = _table(config.get("agents_md"), "[agents_md]")
    return AgentsMdConfig(
        root=_catalog_root(section.get("root", AGENTS_MD_ROOT), "agents_md", project_root),
        shared=_catalog_paths(section.get("shared", []), "agents_md"),
        fragments=_paths(section.get("fragments"), "agents_md.fragments must be an array of fragment paths."),
        embedded_specs=_paths(
            section.get("embedded_specs", []), "agents_md.embedded_specs must be an array of specification paths."
        ),
        index_goal_prefixes_to_remove=_strings(
            section.get("index_goal_prefixes_to_remove", []),
            "agents_md.index_goal_prefixes_to_remove must be an array of strings.",
        ),
    )


def _codex(config: dict[str, object]) -> CodexConfig:
    section = _table(config.get("codex", {}), "codex")
    return CodexConfig(
        enabled_mcp_servers=_strings(
            section.get("enabled_mcp_servers", []),
            "codex.enabled_mcp_servers must be an array of server names",
            nonempty=True,
        )
    )


def _worker_name(value: object, label: str) -> WorkerRoleName:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value):
        raise ValueError(f"{label} name must start with a letter or digit and contain only letters, digits, _ or -")
    return WorkerRoleName(value)


def _worker_description(value: object, label: str) -> str | Path:
    if isinstance(value, dict):
        table = cast(dict[str, object], value)
        message = f"{label} description table must contain a single non-empty 'file' path"
        if len(table) != 1:
            raise ValueError(message)
        return Path(_nonempty_text(table.get("file"), message))
    return _nonempty_text(value, f"{label} must have a non-empty description")


def _inline_role(entry: dict[str, object], label: str) -> InlineWorkerRoleConfig:
    return InlineWorkerRoleConfig(
        name=_worker_name(entry.get("name"), label),
        description=_worker_description(entry.get("description"), label),
        fragments=_paths(entry.get("fragments"), f"{label} fragments must be an array of file paths"),
    )


def _worker_role(entry: dict[str, object], label: str) -> WorkerRoleConfig:
    if "import" not in entry:
        return _inline_role(entry, label)

    preset = Path(_nonempty_text(entry["import"], f"{label} import must be a non-empty file path"))
    return ImportedWorkerRoleConfig(
        preset=preset,
        name=_worker_name(entry["name"], label) if "name" in entry else None,
        description=_worker_description(entry["description"], label) if "description" in entry else None,
        fragments=(
            _paths(entry["fragments"], f"{label} fragments must be an array of file paths")
            if "fragments" in entry
            else None
        ),
    )


def _workers(config: dict[str, object], project_root: Path) -> WorkersConfig:
    section = _table(config.get("workers", {}), "workers")
    entries = section.get("role", [])
    if not isinstance(entries, list):
        raise ValueError("workers.role must be an array of tables")

    roles = []
    for index, entry in enumerate(cast(list[object], entries), start=1):
        label = f"workers.role entry {index}"
        roles.append(_worker_role(_table(entry, label), label))
    return WorkersConfig(
        roles=tuple(roles),
        root=_catalog_root(section.get("root", WORKERS_ROOT), "workers", project_root),
        shared=_catalog_paths(section.get("shared", []), "workers"),
    )


def _repository(config: dict[str, object]) -> RepositoryConfig | None:
    if "repository" not in config:
        return None
    section = _table(config["repository"], "repository")
    return RepositoryConfig(
        url=_nonempty_text(section.get("url"), "repository.url must be a non-empty string"),
        ref=_nonempty_text(section.get("ref"), "repository.ref must be a non-empty string"),
    )


def _validate_shared_files(checkout: Checkout, config: HarnessConfig) -> None:
    for field, kind, root, names in (
        ("agents_md.shared", AssetKind.AGENTS_MD, config.agents_md.root, config.agents_md.shared),
        ("workers.shared", AssetKind.WORKERS, config.workers.root, config.workers.shared),
    ):
        catalog = checkout.harness_root / "catalog" / kind
        installed = (checkout.project_root / root).resolve()
        for name in names:
            if name.endswith(("/", "/.")) or (catalog / name).is_dir() or (installed / name).is_dir():
                raise HarnessError(f"{field} requires individual files. {name!r} names a directory.")


def _validate_shared_skills(checkout: Checkout, skills: SkillsConfig) -> None:
    catalog = checkout.harness_root / "catalog" / AssetKind.SKILLS
    installed = (checkout.project_root / skills.root).resolve()
    for name in skills.shared:
        if not any((root / name / "SKILL.md").is_file() for root in (catalog, installed)):
            raise HarnessError(
                f"skills.shared entry {name!r} must name a directory containing SKILL.md in the catalog or project"
            )


def read_config(checkout: Checkout) -> HarnessConfig:
    """Read and validate every supported section of the harness configuration."""
    project_root = checkout.project_root.resolve()
    raw = read_toml(project_root / CONFIG_PATH)
    config = HarnessConfig(
        agents_md=_agents_md(raw, project_root),
        skills=_skills(raw, project_root),
        specifications=_specifications(raw, project_root),
        workflows=_workflows(raw, project_root),
        codex=_codex(raw),
        workers=_workers(raw, project_root),
        repository=_repository(raw),
    )
    _validate_shared_files(checkout, config)
    _validate_shared_skills(checkout, config.skills)
    return config


def read_worker_preset(path: Path, label: str) -> InlineWorkerRoleConfig:
    """Read a complete worker role preset with unresolved file references."""
    try:
        definition = read_toml(path)
    except (OSError, ValueError) as error:
        raise ValueError(f"Could not load {label}: {error}") from error
    if "import" in definition:
        raise ValueError(f"{label} must define a role directly")
    return _inline_role(definition, label)
