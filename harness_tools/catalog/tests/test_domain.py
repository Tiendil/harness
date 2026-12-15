"""Tests for selecting and synchronizing catalog files."""

import hashlib
from pathlib import Path

import pytest

from harness_tools.catalog import (
    AssetKind,
    CatalogFileMapping,
    CopyDirection,
    file_pairs,
    sync_catalog,
    validate_installed_inputs,
)
from harness_tools.catalog.domain import (
    _configured_selection,
    _installed_directory,
    _validate_file,
    _validate_mappings,
    _validate_pair,
    _validate_presence,
    catalog_selections,
)
from harness_tools.catalog.entities import CatalogCollectionMapping
from harness_tools.catalog.errors import InvalidCatalogMappingError, MissingInstalledFileError
from harness_tools.domain import Sha256Digest
from harness_tools.project import (
    AgentsMdConfig,
    CatalogPath,
    Checkout,
    HarnessConfig,
    ImportedWorkerRoleConfig,
    SkillsConfig,
    SpecificationsConfig,
    WorkersConfig,
    WorkflowsConfig,
)

_AGENTS_CONFIG = "[agents_md]\nfragments = []\n"


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path) -> Checkout:
    project = tmp_path / "project"
    (project / ".harness").mkdir(parents=True)
    return Checkout(harness_root=project / "vendor", project_root=project)


class TestCatalogSelections:
    """Verify the roots and selections used by each collection."""

    def test_selects_each_collection_under_its_default_root(self, checkout: Checkout) -> None:
        """Map each selection under the default checkout root for its collection."""
        selected = (CatalogPath("file.md"),)
        config = HarnessConfig(
            specifications=SpecificationsConfig(specs=selected),
            workflows=WorkflowsConfig(fragments=selected),
            skills=SkillsConfig(shared=selected),
            agents_md=AgentsMdConfig(fragments=(), shared=selected),
            workers=WorkersConfig(shared=selected),
        )
        catalog = checkout.harness_root / "catalog"
        project = checkout.project_root

        assert set(catalog_selections(checkout, config)) == {
            CatalogCollectionMapping(catalog / "specs", project / "specs", selected),
            CatalogCollectionMapping(catalog / "workflows", project / ".harness/workflows", selected),
            CatalogCollectionMapping(catalog / "skills", project / ".agents/skills", selected),
            CatalogCollectionMapping(catalog / "agents.md.d", project / ".harness/agents.md.d", selected),
            CatalogCollectionMapping(catalog / "workers", project / ".harness/workers", selected),
        }

    def test_rejects_catalog_root_outside_harness(self, checkout: Checkout, tmp_path: Path) -> None:
        """Validate the collection root before enumerating its contents."""
        catalog = checkout.harness_root / "catalog"
        catalog.mkdir(parents=True)
        (catalog / "specs").symlink_to(tmp_path, target_is_directory=True)
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            specifications=SpecificationsConfig(specs=(CatalogPath("valid.md"),)),
        )

        with pytest.raises(InvalidCatalogMappingError):
            tuple(catalog_selections(checkout, config))


class TestValidateInstalledInputs:
    """Verify which shared copies a generator requires."""

    def test_requires_nested_files_for_the_whole_selection(self, checkout: Checkout) -> None:
        """Check each file below a selected specification directory for the index."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            specifications=SpecificationsConfig(specs=(CatalogPath("meta"),)),
        )
        source = checkout.harness_root / "catalog/specs/meta/format.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Catalog")
        installed = checkout.project_root / "specs/meta/format.md"

        with pytest.raises(MissingInstalledFileError) as error:
            validate_installed_inputs(checkout, config, AssetKind.SPECS)

        assert error.value.catalog_path == Path("specs/meta/format.md")
        assert str(installed) in str(error.value)
        assert not installed.exists()

    def test_filters_by_required_paths(self, checkout: Checkout) -> None:
        """Report only the requested missing file, resolving preset-relative references."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            workers=WorkersConfig(root=Path("team"), shared=(CatalogPath("unused.md"), CatalogPath("role.md"))),
        )
        required = checkout.project_root / "team/presets/../role.md"

        with pytest.raises(MissingInstalledFileError) as error:
            validate_installed_inputs(checkout, config, AssetKind.WORKERS, [required])

        assert error.value.catalog_path == Path("workers/role.md")

    def test_ignores_missing_project_owned_input(self, checkout: Checkout) -> None:
        """A missing local input does not require installation of an unused shared file."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=(), shared=(CatalogPath("unused.md"),)),
        )
        local = checkout.project_root / ".harness/agents.md.d/local.md"

        validate_installed_inputs(checkout, config, AssetKind.AGENTS_MD, [local])

    def test_empty_input_list_skips_missing_selections(self, checkout: Checkout) -> None:
        """An empty override can remove the generator's last shared input."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            workers=WorkersConfig(shared=(CatalogPath("unused.md"),)),
        )

        validate_installed_inputs(checkout, config, AssetKind.WORKERS, ())


