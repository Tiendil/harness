"""Tests for reading the target checkout's harness configuration."""

from pathlib import Path

import pytest

from harness_tools.project import (
    AgentsMdConfig,
    CatalogPath,
    Checkout,
    CodexConfig,
    HarnessConfig,
    ImportedWorkerRoleConfig,
    InlineWorkerRoleConfig,
    RepositoryConfig,
    SpecificationsConfig,
    WorkerRoleName,
    WorkersConfig,
    WorkflowsConfig,
    discover_checkout,
    read_config,
    read_worker_preset,
)

_FULL_CONFIGURATION = """
skills = ["session", "research"]

[specifications]
root = "docs/specs"
specs = ["meta/format.md"]

[workflows]
root = ".harness/custom-workflows"
fragments = ["polish/part.md"]

[agents_md]
fragments = ["notes.md"]
skipped_fragments = ["ignored.md"]
embedded_specs = ["docs/specs/intro.md"]
index_goal_prefixes_to_remove = ["This document describes "]

[codex]
enabled_mcp_servers = ["browser"]

[[workers.role]]
name = "editor"
description = "An editor"
fragments = ["first.md", "second.md"]

[[workers.role]]
import = "presets/worker.toml"
name = "custom"
description = { file = "override.md" }
fragments = []

[repository]
url = "https://example.test/harness.git"
ref = "main"
"""


class TestDiscoverCheckout:
    """Verify the roots selected for the harness and the target."""

    def test_resolves_project_symlink(self, tmp_path: Path) -> None:
        """Resolve the target separately from the harness package location."""
        target = tmp_path / "target"
        target.mkdir()
        link = tmp_path / "project"
        link.symlink_to(target, target_is_directory=True)

        checkout = discover_checkout(link)

        assert checkout.project_root == target
        assert checkout.harness_root == Path(__file__).resolve().parents[3]

    def test_resolves_relative_project_root(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Resolve a relative argument from the caller's working directory."""
        project = tmp_path / "project"
        project.mkdir()
        monkeypatch.chdir(tmp_path)

        assert discover_checkout(Path("project")).project_root == project


class TestReadConfig:
    """Verify that the target configuration is loaded and validated."""

    def test_reads_target_configuration(self, tmp_path: Path) -> None:
        """Use the target's configuration when both checkouts have one."""
        harness = tmp_path / "harness"
        target = tmp_path / "project"
        for root, name in ((harness, "harness"), (target, "target")):
            config = root / ".harness/config.toml"
            config.parent.mkdir(parents=True)
            config.write_text(f'skills = ["{name}"]\n', encoding="utf-8")

        checkout = Checkout(harness_root=harness, project_root=target)

        assert read_config(checkout) == HarnessConfig(skills=(CatalogPath("target"),))

    def test_missing_target_configuration(self, tmp_path: Path) -> None:
        """Report when the selected checkout lacks a harness configuration."""
        checkout = Checkout(harness_root=tmp_path / "harness", project_root=tmp_path / "project")

        with pytest.raises(FileNotFoundError):
            read_config(checkout)

    def test_defaults_for_empty_configuration(self, tmp_path: Path) -> None:
        """Use defaults for every omitted optional section."""
        checkout = _checkout_with_config(tmp_path, "")

        assert read_config(checkout) == HarnessConfig()

    def test_loads_all_configured_sections(self, tmp_path: Path) -> None:
        """Parse the complete configuration into typed values."""
        checkout = _checkout_with_config(tmp_path, _FULL_CONFIGURATION)

        assert read_config(checkout) == HarnessConfig(
            skills=(CatalogPath("session"), CatalogPath("research")),
            specifications=SpecificationsConfig(root=Path("docs/specs"), specs=(CatalogPath("meta/format.md"),)),
            workflows=WorkflowsConfig(
                root=Path(".harness/custom-workflows"), fragments=(CatalogPath("polish/part.md"),)
            ),
            agents_md=AgentsMdConfig(
                fragments=(Path("notes.md"),),
                skipped_fragments=(Path("ignored.md"),),
                embedded_specs=(Path("docs/specs/intro.md"),),
                index_goal_prefixes_to_remove=("This document describes ",),
            ),
            codex=CodexConfig(enabled_mcp_servers=("browser",)),
            workers=WorkersConfig(
                roles=(
                    InlineWorkerRoleConfig(
                        name=WorkerRoleName("editor"),
                        description="An editor",
                        fragments=(Path("first.md"), Path("second.md")),
                    ),
                    ImportedWorkerRoleConfig(
                        preset=Path("presets/worker.toml"),
                        name=WorkerRoleName("custom"),
                        description=Path("override.md"),
                        fragments=(),
                    ),
                ),
            ),
            repository=RepositoryConfig(url="https://example.test/harness.git", ref="main"),
        )

    def test_legacy_specification_list(self, tmp_path: Path) -> None:
        """Parse the legacy top-level specification selection."""
        checkout = _checkout_with_config(tmp_path, 'specs = ["meta/format.md"]\n')

        assert read_config(checkout).specifications == SpecificationsConfig(specs=(CatalogPath("meta/format.md"),))

    def test_explicit_specifications_table_takes_precedence(self, tmp_path: Path) -> None:
        """Keep the modern specification selection when the legacy field is also present."""
        checkout = _checkout_with_config(tmp_path, 'specs = ["legacy.md"]\n[specifications]\nspecs = []\n')

        assert read_config(checkout).specifications == SpecificationsConfig()

    def test_imported_role_without_overrides(self, tmp_path: Path) -> None:
        """Leave omitted overrides unset so Codex can inherit the preset values."""
        checkout = _checkout_with_config(tmp_path, '[[workers.role]]\nimport = "worker.toml"\n')

        assert read_config(checkout).workers == WorkersConfig(
            roles=(ImportedWorkerRoleConfig(preset=Path("worker.toml")),),
        )

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ("skills = 1", "skills"),
            ('skills = [""]', "skills"),
            ('skills = ["/outside"]', "skills"),
            ('skills = ["."]', "skills"),
            ('skills = ["../outside"]', "skills"),
            ("specifications = []", "specifications"),
            ('specs = ["../outside.md"]', "specs"),
            ('[specifications]\nroot = "/outside"\nspecs = ["valid.md"]', "root"),
            ('[specifications]\nroot = "../outside"\nspecs = []', "root"),
            ("specs = [1]\n[specifications]\nspecs = []", "specs"),
            ("[specifications]\nspecs = [1]", "specs"),
            ("workflows = false", "workflows"),
            ('[workflows]\nroot = "/outside"\nfragments = []', "root"),
            ('[workflows]\nroot = "../outside"\nfragments = []', "root"),
            ('[workflows]\nfragments = ["../outside"]', "workflows"),
            ("[agents_md]\nfragments = []", "skipped_fragments"),
            ("[agents_md]\nskipped_fragments = []", "fragments"),
            ("[agents_md]\nfragments = [1]\nskipped_fragments = []", "fragments"),
            ("[agents_md]\nfragments = []\nskipped_fragments = []\nembedded_specs = 1", "embedded_specs"),
            (
                "[agents_md]\nfragments = []\nskipped_fragments = []\nindex_goal_prefixes_to_remove = [1]",
                "index_goal_prefixes_to_remove",
            ),
            ("codex = []", "codex"),
            ("[codex]\nenabled_mcp_servers = [1]", "enabled_mcp_servers"),
            ('[codex]\nenabled_mcp_servers = [""]', "enabled_mcp_servers"),
            ("repository = false", "repository"),
            ('[repository]\nurl = "example.test"', "ref"),
            ('[repository]\nurl = 1\nref = "main"', "url"),
            ("workers = false", "workers"),
            ("[workers]\nrole = 1", "role"),
            ("[workers]\nrole = [1]", "role"),
            ('[[workers.role]]\ndescription = "Editor"\nfragments = []', "name"),
            ('[[workers.role]]\nname = "../worker"\ndescription = "Editor"\nfragments = []', "name"),
            ('[[workers.role]]\nname = "editor"\nfragments = []', "description"),
            ('[[workers.role]]\nname = "editor"\ndescription = "Editor"', "fragments"),
            (
                '[[workers.role]]\nname = "editor"\ndescription = { file = "path", extra = "x" }\nfragments = []',
                "description",
            ),
            ('[[workers.role]]\nname = "editor"\ndescription = "Editor"\nfragments = [1]', "fragments"),
            ('[[workers.role]]\nimport = ""', "import"),
            ('[[workers.role]]\nimport = "preset.toml"\nname = 1', "name"),
            ('[[workers.role]]\nimport = "preset.toml"\ndescription = ""', "description"),
            ('[[workers.role]]\nimport = "preset.toml"\nfragments = 1', "fragments"),
        ],
    )
    def test_rejects_malformed_fields(self, tmp_path: Path, content: str, message: str) -> None:
        """Report an invalid field while reading the whole configuration."""
        checkout = _checkout_with_config(tmp_path, content)

        with pytest.raises(ValueError, match=message):
            read_config(checkout)

    @pytest.mark.parametrize("section", ["specifications", "workflows"])
    def test_eagerly_rejects_symlink_install_root(self, tmp_path: Path, section: str) -> None:
        """Validate destination containment even when no catalog assets are selected."""
        checkout = _checkout_with_config(tmp_path, f'[{section}]\nroot = "linked"\n')
        (checkout.project_root / "linked").symlink_to(tmp_path, target_is_directory=True)

        with pytest.raises(ValueError, match="root"):
            read_config(checkout)


