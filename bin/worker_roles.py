"""Load worker role definitions from harness configuration and preset files."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import NewType


WorkerRoleName = NewType("WorkerRoleName", str)


@dataclass(frozen=True, slots=True)
class WorkerRole:
    name: WorkerRoleName
    description: str | Path
    fragments: tuple[Path, ...]
    preset: Path | None = None


def _parse_name(value: object, label: str) -> WorkerRoleName:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", value):
        raise ValueError(f"{label} name must start with a letter or digit and contain only letters, digits, _ or -")
    return WorkerRoleName(value)


def _parse_description(value: object, directory: Path, label: str) -> str | Path:
    if isinstance(value, dict):
        path = value.get("file")
        if len(value) != 1 or not isinstance(path, str) or not path.strip():
            raise ValueError(f"{label} description table must contain a single non-empty 'file' path")
        return directory / path
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must have a non-empty description")
    return value


def _parse_fragments(value: object, directory: Path, label: str) -> tuple[Path, ...]:
    if not isinstance(value, list) or not all(isinstance(path, str) and path.strip() for path in value):
        raise ValueError(f"{label} fragments must be an array of file paths")
    return tuple(directory / path for path in value)


def _parse_role(definition: dict[str, object], directory: Path, label: str) -> WorkerRole:
    return WorkerRole(
        name=_parse_name(definition.get("name"), label),
        description=_parse_description(definition.get("description"), directory, label),
        fragments=_parse_fragments(definition.get("fragments"), directory, label),
    )


def _load_role(entry: dict[str, object], project_root: Path, label: str) -> WorkerRole:
    if "import" not in entry:
        return _parse_role(entry, project_root, label)

    import_path = entry["import"]
    if not isinstance(import_path, str) or not import_path.strip():
        raise ValueError(f"{label} import must be a non-empty file path")

    preset_path = project_root / import_path
    preset_label = f"{label} preset {import_path!r}"
    try:
        with preset_path.open("rb") as preset_file:
            definition = tomllib.load(preset_file)
    except (OSError, ValueError) as error:
        raise ValueError(f"Could not load {preset_label}: {error}") from error

    if "import" in definition:
        raise ValueError(f"{preset_label} must define a role directly")
    preset = _parse_role(definition, preset_path.parent, preset_label)

    name = preset.name
    description = preset.description
    fragments = preset.fragments
    if "name" in entry:
        name = _parse_name(entry["name"], label)
    if "description" in entry:
        description = _parse_description(entry["description"], project_root, label)
    if "fragments" in entry:
        fragments = _parse_fragments(entry["fragments"], project_root, label)
    return WorkerRole(name=name, description=description, fragments=fragments, preset=preset_path)


def load_worker_roles(project_root: Path, config: dict[str, object]) -> list[WorkerRole]:
    """Resolve inline and imported roles in configuration order."""
    workers = config.get("workers", {})
    if not isinstance(workers, dict):
        raise ValueError("workers must be a table")

    entries = workers.get("role", [])
    if not isinstance(entries, list):
        raise ValueError("workers.role must be an array of tables")

    roles = []
    names = set()
    for index, entry in enumerate(entries, start=1):
        label = f"workers.role entry {index}"
        if not isinstance(entry, dict):
            raise ValueError(f"{label} must be a table")
        role = _load_role(entry, project_root, label)
        if role.name in names:
            raise ValueError(f"Duplicate Codex role name: {role.name}")
        names.add(role.name)
        roles.append(role)
    return roles
