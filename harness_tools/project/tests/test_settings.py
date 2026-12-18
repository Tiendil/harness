"""Tests for reading the target checkout's harness configuration."""

from pathlib import Path

import pytest

from harness_tools.core import HarnessError
from harness_tools.project import (
    AgentsMdConfig,
    CatalogPath,
    Checkout,
    CodexConfig,
    HarnessConfig,
    ImportedWorkerRoleConfig,
    InlineWorkerRoleConfig,
    RepositoryConfig,
    SkillsConfig,
    SpecificationsConfig,
    WorkerRoleName,
    WorkersConfig,
    WorkflowsConfig,
    discover_checkout,
    read_config,
    read_worker_preset,
)
from harness_tools.project.settings import (
    _agents_md,
    _skills,
    _specifications,
    _validate_shared_files,
    _validate_shared_skills,
    _workers,
    _workflows,
)

_AGENTS_CONFIG = "[agents_md]\nfragments = []\n"
_FULL_CONFIGURATION = """
[skills]
root = "tools/skills"
shared = ["session", "research"]

[specifications]
root = "docs/specs"
shared = ["meta/format.md"]

[workflows]
root = ".harness/custom-workflows"
shared = ["polish/part.md"]

[agents_md]
root = "instructions"
shared = ["common.md"]
fragments = ["instructions/notes.md", "instructions/common.md"]
embedded_specs = ["docs/specs/intro.md"]
index_goal_prefixes_to_remove = ["This document describes "]

[codex]
enabled_mcp_servers = ["browser"]

[workers]
root = "team"
shared = ["roles/editor.md", "presets/worker.toml"]

[[workers.role]]
name = "editor"
description = "An editor"
fragments = ["first.md", "second.md"]

[[workers.role]]
import = "team/presets/worker.toml"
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
            config.write_text(_AGENTS_CONFIG + f'[skills]\nshared = ["{name}"]\n', encoding="utf-8")
            skill = root / ".agents/skills" / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_bytes(b"Skill")

        checkout = Checkout(harness_root=harness, project_root=target)

        assert read_config(checkout).skills.shared == (CatalogPath("target"),)

    def test_missing_target_configuration(self, tmp_path: Path) -> None:
        """Report when the selected checkout lacks a harness configuration."""
        checkout = Checkout(harness_root=tmp_path / "harness", project_root=tmp_path / "project")

        with pytest.raises(FileNotFoundError):
            read_config(checkout)

    def test_identifies_invalid_toml(self, tmp_path: Path) -> None:
        """Identify the configuration file when parsing fails before field validation."""
        checkout = _checkout_with_config(tmp_path, "[agents_md]\nfragments = [")

        with pytest.raises(HarnessError, match=r"Invalid \.harness/config\.toml"):
            read_config(checkout)

    def test_requires_agents_md_table(self, tmp_path: Path) -> None:
        """Reject a missing mandatory table during loading."""
        checkout = _checkout_with_config(tmp_path, "[skills]\nshared = []\n")

        with pytest.raises(HarnessError, match="agents_md"):
            read_config(checkout)

    def test_defaults_for_minimal_configuration(self, tmp_path: Path) -> None:
        """Use defaults for every omitted optional section."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG)

        assert read_config(checkout) == HarnessConfig(agents_md=AgentsMdConfig(fragments=()))

    @pytest.mark.parametrize("section", ["specifications", "workflows", "agents_md", "workers"])
    @pytest.mark.parametrize("directory", ["nested/", "nested/."])
    def test_rejects_directory_syntax_before_the_directory_exists(
        self, tmp_path: Path, section: str, directory: str
    ) -> None:
        """A directory suffix cannot designate a new shared file."""
        header = _AGENTS_CONFIG if section == "agents_md" else _AGENTS_CONFIG + f"[{section}]\n"
        checkout = _checkout_with_config(tmp_path, header + f'shared = ["{directory}"]\n')

        with pytest.raises(HarnessError) as error:
            read_config(checkout)

        assert f"{section}.shared" in str(error.value)
        assert directory in str(error.value)

    def test_loads_all_configured_sections(self, tmp_path: Path) -> None:
        """Parse the complete configuration into typed values."""
        checkout = _checkout_with_config(tmp_path, _FULL_CONFIGURATION)
        for skill in (
            checkout.harness_root / "catalog/skills/session",
            checkout.project_root / "tools/skills/research",
        ):
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_bytes(b"Skill")

        assert read_config(checkout) == HarnessConfig(
            skills=SkillsConfig(root=Path("tools/skills"), shared=(CatalogPath("session"), CatalogPath("research"))),
            specifications=SpecificationsConfig(root=Path("docs/specs"), shared=(CatalogPath("meta/format.md"),)),
            workflows=WorkflowsConfig(root=Path(".harness/custom-workflows"), shared=(CatalogPath("polish/part.md"),)),
            agents_md=AgentsMdConfig(
                root=Path("instructions"),
                shared=(CatalogPath("common.md"),),
                fragments=(Path("instructions/notes.md"), Path("instructions/common.md")),
                embedded_specs=(Path("docs/specs/intro.md"),),
                index_goal_prefixes_to_remove=("This document describes ",),
            ),
            codex=CodexConfig(enabled_mcp_servers=("browser",)),
            workers=WorkersConfig(
                root=Path("team"),
                shared=(CatalogPath("roles/editor.md"), CatalogPath("presets/worker.toml")),
                roles=(
                    InlineWorkerRoleConfig(
                        name=WorkerRoleName("editor"),
                        description="An editor",
                        fragments=(Path("first.md"), Path("second.md")),
                    ),
                    ImportedWorkerRoleConfig(
                        preset=Path("team/presets/worker.toml"),
                        name=WorkerRoleName("custom"),
                        description=Path("override.md"),
                        fragments=(),
                    ),
                ),
            ),
            repository=RepositoryConfig(url="https://example.test/harness.git", ref="main"),
        )

    def test_rejects_an_individual_skill_file(self, tmp_path: Path) -> None:
        """Report a skill file selection before any operation uses the configuration."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG + '[skills]\nshared = ["session/SKILL.md"]\n')
        skill = checkout.harness_root / "catalog/skills/session"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_bytes(b"Skill")

        with pytest.raises(HarnessError) as error:
            read_config(checkout)

        assert "skills.shared" in str(error.value)
        assert "session/SKILL.md" in str(error.value)

    def test_imported_role_without_overrides(self, tmp_path: Path) -> None:
        """Leave omitted overrides unset so Codex can inherit the preset values."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG + '[[workers.role]]\nimport = "worker.toml"\n')

        assert read_config(checkout).workers == WorkersConfig(
            roles=(ImportedWorkerRoleConfig(preset=Path("worker.toml")),),
        )

    @pytest.mark.parametrize(
        ("content", "key"),
        [("unexpected = 1", "unexpected"), ("[unexpected]", "unexpected"), ('specs = ["old.md"]', "specs")],
    )
    def test_rejects_unknown_top_level_keys(self, tmp_path: Path, content: str, key: str) -> None:
        """Report an unrecognized setting or section even with a valid agents_md table."""
        checkout = _checkout_with_config(tmp_path, content + "\n" + _AGENTS_CONFIG)

        with pytest.raises(HarnessError, match=key) as error:
            read_config(checkout)

        assert ".harness/config.toml" in str(error.value)

    @pytest.mark.parametrize(("section", "old"), [("specifications", "specs"), ("workflows", "fragments")])
    def test_identifies_replacement_for_old_selection(self, tmp_path: Path, section: str, old: str) -> None:
        """Point to the replacement even when the new key is already present."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG + f'[{section}]\n{old} = ["old.md"]\nshared = []')

        with pytest.raises(HarnessError) as error:
            read_config(checkout)

        assert f"{section}.{old}" in str(error.value)
        assert f"{section}.shared" in str(error.value)

    @pytest.mark.parametrize(
        ("header", "context"),
        [
            ("[specifications]", "specifications"),
            ("[workflows]", "workflows"),
            ("[skills]", "skills"),
            ("", "agents_md"),
            ("[codex]", "codex"),
            ("[workers]", "workers"),
            ('[repository]\nurl = "example.test"\nref = "main"', "repository"),
            ('[[workers.role]]\nname = "editor"\ndescription = "Editor"\nfragments = []', "workers.role entry 1"),
            ('[[workers.role]]\nimport = "preset.toml"', "workers.role entry 1"),
        ],
    )
    def test_rejects_unknown_fields(self, tmp_path: Path, header: str, context: str) -> None:
        """Identify the invalid field and its containing table."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG + header + "\nunexpected = true")

        with pytest.raises(HarnessError, match="unexpected") as error:
            read_config(checkout)

        assert context in str(error.value)

    @pytest.mark.parametrize("role", ['name = "editor"\nfragments = []', 'import = "preset.toml"'])
    def test_rejects_unknown_description_fields(self, tmp_path: Path, role: str) -> None:
        """Check inline descriptions and preset overrides before resolving files."""
        content = f'[[workers.role]]\n{role}\ndescription = {{ file = "path", unexpected = "x" }}'
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG + content)

        with pytest.raises(HarnessError, match="unexpected") as error:
            read_config(checkout)

        assert "workers.role entry 1" in str(error.value)
        assert "description" in str(error.value)

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ("skills = 1", "skills"),
            ('[skills]\nshared = [""]', "skills"),
            ('[skills]\nshared = ["/outside"]', "skills"),
            ('[skills]\nshared = ["."]', "skills"),
            ('[skills]\nshared = ["../outside"]', "skills"),
            ('[skills]\nroot = "../outside"', "root"),
            ("specifications = []", "specifications"),
            ('[specifications]\nshared = ["../outside.md"]', r"specifications\.shared"),
            ('[specifications]\nroot = "/outside"\nshared = ["valid.md"]', "root"),
            ('[specifications]\nroot = "../outside"\nshared = []', "root"),
            ("[specifications]\nshared = [1]", r"specifications\.shared"),
            ('[specifications]\nshared = "file.md"', r"specifications\.shared"),
            ("workflows = false", "workflows"),
            ('[workflows]\nroot = "/outside"\nshared = []', "root"),
            ('[workflows]\nroot = "../outside"\nshared = []', "root"),
            ('[workflows]\nshared = ["../outside"]', r"workflows\.shared"),
            ("[workflows]\nshared = [false]", r"workflows\.shared"),
            ("[workflows]\nshared = {}", r"workflows\.shared"),
            ("[agents_md]", "fragments"),
            ("[agents_md]\nfragments = [1]", "fragments"),
            ('[agents_md]\nfragments = []\nshared = ["../outside"]', "agents_md"),
            ('[agents_md]\nfragments = []\nroot = ""', "root"),
            ("[agents_md]\nfragments = []\nembedded_specs = 1", "embedded_specs"),
            ("[agents_md]\nfragments = []\nindex_goal_prefixes_to_remove = [1]", "index_goal_prefixes_to_remove"),
            ("codex = []", "codex"),
            ("[codex]\nenabled_mcp_servers = [1]", "enabled_mcp_servers"),
            ('[codex]\nenabled_mcp_servers = [""]', "enabled_mcp_servers"),
            ("repository = false", "repository"),
            ('[repository]\nurl = "example.test"', "ref"),
            ('[repository]\nurl = 1\nref = "main"', "url"),
            ("workers = false", "workers"),
            ('[workers]\nshared = ["../outside"]', "workers"),
            ('[workers]\nroot = "/outside"', "root"),
            ("[workers]\nrole = 1", "role"),
            ("[workers]\nrole = [1]", "role"),
            ('[[workers.role]]\ndescription = "Editor"\nfragments = []', "name"),
            ('[[workers.role]]\nname = "../worker"\ndescription = "Editor"\nfragments = []', "name"),
            ('[[workers.role]]\nname = "editor"\nfragments = []', "description"),
            ('[[workers.role]]\nname = "editor"\ndescription = "Editor"', "fragments"),
            ('[[workers.role]]\nname = "editor"\ndescription = {}\nfragments = []', "description"),
            ('[[workers.role]]\nname = "editor"\ndescription = { file = [] }\nfragments = []', "description"),
            ('[[workers.role]]\nname = "editor"\ndescription = "Editor"\nfragments = [1]', "fragments"),
            ('[[workers.role]]\nimport = ""', "import"),
            ('[[workers.role]]\nimport = "preset.toml"\nname = 1', "name"),
            ('[[workers.role]]\nimport = "preset.toml"\ndescription = ""', "description"),
            ('[[workers.role]]\nimport = "preset.toml"\nfragments = 1', "fragments"),
        ],
    )
    def test_rejects_malformed_fields(self, tmp_path: Path, content: str, message: str) -> None:
        """Report an invalid field while reading the whole configuration."""
        if "[agents_md]" not in content:
            content += "\n" + _AGENTS_CONFIG
        checkout = _checkout_with_config(tmp_path, content)

        with pytest.raises(HarnessError, match=message) as error:
            read_config(checkout)

        assert ".harness/config.toml" in str(error.value)

    @pytest.mark.parametrize("section", ["specifications", "workflows", "skills", "agents_md", "workers"])
    def test_eagerly_rejects_symlink_install_root(self, tmp_path: Path, section: str) -> None:
        """Validate destination containment even when no catalog assets are selected."""
        settings = f'[{section}]\nroot = "linked"\n'
        settings += "fragments = []\n" if section == "agents_md" else _AGENTS_CONFIG
        checkout = _checkout_with_config(tmp_path, settings)
        (checkout.project_root / "linked").symlink_to(tmp_path, target_is_directory=True)

        with pytest.raises(HarnessError, match="root"):
            read_config(checkout)


