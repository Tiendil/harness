"""Tests for mise task discovery and dotfile application."""

import json
import os
import shlex
import subprocess  # noqa: S404
from pathlib import Path

import pytest

from harness_tools.domain import ProjectPath
from harness_tools.mise import MiseTask, apply_dotfile, project_tasks, tasks_by_tags
from harness_tools.mise.errors import InvalidTaskTagsError
from harness_tools.mise.operations import _parse_task_tags


class TestParseTaskTags:
    """Verify how mise tag metadata becomes a set of tags."""

    @pytest.mark.parametrize("tags", [[], ["ci"], ["agent"], ["ci", "agent-ask", "ci"]])
    def test_preserves_distinct_tags(self, tags: list[str]) -> None:
        """Retain tags even when the task has no agent permission."""
        assert _parse_task_tags("selected", tags) == frozenset(tags)

    @pytest.mark.parametrize(
        ("tags", "message"),
        [
            (None, "tags must be an array"),
            ("agent", "tags must be an array"),
            (["agent", 1], "tags must be strings"),
            (["agent", "agent-ask"], ".*both"),
        ],
    )
    def test_rejects_invalid_tags(self, tags: object, message: str) -> None:
        """Require string tags and reject conflicting agent permissions."""
        name = "harness:specs:return"
        with pytest.raises(InvalidTaskTagsError, match=f"task {name!r} {message}"):
            _parse_task_tags(name, tags)


class TestProjectTasks:
    """Verify discovery of tasks from the target checkout."""

    def test_requests_all_project_tasks(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Discover hidden tasks without restricting the result to particular tags."""
        invocation = tmp_path / "invocation"
        _use_mise_command(tmp_path, monkeypatch, f'printf "%s\\n" "$@" >> {shlex.quote(str(invocation))}\necho "[]"')

        project_tasks(tmp_path)

        arguments = invocation.read_text(encoding="utf-8").splitlines()
        assert arguments[:2] == ["tasks", "ls"]
        assert sorted(arguments[2:]) == ["--hidden", "--json", "--no-global"]

    def test_excludes_tasks_from_ancestor_configuration(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Keep project tasks and their complete tag sets, excluding outside sources."""
        project = tmp_path / "project"
        project.mkdir()
        tasks = [
            {"name": "outside", "description": "Ancestor", "source": str(tmp_path / "mise.toml"), "tags": ["agent"]},
            {"name": "inside", "description": "Project", "source": str(project / "mise.toml"), "tags": ["agent"]},
            {"name": "ask", "description": "Approval", "source": "tasks.toml", "tags": ["other", "agent-ask"]},
            {"name": "ci", "description": "Build", "source": "ci.toml", "tags": ["ci"]},
            {"name": "plain", "description": "Plain", "source": "tasks.toml", "tags": []},
        ]
        _use_mise_output(tmp_path, monkeypatch, tasks)

        listed = project_tasks(project)

        assert [(task.name, task.description, task.source, task.tags) for task in listed] == [
            ("inside", "Project", ProjectPath("mise.toml"), frozenset({"agent"})),
            ("ask", "Approval", ProjectPath("tasks.toml"), frozenset({"other", "agent-ask"})),
            ("ci", "Build", ProjectPath("ci.toml"), frozenset({"ci"})),
            ("plain", "Plain", ProjectPath("tasks.toml"), frozenset[str]()),
        ]

    def test_empty_task_list(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Return no tasks when mise reports none."""
        _use_mise_output(tmp_path, monkeypatch, [])

        assert not project_tasks(tmp_path)

    def test_relative_project_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Resolve a relative checkout root before filtering task sources."""
        (tmp_path / "project").mkdir()
        monkeypatch.chdir(tmp_path)
        tasks = [{"name": "selected", "description": "Selected task", "source": "mise.toml", "tags": ["agent"]}]
        _use_mise_output(tmp_path, monkeypatch, tasks)

        listed = project_tasks(Path("project"))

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
            project_tasks(tmp_path)

    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ([{"name": "missing", "description": "Missing tags", "source": "mise.toml"}], "tags must be an array"),
            (
                [{"name": "conflict", "description": "", "source": "mise.toml", "tags": ["agent", "agent-ask"]}],
                "both",
            ),
        ],
    )
    def test_rejects_invalid_task_tags(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: object, message: str
    ) -> None:
        """Report missing or conflicting task tags through the harness error hierarchy."""
        _use_mise_output(tmp_path, monkeypatch, payload)

        with pytest.raises(InvalidTaskTagsError, match=message):
            project_tasks(tmp_path)


class TestTasksByTags:
    """Verify tag selection independently of discovery."""

    def test_matches_any_tag_once_in_input_order(self) -> None:
        """Return each match once even when several requested tags apply."""
        source = ProjectPath("mise.toml")
        upload = MiseTask("upload", "Upload", source, frozenset({"ci", "release"}))
        build = MiseTask("build", "Build", source, frozenset({"ci"}))
        test = MiseTask("test", "Test", source, frozenset({"agent"}))
        publish = MiseTask("publish", "Publish", source, frozenset({"release"}))

        assert tasks_by_tags(iter((upload, test, build, publish)), "release", "ci") == (upload, build, publish)

    @pytest.mark.parametrize("tags", [(), ("missing",)])
    def test_no_matching_tags(self, tags: tuple[str, ...]) -> None:
        """An empty or unrelated request matches no tasks."""
        task = MiseTask("test", "Test", ProjectPath("mise.toml"), frozenset({"ci"}))

        matches = tasks_by_tags([task], *tags)

        assert isinstance(matches, tuple)
        assert not matches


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