class TestConfiguredSelection:
    """Verify which paths belong to shared synchronization."""

    def test_ignores_rendering_order(self) -> None:
        """Exclude unselected fragments."""
        config = HarnessConfig(agents_md=AgentsMdConfig(fragments=(Path(".harness/agents.md.d/local.md"),)))

        assert _configured_selection(config, AssetKind.AGENTS_MD) == ((), Path(".harness/agents.md.d"))

    def test_ignores_preset_imports(self) -> None:
        """Exclude imported presets unless selected for synchronization."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            workers=WorkersConfig(roles=(ImportedWorkerRoleConfig(preset=Path(".harness/workers/local.toml")),)),
        )

        assert _configured_selection(config, AssetKind.WORKERS) == ((), Path(".harness/workers"))


class TestInstalledDirectory:
    """Verify configured roots again at synchronization time."""

    def test_rejects_symlink_outside_project(self, checkout: Checkout, tmp_path: Path) -> None:
        """Reject a path redirected after configuration loading."""
        (checkout.project_root / "outside").symlink_to(tmp_path, target_is_directory=True)

        with pytest.raises(InvalidCatalogMappingError):
            _installed_directory(checkout.project_root, Path("outside"), AssetKind.SPECS)

    def test_rejects_parent_outside_project(self, checkout: Checkout) -> None:
        """Reject installation when the configured root escapes the checkout."""
        with pytest.raises(InvalidCatalogMappingError):
            _installed_directory(checkout.project_root, Path("../outside"), AssetKind.SPECS)


class TestFilePairs:
    """Verify expansion and deduplication across selections."""

    @pytest.mark.parametrize("destination", ["version.lock", "alias/version.lock", "version.lock/file"])
    def test_rejects_mappings_at_the_lock_path(self, checkout: Checkout, destination: str) -> None:
        """Block a target that would replace the lock or turn it into a directory."""
        root = checkout.project_root / ".harness"
        (root / "alias").symlink_to(root, target_is_directory=True)
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            specifications=SpecificationsConfig(root=Path(".harness"), specs=(CatalogPath(destination),)),
        )

        with pytest.raises(InvalidCatalogMappingError, match=r"version\.lock"):
            file_pairs(checkout, config, {})

        assert not (root / "version.lock").exists()

    def test_limits_mapping_to_requested_collections(self, checkout: Checkout) -> None:
        """Leave other shared selections outside a scoped synchronization."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=(), shared=(CatalogPath("shared.md"),)),
            skills=SkillsConfig(shared=(CatalogPath("session/SKILL.md"),)),
        )

        assert file_pairs(checkout, config, {}, (AssetKind.SKILLS,)) == (
            CatalogFileMapping(
                checkout.harness_root / "catalog/skills/session/SKILL.md",
                checkout.project_root / ".agents/skills/session/SKILL.md",
            ),
        )

    def test_deduplicates_overlapping_skill_selections(self, checkout: Checkout) -> None:
        """Enumerate nested files once when selections overlap."""
        skill = checkout.harness_root / "catalog/skills/session"
        nested_file = skill / "details/guide.md"
        nested_file.parent.mkdir(parents=True)
        nested_file.write_text("Guide\n", encoding="utf-8")
        main_file = skill / "SKILL.md"
        main_file.write_text("Skill\n", encoding="utf-8")
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            skills=SkillsConfig(
                shared=(CatalogPath("session"), CatalogPath("session/details"), CatalogPath("session/SKILL.md")),
            ),
        )

        assert file_pairs(checkout, config, {}) == (
            CatalogFileMapping(main_file, checkout.project_root / ".agents/skills/session/SKILL.md"),
            CatalogFileMapping(nested_file, checkout.project_root / ".agents/skills/session/details/guide.md"),
        )


class TestValidatePair:
    """Verify separation of a catalog file and its installed copy."""

    def test_rejects_installation_in_the_catalog(self, tmp_path: Path) -> None:
        """Keep installed files outside the canonical catalog."""
        catalog = tmp_path / "catalog"
        pair = CatalogFileMapping(catalog / "specs/file", catalog / "workflows/file")

        with pytest.raises(InvalidCatalogMappingError):
            _validate_pair(catalog, pair, ())

    def test_rejects_hard_link_to_catalog_file(self, tmp_path: Path) -> None:
        """Reject a copy onto the same file even when the paths differ."""
        catalog = tmp_path / "catalog"
        catalog.mkdir()
        pair = CatalogFileMapping(catalog / "shared.md", tmp_path / "shared.md")
        pair.source.write_bytes(b"Shared")
        pair.installed.hardlink_to(pair.source)

        with pytest.raises(InvalidCatalogMappingError, match=r"shared\.md"):
            _validate_pair(catalog, pair, ())


