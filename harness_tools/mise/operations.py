"""Run mise operations in the target checkout."""

import json
import subprocess  # noqa: S404
from collections.abc import Iterable
from pathlib import Path
from typing import cast

from harness_tools.domain import project_path
from harness_tools.mise.entities import AgentTaskTag, MiseTask
from harness_tools.mise.errors import InvalidTaskTagsError


def _parse_task_tags(name: str, tags: object) -> frozenset[str]:
    """Read all tags and reject conflicting agent permissions."""
    if not isinstance(tags, list):
        raise InvalidTaskTagsError(f"Mise task {name!r} tags must be an array")
    values = cast(list[object], tags)
    if not all(isinstance(value, str) for value in values):
        raise InvalidTaskTagsError(f"Mise task {name!r} tags must be strings")
    parsed = frozenset(cast(list[str], values))
    if len(parsed.intersection(AgentTaskTag)) > 1:
        raise InvalidTaskTagsError(f"Mise task {name!r} cannot have both {' and '.join(AgentTaskTag)} tags")
    return parsed


def project_tasks(project_root: Path) -> tuple[MiseTask, ...]:  # noqa: CCR001
    """List tasks sourced from the target checkout, including vendored tasks."""
    project_root = project_root.resolve()
    result = subprocess.run(  # noqa: S603, S607
        ["mise", "tasks", "ls", "--json", "--no-global", "--hidden"],
        cwd=project_root,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    entries = cast(object, json.loads(result.stdout))
    if not isinstance(entries, list):
        raise ValueError("Mise task metadata must be an array")

    tasks = []
    for entry in cast(list[object], entries):
        if not isinstance(entry, dict):
            raise ValueError("Mise task metadata entries must be objects")
        task = cast(dict[str, object], entry)
        source = task.get("source")
        if not isinstance(source, str):
            raise ValueError("Mise task source must be a path")
        source_path = (project_root / source).resolve()
        if not source_path.is_relative_to(project_root):
            continue
        name, description = task.get("name"), task.get("description")
        if not isinstance(name, str) or not isinstance(description, str):
            raise ValueError("Mise task name and description must be strings")
        tags = _parse_task_tags(name, task.get("tags"))
        tasks.append(MiseTask(name, description, project_path(project_root, source_path), tags))
    return tuple(tasks)


def tasks_by_tags(tasks: Iterable[MiseTask], *tags: str) -> tuple[MiseTask, ...]:
    """Select tasks with any requested tag, preserving their input order."""
    return tuple(task for task in tasks if not task.tags.isdisjoint(tags))


def apply_dotfile(project_root: Path, destination: Path) -> None:
    """Apply the configured mise dotfile in the target checkout."""
    subprocess.run(  # noqa: S603, S607
        ["mise", "dot", "apply", "--yes", str(destination)], cwd=project_root, check=True
    )