class TestValidateSharedFiles:
    """Verify file selections at both ends of a mapping."""

    @pytest.mark.parametrize(
        ("section", "collection"),
        [
            ("specifications", "specs"),
            ("workflows", "workflows"),
            ("agents_md", "agents.md.d"),
            ("workers", "workers"),
        ],
    )
    @pytest.mark.parametrize("side", ["catalog", "installed", "custom"])
    def test_rejects_a_directory(self, tmp_path: Path, section: str, collection: str, side: str) -> None:
        """An existing directory cannot be selected as one shared file."""
        header = _AGENTS_CONFIG if section == "agents_md" else _AGENTS_CONFIG + f"[{section}]\n"
        root = Path("specs") if section == "specifications" else Path(".harness") / collection
        if side == "custom":
            root = Path("custom")
            header += 'root = "missing/../custom"\n'
        checkout = _checkout_with_config(tmp_path, header + 'shared = ["nested/group"]\n')
        config = read_config(checkout)
        base = checkout.harness_root / "catalog" / collection if side == "catalog" else checkout.project_root / root
        (base / "nested/group").mkdir(parents=True)

        with pytest.raises(HarnessError) as error:
            _validate_shared_files(checkout, config)

        assert f"{section}.shared" in str(error.value)
        assert "nested/group" in str(error.value)

    def test_accepts_new_extensionless_files(self, tmp_path: Path) -> None:
        """Leave filenames unrestricted for shared file selections."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG)
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=(), shared=(CatalogPath("notes"),)),
            specifications=SpecificationsConfig(shared=(CatalogPath("intro"),)),
            workflows=WorkflowsConfig(shared=(CatalogPath("polish/format"),)),
            workers=WorkersConfig(shared=(CatalogPath("roles/editor"),)),
        )

        _validate_shared_files(checkout, config)


class TestValidateSharedSkills:
    """Verify skill directories on either side of synchronization."""

    @pytest.mark.parametrize("side", ["catalog", "target"])
    def test_accepts_a_skill_on_one_side(self, tmp_path: Path, side: str) -> None:
        """A skill can be installed or returned before a second copy exists."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG)
        skills = SkillsConfig(root=Path("custom"), shared=(CatalogPath("session"),))
        root = checkout.harness_root / "catalog/skills" if side == "catalog" else checkout.project_root / skills.root
        (root / "session").mkdir(parents=True)
        (root / "session/SKILL.md").write_bytes(b"Skill")

        _validate_shared_skills(checkout, skills)

    @pytest.mark.parametrize("name", ["missing", "group", "empty"])
    def test_requires_a_direct_skill_file(self, tmp_path: Path, name: str) -> None:
        """A nested skill or a directory named SKILL.md does not identify a skill."""
        checkout = _checkout_with_config(tmp_path, _AGENTS_CONFIG)
        root = checkout.project_root / ".agents/skills"
        (root / "group/session").mkdir(parents=True)
        (root / "group/session/SKILL.md").write_bytes(b"Skill")
        (root / "empty/SKILL.md").mkdir(parents=True)

        with pytest.raises(HarnessError) as error:
            _validate_shared_skills(checkout, SkillsConfig(shared=(CatalogPath(name),)))

        assert "skills.shared" in str(error.value)
        assert "SKILL.md" in str(error.value)
        assert name in str(error.value)