class TestValidateMappings:
    """Verify consistency across the entire selection."""

    def test_rejects_aliased_destinations(self, tmp_path: Path) -> None:
        """Recognize two destinations resolving to the same file."""
        catalog = tmp_path / "catalog"
        (tmp_path / "alias").symlink_to(tmp_path, target_is_directory=True)
        first = CatalogFileMapping(catalog / "specs/file", tmp_path / "file")
        second = CatalogFileMapping(catalog / "workflows/file", tmp_path / "alias/file")

        with pytest.raises(InvalidCatalogMappingError):
            _validate_mappings(catalog, (first, second))

    def test_rejects_a_destination_used_as_parent(self, tmp_path: Path) -> None:
        """Reject two mappings that require the same path to be a file and directory."""
        catalog = tmp_path / "catalog"
        parent = CatalogFileMapping(catalog / "specs/file", tmp_path / "file")
        child = CatalogFileMapping(catalog / "workflows/part", tmp_path / "file/part")

        with pytest.raises(InvalidCatalogMappingError):
            _validate_mappings(catalog, (parent, child))


class TestValidateFile:
    """Verify that selected paths can hold individual files."""

    def test_rejects_an_existing_file_as_parent(self, tmp_path: Path) -> None:
        """Protect an unrelated file that blocks an installation path."""
        parent = tmp_path / "parent"
        parent.write_bytes(b"Local")

        with pytest.raises(InvalidCatalogMappingError):
            _validate_file(parent / "child", ())

        assert parent.read_bytes() == b"Local"

    def test_rejects_a_directory_at_a_file_destination(self, tmp_path: Path) -> None:
        """Keep an existing directory intact."""
        directory = tmp_path / "directory"
        directory.mkdir()

        with pytest.raises(InvalidCatalogMappingError):
            _validate_file(directory, ())

        assert directory.is_dir()


class TestValidatePresence:
    """Verify missing files against their prior synchronization status."""

    def test_rejects_missing_explicit_file(self, tmp_path: Path) -> None:
        """Report an explicit file that exists in neither checkout."""
        pair = CatalogFileMapping(tmp_path / "catalog/file", tmp_path / "target/file")

        with pytest.raises(InvalidCatalogMappingError, match="file"):
            _validate_presence(pair, {})

    def test_rejects_deleted_target(self, tmp_path: Path) -> None:
        """Recognize a missing installed copy with a recorded pair."""
        pair = CatalogFileMapping(tmp_path / "catalog/file", tmp_path / "target/file")
        pair.source.parent.mkdir()
        pair.source.write_bytes(b"Shared")
        digest = Sha256Digest(hashlib.sha256(b"Shared").hexdigest())

        with pytest.raises(InvalidCatalogMappingError, match="file"):
            _validate_presence(pair, {pair.source: digest, pair.installed: digest})


