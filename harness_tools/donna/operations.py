"""Discover workflows configured in a project through Donna."""

import json
import subprocess  # noqa: S404
from pathlib import Path
from typing import cast

from harness_tools.donna.entities import DonnaWorkflowMetadata


def _workflow_metadata(line: str) -> DonnaWorkflowMetadata | None:
    payload = cast(object, json.loads(line))
    if not isinstance(payload, dict):
        raise ValueError("Donna metadata must be an object")
    record = cast(dict[str, object], payload)
    if record.get("artifact_kind") != "donna.lib.workflow":
        return None

    artifact_id = record.get("artifact_id")
    title = record.get("artifact_title")
    content = record.get("content")
    if not isinstance(artifact_id, str) or not isinstance(title, str) or not isinstance(content, str):
        raise ValueError("Donna workflow metadata must include an ID, title, and content")
    return DonnaWorkflowMetadata(artifact_id, title, content)


def workflows(project_root: Path) -> tuple[DonnaWorkflowMetadata, ...] | None:
    """Read workflow metadata when the target project configures Donna."""
    if not (project_root / "donna.toml").is_file():
        return None

    result = subprocess.run(  # noqa: S603, S607
        ["donna", "-p", "automation", "--config", "donna.toml", "list"],
        cwd=project_root,
        capture_output=True,
        text=True,
        check=True,
    )
    return tuple(workflow for line in result.stdout.splitlines() if (workflow := _workflow_metadata(line)) is not None)