class TestSpecifications:  # pylint: disable=too-few-public-methods
    """Verify which section selects specifications."""

    def test_preserves_selection_order(self, tmp_path: Path) -> None:
        """Retain the configured order under the default root."""
        assert _specifications({"specifications": {"shared": ["z.md", "a.md"]}}, tmp_path) == SpecificationsConfig(
            shared=(CatalogPath("z.md"), CatalogPath("a.md")),
        )


class TestWorkflows:  # pylint: disable=too-few-public-methods
    """Verify workflow selection defaults."""

    def test_preserves_selection_order(self, tmp_path: Path) -> None:
        """Retain the configured order under the default root."""
        assert _workflows({"workflows": {"shared": ["z.md", "a.md"]}}, tmp_path) == WorkflowsConfig(
            shared=(CatalogPath("z.md"), CatalogPath("a.md")),
        )


class TestSkills:
    """Verify the shared skill selection table."""

    def test_selects_shared_skill_under_default_root(self, tmp_path: Path) -> None:
        """Use the standard installation root when only shared skills are configured."""
        assert _skills({"skills": {"shared": ["session"]}}, tmp_path) == SkillsConfig(
            root=Path(".agents/skills"), shared=(CatalogPath("session"),)
        )

    def test_empty_table_selects_no_skills(self, tmp_path: Path) -> None:
        """Leave the shared selection empty when the field is omitted."""
        assert not _skills({"skills": {}}, tmp_path).shared

    def test_rejects_legacy_array(self, tmp_path: Path) -> None:
        """Require a table even when the previous array contains valid skill paths."""
        with pytest.raises(ValueError, match="skills.*table"):
            _skills({"skills": ["session"]}, tmp_path)


