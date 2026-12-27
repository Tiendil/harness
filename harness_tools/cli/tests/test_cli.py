"""Tests for harness operations and diagnostics at the CLI boundary."""

import os
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from harness_tools.catalog import file_pairs
from harness_tools.cli.cli import _report_lock, main
from harness_tools.core import HarnessError, read_toml
from harness_tools.domain import ProjectPath
from harness_tools.lock import LOCK_PATH, LockComparison, check_lock, record_lock
from harness_tools.project import Checkout, read_config

_CATALOG_CONFIG = """
[specifications]
root = "installed/specs"
shared = ["guide.md"]
[workflows]
root = "installed/workflows"
shared = ["check.md"]
[skills]
root = "installed/skills"
shared = ["session"]
[agents_md]
root = "installed/agents.md.d"
shared = ["AGENTS.md.tera", "intro.md"]
fragments = ["installed/agents.md.d/intro.md", "installed/agents.md.d/project.md"]
[workers]
root = "installed/workers"
shared = ["presets/main.toml", "descriptions/main.md", "roles/main.md", "behaviors/common.md"]
[[workers.role]]
import = "installed/workers/presets/main.toml"
"""


def _shared_inputs(role: str) -> dict[str, str]:
    return {
        "specs/guide.md": f"## Goal of the document\nDescribe the {role}.\n",
        "workflows/check.md": f"Check the {role}.",
        "skills/session/SKILL.md": f"Prepare the {role} session.",
        "agents.md.d/AGENTS.md.tera": f"# The {role}\n",
        "agents.md.d/intro.md": f"Use the {role}.\n",
        "workers/presets/main.toml": (
            f'name = "{role}"\n'
            'description = { file = "../descriptions/main.md" }\n'
            'fragments = ["../roles/main.md", "../behaviors/common.md"]\n'
        ),
        "workers/descriptions/main.md": f"The {role}",
        "workers/roles/main.md": f"Act as {role}.",
        "workers/behaviors/common.md": f"Follow the {role} rules.",
    }


def _write_inputs(root: Path, inputs: dict[str, str]) -> None:
    for name, text in inputs.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def _files(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.fixture(name="catalog_checkout")
def _catalog_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, harness_directory: str) -> Checkout:
    def discover(project_root: Path) -> Checkout:
        return Checkout(harness_root=project_root / harness_directory, project_root=project_root)

    project = tmp_path / "project"
    checkout = discover(project)
    _write_inputs(
        project,
        {
            ".harness/config.toml": _CATALOG_CONFIG,
            "installed/agents.md.d/project.md": "Project instructions\n",
            "installed/skills/private/SKILL.md": "Private skill",
        },
    )
    _write_inputs(
        checkout.harness_root / "catalog",
        {
            "codex/config.toml": "project_doc_max_bytes = 42\n",
            "agents.md.d/project.md": "Unselected",
            **_shared_inputs("editor"),
        },
    )

    # Stand in for task discovery, template rendering and Cog expansion.
    for name, command in (
        (
            "mise",
            'if [ "$1" = tasks ]; then echo "[]"; exit; fi\n'
            'cd installed/agents.md.d && cat AGENTS.md.tera *.md > "$4"',
        ),
        ("cog", 'cat "$4"'),
    ):
        tool = tmp_path / name
        tool.write_text(f"#!/bin/sh\n{command}\n", encoding="utf-8")
        tool.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", discover)
    return checkout


