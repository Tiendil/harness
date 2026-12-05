"""Tests for retrieving workflow metadata from Donna."""

import json
import os
import shlex
import subprocess  # noqa: S404
from pathlib import Path

import pytest

from harness_tools.donna import DonnaWorkflowMetadata, workflows


@pytest.fixture(name="project_root")
def _project_root(tmp_path: Path) -> Path:
    root = tmp_path / "target checkout"
    root.mkdir()
    (root / "donna.toml").write_text("version = 1\n", encoding="utf-8")
    return root


class TestWorkflows:
    """Verify Donna discovery and its external tool boundary."""

    def test_missing_donna_configuration(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Return no discovery result without invoking Donna."""
        _use_donna_command(tmp_path, monkeypatch, "exit 9")

        assert workflows(tmp_path) is None

    def test_uses_target_root_and_explicit_config(
        self, project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Ask Donna for automation-mode metadata from the configured checkout."""
        invocation = tmp_path / "invocation"
        body = f'printf "%s\\n" "$PWD" "$@" > {shlex.quote(str(invocation))}'
        _use_donna_command(tmp_path, monkeypatch, body)

        workflows(project_root)

        assert invocation.read_text(encoding="utf-8").splitlines() == [
            str(project_root),
            "-p",
            "automation",
            "--config",
            "donna.toml",
            "list",
        ]

    def test_preserves_discovery_order_and_filters_other_records(
        self, project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Keep workflow records in Donna's order and ignore unrelated metadata."""
        records = [
            {"message": "List artifacts"},
            {
                "artifact_kind": "donna.lib.workflow",
                "artifact_id": "@/workflows/last.donna.md",
                "artifact_title": "Last",
                "content": "Last summary",
            },
            {"artifact_kind": "donna.lib.text", "artifact_id": "@/workflows/note.md"},
            {
                "artifact_kind": "donna.lib.workflow",
                "artifact_id": "@/workflows/first.donna.md",
                "artifact_title": "First",
                "content": "First summary\nMore details",
            },
        ]
        output = "\n".join(json.dumps(record) for record in records)
        _use_donna_command(tmp_path, monkeypatch, f"printf '%s\\n' {shlex.quote(output)}")

        assert workflows(project_root) == (
            DonnaWorkflowMetadata("@/workflows/last.donna.md", "Last", "Last summary"),
            DonnaWorkflowMetadata("@/workflows/first.donna.md", "First", "First summary\nMore details"),
        )

    @pytest.mark.parametrize("output", ["", '{"message": "List artifacts"}\n'])
    def test_empty_workflow_list(
        self, project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: str
    ) -> None:
        """Return an empty tuple when Donna finds no workflows."""
        _use_donna_command(tmp_path, monkeypatch, f"printf '%s' {shlex.quote(output)}")

        assert workflows(project_root) == ()

    def test_invalid_json(self, project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Reject a malformed automation response."""
        _use_donna_command(tmp_path, monkeypatch, "printf '%s\\n' 'invalid JSON'")

        with pytest.raises(json.JSONDecodeError, match="Expecting value"):
            workflows(project_root)

    @pytest.mark.parametrize(
        ("record", "message"),
        [
            ([], "metadata must be an object"),
            (
                {"artifact_kind": "donna.lib.workflow", "artifact_title": "Workflow", "content": "Summary"},
                "must include an ID, title, and content",
            ),
            (
                {
                    "artifact_kind": "donna.lib.workflow",
                    "artifact_id": "@/workflows/check.donna.md",
                    "artifact_title": 1,
                    "content": "Summary",
                },
                "must include an ID, title, and content",
            ),
            (
                {
                    "artifact_kind": "donna.lib.workflow",
                    "artifact_id": "@/workflows/check.donna.md",
                    "artifact_title": "Workflow",
                    "content": None,
                },
                "must include an ID, title, and content",
            ),
        ],
    )
    def test_invalid_metadata(
        self, project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record: object, message: str
    ) -> None:
        """Reject malformed workflow records at the Donna boundary."""
        _use_donna_command(tmp_path, monkeypatch, f"printf '%s\\n' {shlex.quote(json.dumps(record))}")

        with pytest.raises(ValueError, match=message):
            workflows(project_root)

    def test_subprocess_failure(self, project_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Preserve Donna's nonzero process status."""
        _use_donna_command(tmp_path, monkeypatch, "exit 9")

        with pytest.raises(subprocess.CalledProcessError) as error:
            workflows(project_root)

        assert error.value.returncode == 9


def _use_donna_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    executable = tmp_path / "donna"
    executable.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
