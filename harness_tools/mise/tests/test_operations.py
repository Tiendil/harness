"""Tests for mise task discovery and dotfile application."""

import json
import os
import shlex
import subprocess  # noqa: S404
from pathlib import Path

import pytest

from harness_tools.mise import agent_tasks, apply_dotfile


class TestAgentTasks:
    """Verify selection of agent-tagged tasks from the target."""

    def test_excludes_tasks_from_ancestor_configuration(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Keep project task names, descriptions, and relative sources."""
        project = tmp_path / "project"
        project.mkdir()
        tasks = [
            {"name": "outside", "description": "Ancestor task", "source": str(tmp_path / "mise.toml")},
            {"name": "inside", "description": "Project task", "source": str(project / "mise.toml")},
        ]
        _use_mise_output(tmp_path, monkeypatch, tasks)

        listed = agent_tasks(project)

        assert [(task.name, task.description, task.source) for task in listed] == [
            ("inside", "Project task", "mise.toml"),
        ]

    def test_empty_task_list(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Return no tasks when mise reports none."""
        _use_mise_output(tmp_path, monkeypatch, [])

        assert not agent_tasks(tmp_path)

    def test_relative_project_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Resolve a relative checkout root before filtering task sources."""
        (tmp_path / "project").mkdir()
        monkeypatch.chdir(tmp_path)
        tasks = [{"name": "selected", "description": "Selected task", "source": "mise.toml"}]
        _use_mise_output(tmp_path, monkeypatch, tasks)

        listed = agent_tasks(Path("project"))

        assert len(listed) == 1
        assert listed[0].source == "mise.toml"

    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ({}, "metadata must be an array"),
            ([None], "entries must be objects"),
            ([{"name": "invalid"}], "source must be a path"),
            ([{"source": "mise.toml"}], "name and description must be strings"),
        ],
    )
    def test_rejects_malformed_metadata(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: object, message: str
    ) -> None:
        """Report invalid task metadata at the mise boundary."""
        _use_mise_output(tmp_path, monkeypatch, payload)

        with pytest.raises(ValueError, match=message):
            agent_tasks(tmp_path)


class TestApplyDotfile:
    """Verify the mise command used to apply a dotfile."""

    def test_targets_project_checkout(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Pass the destination as one argument from the target checkout."""
        project = tmp_path / "target checkout"
        project.mkdir()
        destination = project / "AGENTS.md"
        invocation = tmp_path / "invocation"
        _use_mise_command(tmp_path, monkeypatch, f'printf "%s\\n" "$PWD" "$@" > {shlex.quote(str(invocation))}')

        apply_dotfile(project, destination)

        assert invocation.read_text(encoding="utf-8").splitlines() == [
            str(project),
            "dot",
            "apply",
            "--yes",
            str(destination),
        ]

    def test_propagates_process_failure(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Preserve the exit status when mise fails."""
        _use_mise_command(tmp_path, monkeypatch, "exit 7")

        with pytest.raises(subprocess.CalledProcessError) as error:
            apply_dotfile(tmp_path, tmp_path / "AGENTS.md")

        assert error.value.returncode == 7


def _use_mise_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tasks: object) -> None:
    payload = shlex.quote(json.dumps(tasks))
    _use_mise_command(tmp_path, monkeypatch, f"printf '%s\\n' {payload}")


def _use_mise_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    mise = tmp_path / "mise"
    mise.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    mise.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