@pytest.fixture(name="recorded_checkout")
def _recorded_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Checkout:
    project = tmp_path / "project"
    checkout = _discover_checkout(project)
    harness = checkout.harness_root
    config = '[agents_md]\nfragments = []\n[specifications]\nshared = ["shared/file.md"]\n'
    for path, content in (
        (project / ".harness/config.toml", config),
        (project / ".harness/agents.md.d/AGENTS.md.tera", "Template"),
        (harness / "catalog/codex/config.toml", ""),
        (harness / "catalog/specs/shared/file.md", "Shared"),
        (project / "specs/shared/file.md", "Shared"),
        (tmp_path / "mise", "#!/bin/sh\nprintf '%s\\n' '[]'\n"),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (tmp_path / "mise").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
    record_lock(checkout)
    return checkout


@pytest.fixture(name="worker_checkout")
def _worker_checkout(recorded_checkout: Checkout) -> Checkout:
    project = recorded_checkout.project_root
    catalog = recorded_checkout.harness_root / "catalog/workers"
    (project / ".harness/config.toml").write_text(
        '[agents_md]\nfragments = []\n[workers]\nroot = "team"\n'
        'shared = ["roles/editor.md", "behaviors/common.md"]\n'
        '[[workers.role]]\nimport = "vendor/catalog/workers/presets/editor.toml"\n'
        '[[workers.role]]\nimport = "vendor/catalog/workers/presets/editor.toml"\nname = "reviewer"\n'
        'fragments = ["team/behaviors/common.md", "team/roles/local.md"]\n',
        encoding="utf-8",
    )
    preset = 'name = "editor"\ndescription = "Editor"\nfragments = ["../roles/editor.md", "../behaviors/common.md"]\n'
    for path, content in (
        (catalog / "presets/editor.toml", preset),
        (catalog / "roles/editor.md", "Edit"),
        (catalog / "behaviors/common.md", "Original"),
        (project / "team/roles/local.md", "Review"),
    ):
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
    return recorded_checkout


class TestMain:
    """Verify harness commands, their effects and their diagnostics."""

    def test_return_help_explains_skill_directory_scope(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Explain which files a skill return includes before the user runs it."""
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", ".", "sync", "return", "--help"])

        with pytest.raises(SystemExit) as exit_info:
            main()

        assert exit_info.value.code == 0
        help_text = " ".join(capsys.readouterr().out.lower().split())
        assert "skill" in help_text
        assert "all local files" in help_text

    @pytest.mark.parametrize("harness_directory", ["vendor", "."], ids=["vendored", "self"])
    def test_catalog_round_trip(
        self, catalog_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Regenerate from local edits and return only the selected inputs in one operation."""
        project = catalog_checkout.project_root
        catalog = catalog_checkout.harness_root / "catalog"
        installed = project / "installed"

        def run(*args: str) -> int:
            monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), *args])
            return main()

        original = _files(catalog)
        local = _files(installed)
        assert run("sync", "install") == 0
        assert _files(installed) == local | _shared_inputs("editor")
        assert run("lock", "record") == 0
        assert run("lock", "check") == 0
        baseline = (project / LOCK_PATH).read_bytes()

        edits = _shared_inputs("writer")
        _write_inputs(installed, edits)
        for _ in range(2):
            assert run("generate", "agents-md") == 0
            assert run("generate", "codex-config") == 0
            assert run("generate", "codex-roles") == 0
            assert (project / "AGENTS.md").read_bytes() == b"# The writer\nUse the writer.\nProject instructions\n"
            assert read_toml(project / ".codex/config.toml")["project_doc_max_bytes"] == 42
            assert read_toml(project / ".codex/agents/writer.toml") == {
                "name": "writer",
                "description": "The writer",
                "developer_instructions": "Act as writer.\n\nFollow the writer rules.",
            }
            assert _files(installed) == local | edits
            assert _files(catalog) == original

        assert run("lock", "check") == 1
        diagnostic = capsys.readouterr().err
        assert all(
            f"installed/{name} differs from {catalog.relative_to(project)}/{name}" in diagnostic for name in edits
        )
        assert run("sync", "return") == 0
        assert _files(catalog) == original | edits
        assert _files(installed) == local | edits
        assert (project / LOCK_PATH).read_bytes() == baseline

        assert run("lock", "record") == 0
        synchronized = _files(project)
        assert run("sync", "install") == 0
        assert run("sync", "return") == 0
        assert run("lock", "check") == 0
        assert _files(project) == synchronized

    def test_missing_shared_template_reports_install_command(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Report a missing template even when the project has no Markdown fragments."""
        _write_inputs(
            tmp_path,
            {
                ".harness/config.toml": (
                    '[agents_md]\nroot = "instructions"\nshared = ["AGENTS.md.tera"]\nfragments = []\n'
                ),
                "vendor/catalog/agents.md.d/AGENTS.md.tera": "Template",
            },
        )
        monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(tmp_path), "generate", "agents-md"])

        assert main() == 1
        diagnostic = capsys.readouterr().err
        assert str(tmp_path / "instructions/AGENTS.md.tera") in diagnostic
        assert "mise run harness:install -- agents.md.d/AGENTS.md.tera" in diagnostic
        assert not (tmp_path / "AGENTS.md").exists()

    def test_worker_behavior_edit_reaches_both_roles_and_returns_once(
        self, worker_checkout: Checkout, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Use the installed behavior in each role's order and keep the overridden role local."""
        project = worker_checkout.project_root
        catalog = worker_checkout.harness_root / "catalog/workers"
        args = ["harness_tools", "--project-root", str(project)]
        monkeypatch.setattr(sys, "argv", [*args, "sync", "install", "workers"])
        assert main() == 0
        record_lock(worker_checkout)
        (project / "team/behaviors/common.md").write_bytes(b"Edited")

        monkeypatch.setattr(sys, "argv", [*args, "generate", "codex-roles"])
        assert main() == 0
        roles = project / ".codex/agents"
        assert read_toml(roles / "editor.toml")["developer_instructions"] == "Edit\n\nEdited"
        assert read_toml(roles / "reviewer.toml")["developer_instructions"] == "Edited\n\nReview"
        assert (catalog / "behaviors/common.md").read_bytes() == b"Original"

        pairs = file_pairs(worker_checkout, read_config(worker_checkout))
        assert [pair.source for pair in pairs] == [catalog / "roles/editor.md", catalog / "behaviors/common.md"]
        monkeypatch.setattr(sys, "argv", [*args, "sync", "return"])
        assert main() == 0
        assert (catalog / "behaviors/common.md").read_bytes() == b"Edited"
        assert not (catalog / "roles/local.md").exists()
        assert read_toml(catalog / "presets/editor.toml")["name"] == "editor"

    def test_catalog_preset_requires_installed_role_fragment(
        self, worker_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Report a missing inherited copy even while its catalog source is available."""
        project = worker_checkout.project_root
        args = ["harness_tools", "--project-root", str(project)]
        monkeypatch.setattr(sys, "argv", [*args, "sync", "install", "workers/behaviors"])
        assert main() == 0
        monkeypatch.setattr(sys, "argv", [*args, "generate", "codex-roles"])

        assert main() == 1
        diagnostic = capsys.readouterr().err
        assert str(project / "team/roles/editor.md") in diagnostic
        assert "mise run harness:install -- workers/roles/editor.md" in diagnostic
        assert not (project / ".codex/agents/editor.toml").exists()

    def test_returns_only_selected_worker_presets_and_descriptions(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Render installed edits and keep the imported local preset and its override project-owned."""
        project = recorded_checkout.project_root
        catalog = recorded_checkout.harness_root / "catalog/workers"
        target = project / "team"
        (project / ".harness/config.toml").write_text(
            '[agents_md]\nfragments = []\n[workers]\nroot = "team"\n'
            'shared = ["presets/editor.toml", "descriptions/editor.md", "roles/editor.md"]\n'
            '[[workers.role]]\nimport = "team/presets/editor.toml"\n'
            '[[workers.role]]\nimport = "team/presets/local.toml"\n'
            'description = { file = "team/descriptions/local.md" }\n',
            encoding="utf-8",
        )
        fields = 'description = { file = "../descriptions/editor.md" }\nfragments = ["../roles/editor.md"]\n'
        for path, content in (
            (catalog / "presets/editor.toml", 'name = "editor"\n' + fields),
            (catalog / "descriptions/editor.md", "Original"),
            (catalog / "roles/editor.md", "Edit"),
            (target / "presets/local.toml", 'name = "local"\n' + fields),
            (target / "descriptions/local.md", "Project override"),
        ):
            path.parent.mkdir(parents=True)
            path.write_text(content, encoding="utf-8")
        args = ["harness_tools", "--project-root", str(project)]
        monkeypatch.setattr(sys, "argv", [*args, "sync", "install", "workers"])
        assert main() == 0
        record_lock(recorded_checkout)
        edited = 'name = "writer"\n' + fields
        (target / "presets/editor.toml").write_text(edited, encoding="utf-8")
        (target / "descriptions/editor.md").write_bytes(b"Updated")

        monkeypatch.setattr(sys, "argv", [*args, "generate", "codex-roles"])
        assert main() == 0
        roles = project / ".codex/agents"
        assert read_toml(roles / "writer.toml") == {
            "name": "writer",
            "description": "Updated",
            "developer_instructions": "Edit",
        }
        assert read_toml(roles / "local.toml")["description"] == "Project override"
        assert read_toml(catalog / "presets/editor.toml")["name"] == "editor"
        assert (catalog / "descriptions/editor.md").read_bytes() == b"Original"

        monkeypatch.setattr(sys, "argv", [*args, "sync", "return"])
        assert main() == 0
        assert (catalog / "presets/editor.toml").read_text(encoding="utf-8") == edited
        assert (catalog / "descriptions/editor.md").read_bytes() == b"Updated"
        assert not (catalog / "presets/local.toml").exists()
        assert not (catalog / "descriptions/local.md").exists()

    @pytest.mark.parametrize(
        "command",
        [
            (
                "agents-md",
                "agents.md.d",
                '[agents_md]\nroot = "custom/agents.md.d"\nshared = ["input file.md"]\n'
                'fragments = ["custom/agents.md.d/input file.md"]\n',
            ),
            (
                "agents-md",
                "specs",
                '[agents_md]\nfragments = []\n[specifications]\nroot = "custom/specs"\nshared = ["input file.md"]\n',
            ),
            (
                "codex-roles",
                "workers",
                '[agents_md]\nfragments = []\n[workers]\nroot = "custom/workers"\nshared = ["input file.md"]\n'
                '[[workers.role]]\nname = "editor"\ndescription = "Editor"\n'
                'fragments = ["custom/workers/input file.md"]\n',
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
        """Point to the required copy and quote its catalog path for installation."""
        target, collection, settings = command
        filename = "input file.md"
        config = tmp_path / ".harness/config.toml"
        config.parent.mkdir()
        config.write_text(settings, encoding="utf-8")
        source = tmp_path / "vendor/catalog" / collection / filename
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Available in catalog")
        installed = tmp_path / "custom" / collection / filename
        monkeypatch.setattr("harness_tools.cli.cli.discover_checkout", _discover_checkout)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(tmp_path), "generate", target])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert str(installed) in captured.err
        assert f"mise run harness:install -- '{collection}/{filename}'\n" in captured.err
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
        assert "harness:install" not in captured.err

    def test_generation_reports_retired_selection_in_an_unrelated_section(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Report how to migrate the configuration before generating Codex settings."""
        project = recorded_checkout.project_root
        (project / ".harness/config.toml").write_text(
            '[agents_md]\nfragments = []\n[workflows]\nfragments = ["polish"]\n', encoding="utf-8"
        )
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), "generate", "codex-config"])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "workflows.fragments" in captured.err
        assert "workflows.shared" in captured.err
        assert not (project / ".codex/config.toml").exists()

    @pytest.mark.parametrize("command", [("generate", "agents-md"), ("lock", "check")])
    def test_reports_invalid_configuration_without_writing(
        self,
        recorded_checkout: Checkout,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        command: tuple[str, str],
    ) -> None:
        """Attribute a malformed workflow selection to the configuration file."""
        project = recorded_checkout.project_root
        config = project / ".harness/config.toml"
        config.write_text(config.read_text(encoding="utf-8") + '[workflows]\nshared = "check.md"\n', encoding="utf-8")
        before = _files(project)
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), *command])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "Invalid .harness/config.toml" in captured.err
        assert "workflows.shared" in captured.err
        assert "AGENTS.md fragment validation failed" not in captured.err
        assert _files(project) == before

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
            '[agents_md]\nfragments = []\n[specifications]\nshared = ["shared.md"]\n'
            '[workflows]\nroot = "specs"\nshared = ["shared.md"]\n',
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

    @pytest.mark.parametrize("action", ["check", "record"])
    def test_lock_reports_pair_drift_without_advancing_the_baseline(
        self,
        recorded_checkout: Checkout,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        action: str,
    ) -> None:
        """Report both sides of the pair and separate inventory changes on check."""
        project = recorded_checkout.project_root
        lock_path = project / LOCK_PATH
        previous = lock_path.read_bytes()
        (project / "specs/shared/file.md").write_bytes(b"Local edit")
        (project / "specs/new.md").write_bytes(b"Added")
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), "lock", action])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "specs/shared/file.md differs from vendor/catalog/specs/shared/file.md" in captured.err
        assert "harness:initialize" not in captured.err
        if action == "check":
            assert "Changed: specs/shared/file.md" in captured.err
            assert "Added: specs/new.md" in captured.err
        assert lock_path.read_bytes() == previous

    @pytest.mark.parametrize("action", ["check", "record"])
    def test_lock_reports_pair_drift_and_missing_local_fragment(
        self,
        recorded_checkout: Checkout,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        action: str,
    ) -> None:
        """Preserve both diagnostics when a missing project input prevents hashing."""
        project = recorded_checkout.project_root
        fragment = project / ".harness/agents.md.d/project.md"
        fragment.write_bytes(b"Project instructions")
        (project / ".harness/config.toml").write_text(
            '[agents_md]\nfragments = [".harness/agents.md.d/project.md"]\n'
            '[specifications]\nshared = ["shared/file.md"]\n',
            encoding="utf-8",
        )
        record_lock(recorded_checkout)
        previous = (project / LOCK_PATH).read_bytes()
        fragment.unlink()
        (project / "specs/shared/file.md").write_bytes(b"Local edit")
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), "lock", action])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "specs/shared/file.md differs from vendor/catalog/specs/shared/file.md" in captured.err
        assert "No such file or directory" in captured.err
        assert str(fragment) in captured.err
        assert (project / LOCK_PATH).read_bytes() == previous

    def test_generation_leaves_the_recorded_lock_untouched(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Allow generation after a local edit without accepting it as a new baseline."""
        project = recorded_checkout.project_root
        lock_path = project / LOCK_PATH
        previous = lock_path.read_bytes()
        (project / "specs/shared/file.md").write_bytes(b"Local edit")
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), "generate", "codex-config"])

        assert main() == 0
        assert (project / ".codex/config.toml").is_file()
        assert lock_path.read_bytes() == previous

    def test_return_recognizes_deleted_catalog_file(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Report a deletion instead of silently publishing the installed file again."""
        project = recorded_checkout.project_root
        source = recorded_checkout.harness_root / "catalog/specs/shared/file.md"
        installed = project / "specs/shared/file.md"
        source.unlink()
        monkeypatch.setattr(sys, "argv", ["harness_tools", "--project-root", str(project), "sync", "return"])

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert str(source) in captured.err
        assert str(installed) in captured.err
        assert "--restore-deleted" in captured.err
        assert not source.exists()
        assert installed.read_bytes() == b"Shared"

    @pytest.mark.parametrize("direction", ["install", "return"])
    @pytest.mark.parametrize("artifacts", [(), ("skills/guide/SKILL.md", "skills/nested")])
    def test_sync_all_or_requested_artifacts(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, direction: str, artifacts: tuple[str, ...]
    ) -> None:
        """Forward a union of requests and include all collections when no paths are supplied."""
        project = recorded_checkout.project_root
        config = project / ".harness/config.toml"
        skills = '[skills]\nshared = ["guide", "nested", "extra"]\n'
        config.write_text(config.read_text(encoding="utf-8") + skills, encoding="utf-8")
        catalog = recorded_checkout.harness_root / "catalog/skills"
        installed = project / ".agents/skills"
        source, destination = (catalog, installed) if direction == "install" else (installed, catalog)
        requested = {"guide/SKILL.md": "Guide", "nested/SKILL.md": "Nested", "nested/docs/other.md": "Other"}
        selected = requested | {"guide/notes.md": "Notes", "extra/SKILL.md": "Extra"}
        _write_inputs(source, selected)
        args = ["harness_tools", "--project-root", str(project), "sync", direction, *artifacts]
        monkeypatch.setattr(sys, "argv", args)

        assert main() == 0
        assert _files(destination) == (requested if artifacts else selected)

    @pytest.mark.parametrize(
        ("section", "collection"),
        [
            ("specifications", "specs"),
            ("workflows", "workflows"),
            ("agents_md", "agents.md.d"),
            ("workers", "workers"),
        ],
    )
    def test_directory_filter_installs_only_listed_files(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, section: str, collection: str
    ) -> None:
        """A new catalog neighbor stays outside the files selected for this directory."""
        project = recorded_checkout.project_root
        header = '[agents_md]\nfragments = ["custom/group/first.md", "custom/other.md"]\n'
        if section != "agents_md":
            header = f"[agents_md]\nfragments = []\n[{section}]\n"
        (project / ".harness/config.toml").write_text(
            header + 'root = "custom"\nshared = ["group/first.md", "other.md"]\n', encoding="utf-8"
        )
        catalog = recorded_checkout.harness_root / "catalog" / collection
        (catalog / "group").mkdir(parents=True)
        (catalog / "group/first.md").write_bytes(b"Selected")
        (catalog / "other.md").write_bytes(b"Outside the filter")
        args = ["harness_tools", "--project-root", str(project), "sync", "install", f"{collection}/group"]
        monkeypatch.setattr(sys, "argv", args)

        assert main() == 0
        (catalog / "group/new.md").write_bytes(b"New")
        assert main() == 0

        assert (project / "custom/group/first.md").read_bytes() == b"Selected"
        assert not (project / "custom/group/new.md").exists()
        assert not (project / "custom/other.md").exists()

    @pytest.mark.parametrize("direction", ["install", "return"])
    def test_directory_selection_blocks_all_requested_writes(
        self,
        recorded_checkout: Checkout,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        direction: str,
    ) -> None:
        """An invalid worker selection must fail before copying a valid specification."""
        project = recorded_checkout.project_root
        harness = recorded_checkout.harness_root
        config = project / ".harness/config.toml"
        config.write_text(config.read_text(encoding="utf-8") + '[workers]\nshared = ["roles"]\n', encoding="utf-8")
        catalog = harness / "catalog/specs/shared/file.md"
        installed = project / "specs/shared/file.md"
        if direction == "install":
            (harness / "catalog/workers/roles").mkdir(parents=True)
            catalog.write_bytes(b"Updated")
        else:
            (project / ".harness/workers/roles").mkdir(parents=True)
            installed.write_bytes(b"Updated")
        before = (catalog.read_bytes(), installed.read_bytes())
        args = ["harness_tools", "--project-root", str(project), "sync", direction, "specs", "workers"]
        monkeypatch.setattr(sys, "argv", args)

        assert main() == 1
        diagnostic = capsys.readouterr().err
        assert "workers.shared" in diagnostic
        assert "roles" in diagnostic
        assert (catalog.read_bytes(), installed.read_bytes()) == before

    def test_sync_reports_a_destination_edit(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Report a catalog edit when returning an older copy."""
        project = recorded_checkout.project_root
        source = recorded_checkout.harness_root / "catalog/specs/shared/file.md"
        installed = project / "specs/shared/file.md"
        source.write_bytes(b"Catalog edit")
        args = ["harness_tools", "--project-root", str(project), "sync", "return", "specs/shared"]
        monkeypatch.setattr(sys, "argv", args)

        assert main() == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert str(source) in captured.err
        assert str(installed) in captured.err
        assert "catalog file changed" in captured.err
        assert source.read_bytes() == b"Catalog edit"
        assert installed.read_bytes() == b"Shared"

    def test_restores_only_named_files(self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch) -> None:
        """Forward each named path to restoration while another deletion stays unresolved."""
        project = recorded_checkout.project_root
        catalog = recorded_checkout.harness_root / "catalog/specs/shared"
        (project / ".harness/config.toml").write_text(
            '[agents_md]\nfragments = []\n[specifications]\n'
            'shared = ["shared/file.md", "shared/first.md", "shared/second.md"]\n',
            encoding="utf-8",
        )
        for name in ("first.md", "second.md"):
            (catalog / name).write_bytes(name.encode())
            (project / "specs/shared" / name).write_bytes(name.encode())
        record_lock(recorded_checkout)
        for name in ("first.md", "second.md", "file.md"):
            (catalog / name).unlink()
        args = ["harness_tools", "--project-root", str(project), "sync", "return", "--restore-deleted"]
        monkeypatch.setattr(sys, "argv", [*args, "specs/shared/first.md", "specs/shared/second.md"])

        assert main() == 0
        assert (catalog / "first.md").read_bytes() == b"first.md"
        assert (catalog / "second.md").read_bytes() == b"second.md"
        assert not (catalog / "file.md").exists()

    def test_restore_requires_paths(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Treat a restoration with no explicit paths as a failed operation."""
        project = recorded_checkout.project_root
        source = recorded_checkout.harness_root / "catalog/specs/shared/file.md"
        source.unlink()
        args = ["harness_tools", "--project-root", str(project), "sync", "return", "--restore-deleted"]
        monkeypatch.setattr(sys, "argv", args)

        assert main() == 1
        assert "--restore-deleted" in capsys.readouterr().err
        assert not source.exists()

    def test_install_rejects_restore_option(
        self, recorded_checkout: Checkout, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Keep the restoration option exclusive to return."""
        project = recorded_checkout.project_root
        args = ["harness_tools", "--project-root", str(project), "sync", "install", "--restore-deleted"]
        monkeypatch.setattr(sys, "argv", args)

        with pytest.raises(SystemExit) as error:
            main()

        assert error.value.code == 2
        assert "--restore-deleted" in capsys.readouterr().err


def _discover_checkout(project_root: Path) -> Checkout:
    return Checkout(harness_root=project_root / "vendor", project_root=project_root)


class TestReportLock:
    """Verify the status and diagnostics at the lock CLI boundary."""

    def test_pair_drift_alone_fails(self, recorded_checkout: Checkout, capsys: pytest.CaptureFixture[str]) -> None:
        """A pair diagnostic alone prevents the matching-lock success message."""
        (recorded_checkout.project_root / "specs/shared/file.md").write_bytes(b"Edited")
        comparison = replace(check_lock(recorded_checkout), changed=())

        assert _report_lock(comparison) == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "shared/file.md" in captured.err
        assert "harness:initialize" not in captured.err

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
        assert "harness:initialize" not in captured.err