class TestReadWorkerPreset:
    """Verify the standalone configuration for a worker preset."""

    def test_preserves_paths_relative_to_preset_file(self, tmp_path: Path) -> None:
        """Return validated paths without combining them with their origin."""
        preset = tmp_path / "editor.toml"
        preset.write_text(
            'name = "editor"\ndescription = { file = "description.md" }\nfragments = ["../shared.md"]\n',
            encoding="utf-8",
        )

        assert read_worker_preset(preset, "preset") == InlineWorkerRoleConfig(
            name=WorkerRoleName("editor"),
            description=Path("description.md"),
            fragments=(Path("../shared.md"),),
        )

    @pytest.mark.parametrize(
        ("definition", "message"),
        [
            ('name = "worker"\n', "preset.*description"),
            ('name = "worker"\ndescription = "Worker"\n', "preset.*fragments"),
            ('import = "other.toml"\n', "preset.*direct"),
            ("name = [\n", "preset"),
        ],
    )
    def test_rejects_invalid_preset(self, tmp_path: Path, definition: str, message: str) -> None:
        """Require a complete inline role in the imported file."""
        preset = tmp_path / "invalid.toml"
        preset.write_text(definition, encoding="utf-8")

        with pytest.raises(ValueError, match=message):
            read_worker_preset(preset, "preset")

    def test_missing_preset_reports_its_label(self, tmp_path: Path) -> None:
        """Keep the preset context when its file cannot be opened."""
        with pytest.raises(ValueError, match="missing preset"):
            read_worker_preset(tmp_path / "missing.toml", "missing preset")


def _checkout_with_config(tmp_path: Path, content: str) -> Checkout:
    project = tmp_path / "project"
    config = project / ".harness/config.toml"
    config.parent.mkdir(parents=True)
    config.write_text(content, encoding="utf-8")
    return Checkout(harness_root=tmp_path / "harness", project_root=project)