class TestAgentsMd:  # pylint: disable=too-few-public-methods
    """Verify that rendering inputs and shared selections are independent."""

    def test_rendered_fragments_can_all_be_local(self, tmp_path: Path) -> None:
        """Referencing a fragment does not select it for return."""
        fragment = ".harness/agents.md.d/project.md"
        assert _agents_md({"agents_md": {"fragments": [fragment]}}, tmp_path) == AgentsMdConfig(
            fragments=(Path(fragment),),
        )


class TestWorkers:  # pylint: disable=too-few-public-methods
    """Verify selection of shared worker files."""

    def test_shared_files_do_not_require_roles(self, tmp_path: Path) -> None:
        """Select worker resources independently of the active role definitions."""
        assert _workers({"workers": {"shared": ["descriptions/editor.md"]}}, tmp_path) == WorkersConfig(
            shared=(CatalogPath("descriptions/editor.md"),),
        )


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
            ('name = "worker"\ndescription = { file = 1 }\nfragments = []', "preset.*description"),
            ('name = "worker"\ndescription = "Worker"\nfragments = "file.md"', "preset.*fragments"),
            ('import = "other.toml"\n', "preset.*direct.*import"),
            ("name = [\n", "preset"),
        ],
    )
    def test_rejects_invalid_preset(self, tmp_path: Path, definition: str, message: str) -> None:
        """Require a complete inline role in the imported file."""
        preset = tmp_path / "invalid.toml"
        preset.write_text(definition, encoding="utf-8")

        with pytest.raises(ValueError, match=message):
            read_worker_preset(preset, "preset")

    @pytest.mark.parametrize("field", ["unexpected", "description.unexpected"])
    def test_rejects_unknown_fields(self, tmp_path: Path, field: str) -> None:
        """Report the invalid key with the preset label."""
        preset = tmp_path / "editor.toml"
        preset.write_text(
            f'name = "editor"\ndescription.file = "editor.md"\nfragments = []\n{field} = true\n',
            encoding="utf-8",
        )

        with pytest.raises(HarnessError, match="unexpected") as error:
            read_worker_preset(preset, "editor preset")

        assert "editor preset" in str(error.value)
        if field == "description.unexpected":
            assert "description" in str(error.value)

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
