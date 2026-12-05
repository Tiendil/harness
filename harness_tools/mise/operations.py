"""Run mise operations in the target checkout."""

import json
import subprocess  # noqa: S404
from pathlib import Path
from typing import cast

from harness_tools.domain import project_path
from harness_tools.mise.entities import AgentTask


def agent_tasks(project_root: Path) -> tuple[AgentTask, ...]:  # noqa: CCR001
    """List agent-tagged tasks sourced from the target checkout."""
    project_root = project_root.resolve()
    result = subprocess.run(  # noqa: S603, S607
        ["mise", "tasks", "ls", "--json", "--no-global", "--hidden", "--tag", "agent"],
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
        tasks.append(AgentTask(name, description, project_path(project_root, source_path)))
    return tuple(tasks)


def apply_dotfile(project_root: Path, destination: Path) -> None:
    """Apply the configured mise dotfile in the target checkout."""
    subprocess.run(  # noqa: S603, S607
        ["mise", "dot", "apply", "--yes", str(destination)], cwd=project_root, check=True
    )
