"""Tests for command failures and lock diagnostics at the CLI boundary."""

import os
import sys
from pathlib import Path

import pytest

from harness_tools.cli.cli import _report_lock, main
from harness_tools.core import HarnessError
from harness_tools.domain import ProjectPath
from harness_tools.lock import LockComparison, record_lock
from harness_tools.project import Checkout


class TestMain:
    """Verify the exit status and diagnostics for harness failures."""

    @pytest.mark.parametrize(
        "command",
        [
            (
                "agents-md",
                "agents.md.d",
                '[agents_md]\nroot = "custom/agents.md.d"\nshared = ["input.md"]\n'
                'fragments = ["custom/agents.md.d/input.md"]\n',
            ),
            (
                "agents-md",
                "specs",
                '[agents_md]\nfragments = []\n[specifications]\nroot = "custom/specs"\nspecs = ["input.md"]\n',
            ),
            (
                "codex-roles",
                "workers",
                '[agents_md]\nfragments = []\n[workers]\nroot = "custom/workers"\nshared = ["input.md"]\n'
                '[[workers.role]]\nname = "editor"\ndescription = "Editor"\nfragments = ["custom/workers/input.md"]\n',
            ),
        ],
    )
    def test_generation_reports_how_to_install_a_missing_input(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        command: tuple[str, str, str],
    ) -> None:
        """Point to the required installed copy and the command for its collection."""
        target, collection, settings = command
        config = tmp_path / ".harness/config.toml"
        config.parent.mkdir()
        config.write_text(settings, encoding="utf-8")
        source = tmp_path / "vendor/catalog" / collection / "input.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Available in catalog")
        installed = tmp_path / "custom" / collection / "input.md"
        monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(tmp_path), "generate", target])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert str(installed) in captured.err
        assert f"mise run harness:tools -- sync install {collection}" in captured.err
        assert not installed.exists()

    def test_missing_local_preset_does_not_suggest_installation(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An unselected file under the worker root belongs to the project."""
        config = tmp_path / ".harness/config.toml"
        config.parent.mkdir()
        config.write_text(
            '[agents_md]\nfragments = []\n[workers]\nshared = ["shared.toml"]\n'
            '[[workers.role]]\nimport = ".harness/workers/local.toml"\n',
            encoding="utf-8",
        )
        monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(tmp_path), "generate", "codex-roles"])

        assert main() == 1
        captured = capsys.readouterr()
        assert ".harness/workers/local.toml" in captured.err
        assert "sync install" not in captured.err

    def test_generation_reports_harness_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Preserve the generation context and the underlying error message."""

        def fail_generation(_checkout: Checkout) -> None:
            raise HarnessError("Invalid generator input")

        monkeypatch.setattr("harness_tools.cli.cli.generate_config", fail_generation)
        monkeypatch.setattr(
            sys, "argv", ["harness_tools", "--project-root", str(tmp_path), "generate", "codex-config"]
        )

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "Could not generate Codex configuration" in captured.err
        assert "Invalid generator input" in captured.err

    def test_lock_record_reports_conflicting_catalog_mappings(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Identify the conflicting destination and leave the lock absent."""
        config = tmp_path / ".harness/config.toml"
        config.parent.mkdir()
        config.write_text(
            '[agents_md]\nfragments = []\n[specifications]\nspecs = ["shared.md"]\n'
            '[workflows]\nroot = "specs"\nfragments = ["shared.md"]\n',
            encoding="utf-8",
        )
        monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(tmp_path), "lock", "record"])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert ".harness/version.lock" in captured.err
        assert "shared.md" in captured.err
        assert not (tmp_path / ".harness/version.lock").exists()

    def test_return_recognizes_deleted_catalog_file(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Report a deletion instead of silently publishing the installed file again."""
        project = tmp_path / "project"
        checkout = _discover_checkout(project)
        harness = checkout.harness_root
        source = harness / "catalog/specs/shared/file.md"
        installed = project / "specs/shared/file.md"
        config = '[agents_md]\nfragments = []\n[specifications]\nspecs = ["shared"]\n'
        for path, content in (
            (project / ".harness/config.toml", config),
            (harness / ".harness/AGENTS.md.tera", "Template"),
            (harness / "catalog/codex/config.toml", ""),
            (source, "Shared"),
            (installed, "Shared"),
            (tmp_path / "mise", "#!/bin/sh\nprintf '%s\\n' '[]'\n"),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        (tmp_path / "mise").chmod(0o755)
        monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
        record_lock(checkout)
        source.unlink()
        monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), "sync", "return"])

        assert main() == 1
        assert "shared/file.md" in capsys.readouterr().err
        assert not source.exists()
        assert installed.read_bytes() == b"Shared"


def _discover_checkout(project_root: Path) -> Checkout:
    return Checkout(harness_root=project_root / "vendor", project_root=project_root)


class TestReportLock:
    """Verify the status and diagnostics at the lock CLI boundary."""

    def test_matching_lock(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Report the number of sources and return success."""
        comparison = LockComparison(source_count=3, added=(), removed=(), changed=())

        assert _report_lock(comparison) == 0
        captured = capsys.readouterr()
        assert captured.out == ".harness/version.lock matches 3 harness sources.\n"
        assert not captured.err

    def test_stale_lock(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Report each change category on stderr and return failure."""
        comparison = LockComparison(
            source_count=2,
            added=(ProjectPath("new"),),
            removed=(ProjectPath("old"),),
            changed=(ProjectPath("edited"),),
        )

        assert _report_lock(comparison) == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "Added: new\n" in captured.err
        assert "Removed: old\n" in captured.err
        assert "Changed: edited\n" in captured.err
