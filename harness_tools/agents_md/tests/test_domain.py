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
from harness_tools.agents_md.domain import _template_and_fragments, _validate_fragments
from harness_tools.catalog import MissingInstalledFileError
from harness_tools.domain import ProjectPath
from harness_tools.mise import MiseTask
from harness_tools.project import AgentsMdConfig, Checkout, HarnessConfig, SpecificationsConfig

_PROJECT_CONFIG = ".harness/config.toml"
_FRAGMENT = ".harness/agents.md.d/behavior/notes.md"


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path) -> Checkout:
    project = tmp_path / "project"
    config = project / _PROJECT_CONFIG
    config.parent.mkdir(parents=True)
    config.write_text(
        "[agents_md]\nfragments = []\n"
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
        skill = checkout.harness_root / "catalog/skills/session"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_bytes(b"Skill")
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
            '[agents_md]\nfragments = []\n[specifications]\nroot = "docs"\nshared = ["shared.md"]\n',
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

    def test_rejects_omitted_fragment_before_rendering(self, checkout: Checkout) -> None:
        """A new Markdown file in a nested directory needs an explicit rendering position."""
        project = checkout.project_root
        fragment = project / _FRAGMENT
        fragment.parent.mkdir(parents=True)
        fragment.write_text("A project fragment\n", encoding="utf-8")

        with pytest.raises(ValueError, match="Missing entries in agents_md.fragments") as error:
            generate(checkout)

        assert _FRAGMENT in str(error.value)
        assert not (project / "AGENTS.md").exists()


class TestValidateFragments:
    """Verify exact coverage of the Markdown files under the configured root."""

    def test_checks_only_markdown_in_the_configured_root(self, checkout: Checkout) -> None:
        """Ignore non-Markdown siblings and files under other fragment roots."""
        for name in ("custom/notes.md", "custom/data.txt", _FRAGMENT, "agents.md.d/legacy.md"):
            path = checkout.project_root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"Local")

        _validate_fragments(checkout, AgentsMdConfig(root=Path("custom"), fragments=(Path("custom/notes.md"),)))

    def test_rejects_duplicate_paths(self, checkout: Checkout) -> None:
        """Equivalent spellings of a listed file still count as two entries."""
        fragment = checkout.project_root / _FRAGMENT
        fragment.parent.mkdir(parents=True)
        fragment.write_bytes(b"Notes")
        selection = AgentsMdConfig(fragments=(Path(_FRAGMENT), Path(f"./{_FRAGMENT}")))

        with pytest.raises(ValueError, match="Duplicate entries in agents_md.fragments") as error:
            _validate_fragments(checkout, selection)

        assert _FRAGMENT in str(error.value)

    @pytest.mark.parametrize(
        "name",
        ["agents.md.d/legacy.md", "vendor/catalog/agents.md.d/intro.md", ".harness/agents.md.d/data.txt"],
    )
    def test_rejects_paths_outside_the_markdown_set(self, checkout: Checkout, name: str) -> None:
        """A path must identify a local Markdown file even with no shared selections."""
        path = checkout.project_root / name
        path.parent.mkdir(parents=True)
        path.write_bytes(b"Other")

        with pytest.raises(ValueError, match="not accessible Markdown fragments") as error:
            _validate_fragments(checkout, AgentsMdConfig(fragments=(Path(name),)))

        assert name in str(error.value)

    @pytest.mark.parametrize(
        ("root", "fragment"),
        [
            ("vendor/catalog/agents.md.d", "vendor/catalog/agents.md.d/notes.md"),
            ("alias", "alias/notes.md"),
            ("vendor", "vendor/catalog/agents.md.d/notes.md"),
        ],
    )
    def test_rejects_catalog_files_inside_a_custom_root(self, checkout: Checkout, root: str, fragment: str) -> None:
        """A custom root cannot make a catalog file a local rendering input."""
        catalog = checkout.harness_root / "catalog/agents.md.d"
        catalog.mkdir(parents=True)
        (catalog / "notes.md").write_bytes(b"Catalog")
        (checkout.project_root / "alias").symlink_to(catalog, target_is_directory=True)
        selection = AgentsMdConfig(root=Path(root), fragments=(Path(fragment),))

        with pytest.raises(ValueError, match="not accessible Markdown fragments") as error:
            _validate_fragments(checkout, selection)

        assert fragment in str(error.value)

    def test_rejects_catalog_fragments_in_embedded_specs(self, checkout: Checkout) -> None:
        """Embedding a specification cannot bypass the local fragment requirement."""
        fragment = Path("vendor/catalog/agents.md.d/notes.md")
        spec = Path("specs/intro.md")
        for path in (fragment, spec):
            source = checkout.project_root / path
            source.parent.mkdir(parents=True)
            source.write_bytes(b"Notes")
        selection = AgentsMdConfig(fragments=(), embedded_specs=(spec, fragment))

        with pytest.raises(ValueError, match="Catalog fragments in agents_md.embedded_specs") as error:
            _validate_fragments(checkout, selection)

        assert str(fragment) in str(error.value)
        assert str(spec) not in str(error.value)

    def test_rejects_a_link_outside_the_root(self, checkout: Checkout) -> None:
        """A link in the local tree cannot point back to a catalog file."""
        source = checkout.harness_root / "catalog/agents.md.d/notes.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Catalog")
        link = checkout.project_root / _FRAGMENT
        link.parent.mkdir(parents=True)
        link.symlink_to(source)

        with pytest.raises(ValueError, match="not accessible Markdown fragments") as error:
            _validate_fragments(checkout, AgentsMdConfig(fragments=(Path(_FRAGMENT),)))

        assert _FRAGMENT in str(error.value)


class TestTemplateAndFragments:
    """Verify the project inputs used by the renderer and lock."""

    def test_custom_root_preserves_fragment_order(self, checkout: Checkout) -> None:
        """Resolve the template under the configured root and fragments from the project root."""
        project = checkout.project_root
        selection = AgentsMdConfig(
            root=Path("instructions"),
            fragments=(Path("instructions/intro.md"), Path("instructions/details.md")),
        )

        assert _template_and_fragments(project, selection) == (
            project / "instructions/AGENTS.md.tera",
            project / "instructions/intro.md",
            project / "instructions/details.md",
        )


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
                fragments=(Path(_FRAGMENT), Path(".harness/agents.md.d/behavior/intro.md")),
                embedded_specs=(Path("embedded.md"),),
            ),
            specifications=SpecificationsConfig(root=Path("other-specs")),
        )

        assert input_paths(checkout, config) == (
            project / ".harness/agents.md.d/AGENTS.md.tera",
            project / _FRAGMENT,
            project / ".harness/agents.md.d/behavior/intro.md",
            project / "embedded.md",
            indexed,
        )

    def test_project_owned_template_under_custom_root(self, checkout: Checkout) -> None:
        """Collect the local template even when nothing is shared or embedded."""
        config = HarnessConfig(agents_md=AgentsMdConfig(root=Path("instructions"), fragments=()))

        assert input_paths(checkout, config) == (checkout.project_root / "instructions/AGENTS.md.tera",)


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
        (checkout.project_root / "donna.toml").write_text("version = 2\n", encoding="utf-8")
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
