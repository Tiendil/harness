"""Tests for AGENTS.md fragment validation and indexes."""

import json
import os
import shlex
from pathlib import Path

import pytest

from harness_tools.agents_md import (
    donna_index_lines,
    generate,
    input_paths,
    mise_index_lines,
    specification_index_lines,
)
from harness_tools.catalog import MissingInstalledFileError
from harness_tools.domain import ProjectPath
from harness_tools.mise import MiseTask
from harness_tools.project import AgentsMdConfig, Checkout, HarnessConfig, SpecificationsConfig

_PROJECT_CONFIG = ".harness/config.toml"
_FRAGMENT = "agents.md.d/notes.md"


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path) -> Checkout:
    project = tmp_path / "project"
    config = project / _PROJECT_CONFIG
    config.parent.mkdir(parents=True)
    config.write_text(
        "[agents_md]\nfragments = []\nskipped_fragments = []\n"
        'index_goal_prefixes_to_remove = ["This document ", "This document describes "]\n',
        encoding="utf-8",
    )
    return Checkout(harness_root=project / "vendor", project_root=project)


class TestGenerate:
    """Verify fragment validation before rendering."""

    def test_repeated_generation_preserves_installed_edits(
        self, checkout: Checkout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Render from a custom root without installing missing skills or importing other fragments."""
        project = checkout.project_root
        (project / _PROJECT_CONFIG).write_text(
            '[agents_md]\nroot = "instructions"\nshared = ["intro.md"]\nfragments = ["instructions/intro.md"]\n'
            '[skills]\nshared = ["session"]\n',
            encoding="utf-8",
        )
        catalog = checkout.harness_root / "catalog/agents.md.d"
        catalog.mkdir(parents=True)
        (catalog / "intro.md").write_bytes(b"Catalog")
        (catalog / "other.md").write_bytes(b"Unselected")
        installed = project / "instructions/intro.md"
        installed.parent.mkdir()
        installed.write_bytes(b"Edited")
        _use_command(tmp_path, monkeypatch, "mise", 'cat instructions/intro.md > "$4"')
        _use_command(tmp_path, monkeypatch, "cog", 'cat "$4"')

        for _ in range(2):
            generate(checkout)
            assert (project / "AGENTS.md").read_bytes() == b"Edited\n"

        assert installed.read_bytes() == b"Edited"
        assert (catalog / "intro.md").read_bytes() == b"Catalog"
        assert not (project / "instructions/other.md").exists()
        assert not (project / ".agents/skills/session").exists()

    def test_requires_missing_indexed_specification(self, checkout: Checkout) -> None:
        """Report a selected specification missing from the index even when it is not embedded."""
        project = checkout.project_root
        (project / _PROJECT_CONFIG).write_text(
            '[agents_md]\nfragments = []\n[specifications]\nroot = "docs"\nspecs = ["shared.md"]\n',
            encoding="utf-8",
        )
        source = checkout.harness_root / "catalog/specs/shared.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Shared")

        with pytest.raises(MissingInstalledFileError) as error:
            generate(checkout)

        assert error.value.catalog_path == Path("specs/shared.md")
        assert str(project / "docs/shared.md") in str(error.value)
        assert not (project / "AGENTS.md").exists()

    def test_renders_valid_selection(
        self, checkout: Checkout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Render the target AGENTS.md with one final newline."""
        _use_command(tmp_path, monkeypatch, "mise", 'printf "%s\\n" Template > "$4"')
        _use_command(tmp_path, monkeypatch, "cog", 'printf "Rendered instructions\\n\\n"')

        generate(checkout)

        assert (checkout.project_root / "AGENTS.md").read_bytes() == b"Rendered instructions\n"

    @pytest.mark.parametrize(
        ("included", "skipped", "message"),
        [
            ([], [], "Unclassified fragments"),
            ([_FRAGMENT, f"./{_FRAGMENT}"], [], "Duplicate entries"),
            ([_FRAGMENT], [_FRAGMENT], "both included and skipped"),
            (["elsewhere.md"], [], "not accessible Markdown fragments"),
        ],
    )
    def test_rejects_invalid_fragment_selection(
        self, checkout: Checkout, included: list[str], skipped: list[str], message: str
    ) -> None:
        """Reject invalid classified paths before rendering anything."""
        project = checkout.project_root
        fragment = project / _FRAGMENT
        fragment.parent.mkdir()
        fragment.write_text("A project fragment\n", encoding="utf-8")
        (project / _PROJECT_CONFIG).write_text(
            f"[agents_md]\nfragments = {json.dumps(included)}\nskipped_fragments = {json.dumps(skipped)}\n",
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match=message):
            generate(checkout)

        assert not (project / "AGENTS.md").exists()


class TestInputPaths:
    """Verify the AGENTS.md sources included in a lock."""

    def test_includes_fragments_embedded_specs_and_index_files(self, checkout: Checkout) -> None:
        """Include configured files and the Markdown files used for the index."""
        project = checkout.project_root
        alternate_specs = project / "other-specs"
        alternate_specs.mkdir()
        indexed = alternate_specs / "indexed.md"
        indexed.write_text("Specification\n", encoding="utf-8")
        config = HarnessConfig(
            agents_md=AgentsMdConfig(
                fragments=(Path(_FRAGMENT),),
                skipped_fragments=(),
                embedded_specs=(Path("embedded.md"),),
            ),
            specifications=SpecificationsConfig(root=Path("other-specs")),
        )

        assert set(input_paths(checkout, config)) == {
            checkout.harness_root / ".harness/AGENTS.md.tera",
            project / _FRAGMENT,
            project / "embedded.md",
            indexed,
        }

    def test_can_omit_embedded_specs(self, checkout: Checkout) -> None:
        """Collect the template even when no specs or fragments are selected."""
        config = HarnessConfig(agents_md=AgentsMdConfig(fragments=(), skipped_fragments=()))

        assert input_paths(checkout, config) == (checkout.harness_root / ".harness/AGENTS.md.tera",)


class TestSpecificationIndexLines:
    """Verify how the specification index reads and renders goals."""

    def test_ignores_fenced_heading_and_removes_longest_prefix(self, checkout: Checkout) -> None:
        """Use the goal outside the fenced example."""
        specs = checkout.project_root / "specs"
        specs.mkdir()
        (specs / "example.md").write_text(
            "# Example\n\n```markdown\n## Goal of the document\nWrong goal\n```\n\n"
            "## Goal of the document\nThis document describes the right goal.\n\n## Scope\nOther content\n",
            encoding="utf-8",
        )

        assert specification_index_lines(checkout) == ("- `specs/example.md` — the right goal.",)

    def test_rejects_spec_without_a_goal(self, checkout: Checkout) -> None:
        """Identify the specification that has no goal section."""
        specs = checkout.project_root / "specs"
        specs.mkdir()
        (specs / "missing.md").write_text("# A specification\n", encoding="utf-8")

        with pytest.raises(ValueError, match=r"specs/missing\.md: missing or empty"):
            specification_index_lines(checkout)


class TestMiseIndexLines:
    """Verify a single list of tasks selected by the caller."""

    def test_sorts_matching_tasks_and_normalizes_descriptions(self) -> None:
        """Only include task lines for the requested tag."""
        source = ProjectPath("mise.toml")
        tasks = [
            MiseTask("return", "Return   specs", source, frozenset({"agent-ask"})),
            MiseTask("test", "Run   tests", source, frozenset({"agent", "ci"})),
            MiseTask("load", "Update harness", source, frozenset({"agent-ask"})),
            MiseTask("check", "Check\n lock", source, frozenset({"agent"})),
        ]

        assert mise_index_lines(iter(tasks), "agent") == (
            "- `mise run check` — Check lock",
            "- `mise run test` — Run tests",
        )
        assert mise_index_lines(tasks, "agent-ask") == (
            "- `mise run load` — Update harness",
            "- `mise run return` — Return specs",
        )
        assert mise_index_lines(tasks, "ci") == ("- `mise run test` — Run tests",)

    def test_no_matching_tasks(self) -> None:
        """Name the requested tag when no matching tasks exist."""
        task = MiseTask("load", "Update harness", ProjectPath("mise.toml"), frozenset({"agent-ask"}))

        assert mise_index_lines([task], "agent") == ("No mise tasks are tagged `agent` in this repository.",)
        assert mise_index_lines([], "agent-ask") == ("No mise tasks are tagged `agent-ask` in this repository.",)


class TestDonnaIndexLines:
    """Verify how discovered workflows are listed."""

    def test_missing_donna_configuration(self, checkout: Checkout) -> None:
        """Report when the checkout has no Donna configuration."""
        assert donna_index_lines(checkout) == ("No Donna workflows are configured for this repository.",)

    def test_renders_discovered_workflow(
        self, checkout: Checkout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Include the workflow's displayed title, command, and summary."""
        (checkout.project_root / "donna.toml").write_text("version = 1\n", encoding="utf-8")
        artifact = {
            "artifact_kind": "donna.lib.workflow",
            "artifact_id": "@/workflows/check.donna.md",
            "artifact_title": "Check the harness",
            "content": "Check the selected configuration.",
        }
        _use_command(tmp_path, monkeypatch, "donna", f"printf '%s\\n' {shlex.quote(json.dumps(artifact))}")

        assert donna_index_lines(checkout) == (
            "#### Check the harness",
            "",
            "Run `donna -p llm run @/workflows/check.donna.md` to execute the workflow.",
            "",
            "Check the selected configuration.",
            "",
        )


def _use_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, body: str) -> None:
    path = tmp_path / name
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