class TestSyncCatalog:
    """Verify the selected synchronization direction and files."""

    @pytest.mark.parametrize(
        ("kind", "selection"),
        [
            (AssetKind.SPECS, '[specifications]\nspecs = ["nested"]'),
            (AssetKind.WORKFLOWS, '[workflows]\nfragments = ["nested"]'),
            (AssetKind.SKILLS, '[skills]\nshared = ["nested"]'),
            (AssetKind.AGENTS_MD, '[agents_md]\nfragments = []\nshared = ["nested"]'),
            (AssetKind.WORKERS, '[workers]\nshared = ["nested"]'),
        ],
    )
    def test_synchronizes_selected_directory_under_custom_root(
        self, checkout: Checkout, kind: AssetKind, selection: str
    ) -> None:
        """Install and return shared edits while leaving neighboring project files alone."""
        config = selection + '\nroot = "custom"\n'
        if kind != AssetKind.AGENTS_MD:
            config += _AGENTS_CONFIG
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog" / kind
        (source / "nested").mkdir(parents=True)
        shared = source / "nested/shared.md"
        shared.write_bytes(b"Shared entry")
        (source / "unselected.md").write_bytes(b"Unselected")
        target = checkout.project_root / "custom"
        (target / "nested").mkdir(parents=True)
        local = target / "nested/local.md"
        local.write_bytes(b"Local entry")
        installed = target / "nested/shared.md"

        sync_catalog(checkout, CopyDirection.INSTALL, (kind,), {})

        assert installed.read_bytes() == b"Shared entry"
        assert not (target / "unselected.md").exists()
        assert local.read_bytes() == b"Local entry"
        baseline = Sha256Digest(hashlib.sha256(b"Shared entry").hexdigest())
        installed.write_bytes(b"Edited entry")

        sync_catalog(checkout, CopyDirection.RETURN, (kind,), {shared: baseline, installed: baseline})

        assert shared.read_bytes() == b"Edited entry"
        assert (source / "unselected.md").read_bytes() == b"Unselected"
        assert not (source / "nested/local.md").exists()

    def test_returns_explicitly_selected_new_file(self, checkout: Checkout) -> None:
        """Publish only a named project file even when its catalog directory is absent."""
        config = _AGENTS_CONFIG + '[skills]\nshared = ["session", "session/guide.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        installed = checkout.project_root / ".agents/skills/session"
        installed.mkdir(parents=True)
        (installed / "guide.md").write_bytes(b"Shared guide")
        (installed / "local.md").write_bytes(b"Local file")

        sync_catalog(checkout, CopyDirection.RETURN, (AssetKind.SKILLS,), {})

        source = checkout.harness_root / "catalog/skills/session"
        assert (source / "guide.md").read_bytes() == b"Shared guide"
        assert not (source / "local.md").exists()

    @pytest.mark.parametrize("direction", list(CopyDirection))
    def test_rejects_a_deleted_paired_file(self, checkout: Checkout, direction: CopyDirection) -> None:
        """Keep a deleted catalog file in scope while its installed counterpart exists."""
        config = _AGENTS_CONFIG + '[skills]\nshared = ["session"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog/skills/session/guide.md"
        installed = checkout.project_root / ".agents/skills/session/guide.md"
        installed.parent.mkdir(parents=True)
        installed.write_bytes(b"Edited entry")
        digest = Sha256Digest(hashlib.sha256(b"Previous entry").hexdigest())

        with pytest.raises(InvalidCatalogMappingError, match=r"guide\.md"):
            sync_catalog(checkout, direction, (AssetKind.SKILLS,), {source: digest, installed: digest})

        assert not source.exists()
        assert installed.read_bytes() == b"Edited entry"

    @pytest.mark.parametrize("kinds", [(AssetKind.SPECS,), (AssetKind.SPECS, AssetKind.WORKFLOWS)])
    def test_rejects_conflicting_destinations_before_installation(
        self, checkout: Checkout, kinds: tuple[AssetKind, ...]
    ) -> None:
        """Check all configured destinations even when only one collection is requested."""
        config = (
            _AGENTS_CONFIG + '[specifications]\nroot = "common"\nspecs = ["first.md", "conflict.md"]\n'
            '[workflows]\nroot = "common"\nfragments = ["conflict.md"]\n'
        )
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        for filename in ("specs/first.md", "specs/conflict.md", "workflows/conflict.md"):
            path = checkout.harness_root / "catalog" / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(filename, encoding="utf-8")

        with pytest.raises(InvalidCatalogMappingError, match=r"conflict\.md"):
            sync_catalog(checkout, CopyDirection.INSTALL, kinds, {})

        assert not (checkout.project_root / "common/first.md").exists()
        assert not (checkout.project_root / "common/conflict.md").exists()

    def test_rejects_dangling_parent_link_before_installation(self, checkout: Checkout) -> None:
        """Leave earlier files untouched if a later path has a dangling link inside the root."""
        config = _AGENTS_CONFIG + '[specifications]\nspecs = ["first.md", "linked/second.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog/specs"
        (source / "linked").mkdir(parents=True)
        (source / "first.md").write_bytes(b"First")
        (source / "linked/second.md").write_bytes(b"Second")
        target = checkout.project_root / "specs"
        target.mkdir()
        link = target / "linked"
        link.symlink_to("missing", target_is_directory=True)

        with pytest.raises(InvalidCatalogMappingError, match="linked"):
            sync_catalog(checkout, CopyDirection.INSTALL, (AssetKind.SPECS,), {})

        assert not (target / "first.md").exists()
        assert link.readlink() == Path("missing")
        assert not (target / "missing").exists()

    def test_rejects_copying_onto_same_file(self, checkout: Checkout) -> None:
        """Protect the catalog when a configured root points back into it."""
        config = _AGENTS_CONFIG + '[specifications]\nroot = "vendor/catalog/specs"\nspecs = ["selected.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog/specs/selected.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Shared entry")

        with pytest.raises(InvalidCatalogMappingError, match=r"selected\.md"):
            sync_catalog(checkout, CopyDirection.INSTALL, (AssetKind.SPECS,), {})

        assert source.read_bytes() == b"Shared entry"
