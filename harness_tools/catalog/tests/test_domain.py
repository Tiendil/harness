"""Tests for selecting and synchronizing catalog files."""

import hashlib
import os
from pathlib import Path

import pytest

from harness_tools.catalog import (
    CatalogFileMapping,
    CopyDirection,
    file_pairs,
    generation_pairs,
    restore_deleted,
    sync_catalog,
    validate_installed_inputs,
)
from harness_tools.catalog.domain import (
    _configured_selection,
    _installed_directory,
    _is_selected_directory,
    _needs_copy,
    _requested_pairs,
    _validate_file,
    _validate_mappings,
    _validate_pair,
    _validate_presence,
    _validate_restoration,
    catalog_selections,
)
from harness_tools.catalog.entities import CatalogCollectionMapping
from harness_tools.catalog.errors import InvalidCatalogMappingError, MissingInstalledFileError
from harness_tools.domain import AssetKind, Sha256Digest, hash_file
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
_EMPTY_CONFIG = HarnessConfig(agents_md=AgentsMdConfig(fragments=()))
_ORIGINAL = Sha256Digest(hashlib.sha256(b"Original").hexdigest())


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path) -> Checkout:
    project = tmp_path / "project"
    (project / ".harness").mkdir(parents=True)
    return Checkout(harness_root=project / "vendor", project_root=project)


def _file_contents(checkout: Checkout) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in checkout.project_root.rglob("*") if path.is_file()}


class TestCatalogSelections:
    """Verify the roots and selections used by each collection."""

    def test_selects_each_collection_under_its_default_root(self, checkout: Checkout) -> None:
        """Map each selection under the default checkout root for its collection."""
        selected = (CatalogPath("file.md"),)
        skills = (CatalogPath("session"),)
        config = HarnessConfig(
            specifications=SpecificationsConfig(shared=selected),
            workflows=WorkflowsConfig(shared=selected),
            skills=SkillsConfig(shared=skills),
            agents_md=AgentsMdConfig(fragments=(), shared=selected),
            workers=WorkersConfig(shared=selected),
        )
        catalog = checkout.harness_root / "catalog"
        project = checkout.project_root

        assert set(catalog_selections(checkout, config)) == {
            CatalogCollectionMapping(catalog / "specs", project / "specs", selected),
            CatalogCollectionMapping(catalog / "workflows", project / ".harness/workflows", selected),
            CatalogCollectionMapping(catalog / "skills", project / ".agents/skills", skills),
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
            specifications=SpecificationsConfig(shared=(CatalogPath("valid.md"),)),
        )

        with pytest.raises(InvalidCatalogMappingError):
            tuple(catalog_selections(checkout, config))


class TestGenerationPairs:
    """Verify which selected files a generator can resolve."""

    def test_includes_missing_file_only_from_requested_collection(self, checkout: Checkout) -> None:
        """Map an explicit file before either copy exists."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=(), shared=(CatalogPath("intro.md"),)),
            workers=WorkersConfig(root=Path("team"), shared=(CatalogPath("roles/editor.md"),)),
        )

        assert tuple(generation_pairs(checkout, config, AssetKind.WORKERS)) == (
            CatalogFileMapping(
                checkout.harness_root / "catalog/workers/roles/editor.md",
                checkout.project_root / "team/roles/editor.md",
            ),
        )

    def test_empty_selection(self, checkout: Checkout) -> None:
        """Leave the generator with no shared paths."""
        assert not tuple(generation_pairs(checkout, _EMPTY_CONFIG, AssetKind.WORKERS))


class TestValidateInstalledInputs:
    """Verify which shared copies a generator requires."""

    def test_requires_nested_files_for_the_whole_selection(self, checkout: Checkout) -> None:
        """Check that the index has the selected nested specification."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            specifications=SpecificationsConfig(shared=(CatalogPath("meta/format.md"),)),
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
            specifications=SpecificationsConfig(root=Path(".harness"), shared=(CatalogPath(destination),)),
        )

        with pytest.raises(InvalidCatalogMappingError, match=r"version\.lock"):
            file_pairs(checkout, config)

        assert not (root / "version.lock").exists()

    def test_deduplicates_overlapping_skill_selections(self, checkout: Checkout) -> None:
        """Enumerate nested files once when selections overlap."""
        skill = checkout.harness_root / "catalog/skills/session"
        nested_file = skill / "details/SKILL.md"
        nested_file.parent.mkdir(parents=True)
        nested_file.write_text("Guide\n", encoding="utf-8")
        main_file = skill / "SKILL.md"
        main_file.write_text("Skill\n", encoding="utf-8")
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            skills=SkillsConfig(shared=(CatalogPath("session"), CatalogPath("session/details"))),
        )

        assert file_pairs(checkout, config) == (
            CatalogFileMapping(main_file, checkout.project_root / ".agents/skills/session/SKILL.md"),
            CatalogFileMapping(nested_file, checkout.project_root / ".agents/skills/session/details/SKILL.md"),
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


class TestNeedsCopy:
    """Verify which side can be copied without discarding changes."""

    @pytest.mark.parametrize("direction", list(CopyDirection))
    @pytest.mark.parametrize("paired", [True, False])
    def test_equal_contents(self, tmp_path: Path, direction: CopyDirection, paired: bool) -> None:
        """Matching edits need no copy even when both differ from the lock."""
        pair = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        pair.source.write_bytes(b"Identical")
        pair.installed.write_bytes(b"Identical")
        recorded = {pair.source: _ORIGINAL, pair.installed: _ORIGINAL} if paired else {}

        assert not _needs_copy(pair, direction, recorded)

    @pytest.mark.parametrize(
        ("direction", "present"),
        [(CopyDirection.INSTALL, "catalog"), (CopyDirection.RETURN, "installed")],
    )
    def test_first_copy(self, tmp_path: Path, direction: CopyDirection, present: str) -> None:
        """Create a missing destination on first use and do nothing in the reverse direction."""
        pair = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        (tmp_path / present).write_bytes(b"New")

        for operation in CopyDirection:
            assert _needs_copy(pair, operation, {}) == (operation == direction)

    @pytest.mark.parametrize(
        ("direction", "edited"),
        [(CopyDirection.INSTALL, "catalog"), (CopyDirection.RETURN, "installed")],
    )
    def test_only_the_source_changed(self, tmp_path: Path, direction: CopyDirection, edited: str) -> None:
        """A changed source can replace a destination at the baseline."""
        pair = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        pair.source.write_bytes(b"Original")
        pair.installed.write_bytes(b"Original")
        (tmp_path / edited).write_bytes(b"Edited")

        assert _needs_copy(pair, direction, {pair.source: _ORIGINAL, pair.installed: _ORIGINAL})

    @pytest.mark.parametrize("direction", list(CopyDirection))
    @pytest.mark.parametrize("recorded", [(), ("installed",), ("catalog",), ("catalog", "installed")])
    def test_differing_files_without_a_baseline(
        self, tmp_path: Path, direction: CopyDirection, recorded: tuple[str, ...]
    ) -> None:
        """Neither an unpaired path nor differing recorded hashes permit an overwrite."""
        pair = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        pair.source.write_bytes(b"Original")
        pair.installed.write_bytes(b"Local")
        hashes = {tmp_path / name: hash_file(tmp_path / name) for name in recorded}

        with pytest.raises(InvalidCatalogMappingError) as error:
            _needs_copy(pair, direction, hashes)

        assert "baseline" in str(error.value).lower()
        assert str(pair.source) in str(error.value)
        assert str(pair.installed) in str(error.value)


class TestIsSelectedDirectory:
    """Verify requests for directories without any current file pairs."""

    def test_known_collection(self, tmp_path: Path) -> None:
        """A collection can be requested before it has shared entries."""
        assert _is_selected_directory(tmp_path, Path("skills"), _EMPTY_CONFIG)

    @pytest.mark.parametrize(
        ("artifact", "selected"),
        [
            ("skills/session/docs", True),
            ("skills/session", True),
            ("skills/session/docs/empty", True),
            ("skills/session/docs/empty/..", False),
            ("skills/session/docs/link", False),
            ("skills/session/docs/local", False),
            ("skills/session/other", False),
            ("unknown", False),
        ],
    )
    def test_empty_directory_scope(self, tmp_path: Path, artifact: str, selected: bool) -> None:
        """Accept selected directories, their ancestors and their catalog subdirectories."""
        config = HarnessConfig(
            agents_md=AgentsMdConfig(fragments=()),
            skills=SkillsConfig(shared=(CatalogPath("session/docs"),)),
        )
        (tmp_path / "skills/session/docs/empty").mkdir(parents=True)
        (tmp_path / "skills/session/docs/link").symlink_to(tmp_path, target_is_directory=True)
        (tmp_path / "skills/session/other").mkdir()

        assert _is_selected_directory(tmp_path, Path(artifact), config) == selected


class TestRequestedPairs:
    """Verify the union of catalog-relative file, directory, and collection requests."""

    def test_defaults_to_the_whole_selection(self, tmp_path: Path) -> None:
        """Keep all pairs when the command lists no artifacts."""
        pair = CatalogFileMapping(tmp_path / "specs/shared.md", tmp_path / "installed/shared.md")

        assert _requested_pairs(tmp_path, (pair,), (), _EMPTY_CONFIG) == (pair,)

    def test_skips_an_empty_collection(self, tmp_path: Path) -> None:
        """Initialization can request a known collection with no configured files."""
        assert not _requested_pairs(tmp_path, (), (Path("workflows"),), _EMPTY_CONFIG)

    def test_unions_overlapping_requests(self, tmp_path: Path) -> None:
        """Include only matched files, once each, even under overlapping requests."""
        pairs = tuple(
            CatalogFileMapping(tmp_path / name, tmp_path / "installed" / name)
            for name in ("skills/session/SKILL.md", "specs/meta/file.md", "specs/extra.md", "specs/other.md")
        )
        artifacts = (Path("skills"), Path("specs/meta"), Path("specs/meta/file.md"), Path("specs/extra.md"))

        assert _requested_pairs(tmp_path, pairs, artifacts, _EMPTY_CONFIG) == pairs[:3]

    @pytest.mark.parametrize("artifact", [".", "/specs/file", "specs/../specs/file", "unknown", "specs/other"])
    def test_rejects_invalid_or_unselected_paths(self, tmp_path: Path, artifact: str) -> None:
        """One valid request cannot authorize another path."""
        pair = CatalogFileMapping(tmp_path / "specs/file", tmp_path / "installed/file")

        with pytest.raises(InvalidCatalogMappingError):
            _requested_pairs(tmp_path, (pair,), (Path("specs/file"), Path(artifact)), _EMPTY_CONFIG)


class TestValidateRestoration:
    """Verify that restoration requires a deleted catalog file and a surviving paired copy."""

    @pytest.mark.parametrize("content", [b"Original", b"Edited"])
    def test_accepts_a_surviving_copy(self, tmp_path: Path, content: bytes) -> None:
        """A project edit can be restored just like an unchanged copy."""
        pair = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        pair.installed.write_bytes(content)

        _validate_restoration(pair, {pair.source: _ORIGINAL, pair.installed: _ORIGINAL})

        assert not pair.source.exists()
        assert pair.installed.read_bytes() == content

    @pytest.mark.parametrize(
        ("present", "paired"),
        [(("installed",), False), (("catalog", "installed"), True), (("catalog",), True), ((), True)],
    )
    def test_rejects_ineligible_pairs(self, tmp_path: Path, present: tuple[str, ...], paired: bool) -> None:
        """A missing baseline, existing catalog file, or missing copy prevents restoration."""
        pair = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        for name in present:
            (tmp_path / name).write_bytes(b"Original")
        recorded = {pair.source: _ORIGINAL, pair.installed: _ORIGINAL} if paired else {}

        with pytest.raises(InvalidCatalogMappingError) as error:
            _validate_restoration(pair, recorded)

        assert str(pair.source) in str(error.value)
        assert str(pair.installed) in str(error.value)


class TestRestoreDeleted:
    """Verify that only named files with deleted catalog counterparts can be restored."""

    def test_requires_an_explicit_file(self, checkout: Checkout) -> None:
        """A missing file list must not authorize the entire selection."""
        with pytest.raises(InvalidCatalogMappingError, match="--restore-deleted"):
            restore_deleted(checkout, (), {})

    def test_restores_only_requested_pairs(self, checkout: Checkout) -> None:
        """A directory selection can retain two deleted files without authorizing both."""
        config = _AGENTS_CONFIG + '[skills]\nshared = ["session"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        catalog = checkout.harness_root / "catalog/skills/session"
        installed = checkout.project_root / ".agents/skills/session"
        installed.mkdir(parents=True)
        (installed / "SKILL.md").write_bytes(b"Session")
        recorded = {}
        for name in ("guide.md", "other.md"):
            (installed / name).write_bytes(b"Local edit")
            recorded[catalog / name] = recorded[installed / name] = _ORIGINAL

        restore_deleted(checkout, (Path("skills/session/guide.md"),), recorded)

        assert (catalog / "guide.md").read_bytes() == b"Local edit"
        assert not (catalog / "other.md").exists()

    @pytest.mark.parametrize(
        "invalid",
        [
            "specs",
            "specs/shared",
            "specs/shared/../shared/file.md",
            "specs/shared/local.md",
            "specs/new.md",
            "specs/current.md",
            "specs/missing.md",
        ],
    )
    def test_rejects_mixed_request_without_restoring_any_file(self, checkout: Checkout, invalid: str) -> None:
        """One ineligible argument must block restoration of an eligible catalog file."""
        config = _AGENTS_CONFIG + (
            '[specifications]\nshared = ["shared/file.md", "new.md", "current.md", "missing.md"]\n'
        )
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        catalog = checkout.harness_root / "catalog/specs"
        target = checkout.project_root / "specs"
        catalog.mkdir(parents=True)
        (target / "shared").mkdir(parents=True)
        (catalog / "current.md").write_bytes(b"Existing")
        for name in ("shared/file.md", "shared/local.md", "new.md", "current.md"):
            (target / name).write_bytes(b"Local")
        recorded = {
            directory / name: _ORIGINAL
            for directory in (catalog, target)
            for name in ("shared/file.md", "current.md", "missing.md")
        }
        before = _file_contents(checkout)

        with pytest.raises(InvalidCatalogMappingError) as error:
            restore_deleted(checkout, (Path("specs/shared/file.md"), Path(invalid)), recorded)

        assert invalid in str(error.value)
        assert _file_contents(checkout) == before


class TestSyncCatalog:
    """Verify the selected synchronization direction and files."""

    @pytest.fixture(name="unpublished_specs")
    def _unpublished_specs(self, checkout: Checkout) -> Checkout:
        config = _AGENTS_CONFIG + '[specifications]\nshared = ["session/guide.md", "other.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        installed = checkout.project_root / "specs"
        (installed / "session").mkdir(parents=True)
        (installed / "session/local.md").write_bytes(b"Project only")
        (installed / "session/guide.md").write_bytes(b"New shared guide")
        (installed / "other.md").write_bytes(b"Other")
        return checkout

    def test_return_filters_files_by_directory(self, unpublished_specs: Checkout) -> None:
        """A directory request publishes only explicitly selected files below it."""
        sync_catalog(unpublished_specs, CopyDirection.RETURN, (Path("specs/session"),), {})

        catalog = unpublished_specs.harness_root / "catalog/specs"
        assert (catalog / "session/guide.md").read_bytes() == b"New shared guide"
        assert not (catalog / "session/local.md").exists()
        assert not (catalog / "other.md").exists()

    def test_return_rejects_a_local_neighbor(self, unpublished_specs: Checkout) -> None:
        """Requesting a project-owned file must not publish it or another selected file."""
        artifacts = (Path("specs/session/guide.md"), Path("specs/session/local.md"))
        before = _file_contents(unpublished_specs)

        with pytest.raises(InvalidCatalogMappingError, match=r"session/local\.md"):
            sync_catalog(unpublished_specs, CopyDirection.RETURN, artifacts, {})

        assert _file_contents(unpublished_specs) == before

    @pytest.mark.parametrize("direction", list(CopyDirection))
    def test_leaves_identical_files_untouched(self, checkout: Checkout, direction: CopyDirection) -> None:
        """Skip metadata updates when the bytes already match."""
        config = _AGENTS_CONFIG + '[specifications]\nshared = ["shared.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog/specs/shared.md"
        installed = checkout.project_root / "specs/shared.md"
        for timestamp, path in enumerate((source, installed), start=1):
            path.parent.mkdir(parents=True)
            path.write_bytes(b"Identical")
            os.utime(path, (timestamp, timestamp))

        sync_catalog(checkout, direction, (), {})

        assert source.stat().st_mtime == 1
        assert installed.stat().st_mtime == 2

    @pytest.mark.parametrize("direction", list(CopyDirection))
    def test_reports_all_conflicts_before_writing(self, checkout: Checkout, direction: CopyDirection) -> None:
        """Keep a safe update pending if a destination changed or both sides diverged."""
        config = _AGENTS_CONFIG + (
            '[specifications]\nshared = ["safe.md", "destination.md", "both.md", "new.md", "missing.md"]\n'
        )
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        catalog = checkout.harness_root / "catalog/specs"
        target = checkout.project_root / "specs"
        source, destination = (catalog, target) if direction == CopyDirection.INSTALL else (target, catalog)
        recorded = {}
        for directory in (source, destination):
            directory.mkdir(parents=True)
            for name in ("safe.md", "destination.md", "both.md"):
                (directory / name).write_bytes(b"Original")
                recorded[directory / name] = _ORIGINAL
        (source / "safe.md").write_bytes(b"Safe update")
        (destination / "destination.md").write_bytes(b"Newer edit")
        (source / "both.md").write_bytes(b"One")
        (destination / "both.md").write_bytes(b"Two")
        (source / "new.md").write_bytes(b"Incoming")
        (destination / "new.md").write_bytes(b"Existing")
        before = _file_contents(checkout)

        with pytest.raises(InvalidCatalogMappingError) as error:
            sync_catalog(checkout, direction, (), recorded)

        diagnostic = str(error.value)
        reason = "The installed copy changed" if direction == CopyDirection.INSTALL else "The catalog file changed"
        assert reason in diagnostic
        assert "Both the catalog file and the installed copy changed" in diagnostic
        assert "baseline" in diagnostic
        for name in ("destination.md", "both.md", "new.md", "missing.md"):
            assert str(catalog / name) in diagnostic
            assert str(target / name) in diagnostic
        assert _file_contents(checkout) == before

    @pytest.mark.parametrize("direction", list(CopyDirection))
    def test_rejects_a_deleted_target(self, checkout: Checkout, direction: CopyDirection) -> None:
        """Never silently undo a target deletion or propagate it to the catalog."""
        config = _AGENTS_CONFIG + '[specifications]\nshared = ["shared.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog/specs/shared.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Original")
        installed = checkout.project_root / "specs/shared.md"

        with pytest.raises(InvalidCatalogMappingError) as error:
            sync_catalog(checkout, direction, (), {source: _ORIGINAL, installed: _ORIGINAL})

        assert str(source) in str(error.value)
        assert str(installed) in str(error.value)
        assert source.read_bytes() == b"Original"
        assert not installed.exists()

    @pytest.mark.parametrize(
        ("kind", "selection"),
        [
            (AssetKind.SPECS, '[specifications]\nshared = ["nested/shared.md"]'),
            (AssetKind.WORKFLOWS, '[workflows]\nshared = ["nested/shared.md"]'),
            (AssetKind.AGENTS_MD, '[agents_md]\nfragments = []\nshared = ["nested/shared.md"]'),
            (AssetKind.WORKERS, '[workers]\nshared = ["nested/shared.md"]'),
        ],
    )
    def test_synchronizes_selected_files_under_custom_root(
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

        sync_catalog(checkout, CopyDirection.INSTALL, (Path(kind),), {})

        assert installed.read_bytes() == b"Shared entry"
        assert not (target / "unselected.md").exists()
        assert local.read_bytes() == b"Local entry"
        baseline = Sha256Digest(hashlib.sha256(b"Shared entry").hexdigest())
        installed.write_bytes(b"Edited entry")

        sync_catalog(checkout, CopyDirection.RETURN, (Path(kind),), {shared: baseline, installed: baseline})

        assert shared.read_bytes() == b"Edited entry"
        assert (source / "unselected.md").read_bytes() == b"Unselected"
        assert not (source / "nested/local.md").exists()

    def test_returns_an_entire_new_skill_from_a_custom_root(self, checkout: Checkout) -> None:
        """Publish the selected skill with nested resources on its first return."""
        config = _AGENTS_CONFIG + '[skills]\nroot = "custom"\nshared = ["session", "other"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        installed = checkout.project_root / "custom"
        (installed / "session/assets").mkdir(parents=True)
        (installed / "session/SKILL.md").write_bytes(b"Session")
        (installed / "session/assets/template.txt").write_bytes(b"Template")
        (installed / "other").mkdir()
        (installed / "other/SKILL.md").write_bytes(b"Other")

        sync_catalog(checkout, CopyDirection.RETURN, (Path("skills/session"),), {})

        catalog = checkout.harness_root / "catalog/skills"
        assert (catalog / "session/SKILL.md").read_bytes() == b"Session"
        assert (catalog / "session/assets/template.txt").read_bytes() == b"Template"
        assert not (catalog / "other").exists()

    def test_reports_a_file_blocking_the_catalog_skill_directory(self, checkout: Checkout) -> None:
        """Identify the blocked destination and preserve both sides of the return."""
        config = _AGENTS_CONFIG + '[skills]\nshared = ["session"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        installed = checkout.project_root / ".agents/skills/session"
        installed.mkdir(parents=True)
        (installed / "SKILL.md").write_bytes(b"Session")
        catalog = checkout.harness_root / "catalog/skills/session"
        catalog.parent.mkdir(parents=True)
        catalog.write_bytes(b"Existing file")
        before = _file_contents(checkout)

        with pytest.raises(InvalidCatalogMappingError) as error:
            sync_catalog(checkout, CopyDirection.RETURN, (Path("skills/session"),), {})

        assert str(catalog) in str(error.value)
        assert "directory" in str(error.value).lower()
        assert _file_contents(checkout) == before

    def test_returns_explicitly_selected_new_file(self, checkout: Checkout) -> None:
        """Publish only a named project file even when its catalog directory is absent."""
        config = _AGENTS_CONFIG + '[specifications]\nshared = ["session/guide.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        installed = checkout.project_root / "specs/session"
        installed.mkdir(parents=True)
        (installed / "guide.md").write_bytes(b"Shared guide")
        (installed / "local.md").write_bytes(b"Local file")

        sync_catalog(checkout, CopyDirection.RETURN, (Path(AssetKind.SPECS),), {})

        source = checkout.harness_root / "catalog/specs/session"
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
        (installed.parent / "SKILL.md").write_bytes(b"Session")
        installed.write_bytes(b"Edited entry")
        digest = Sha256Digest(hashlib.sha256(b"Previous entry").hexdigest())

        with pytest.raises(InvalidCatalogMappingError, match=r"guide\.md"):
            sync_catalog(checkout, direction, (Path(AssetKind.SKILLS),), {source: digest, installed: digest})

        assert not source.exists()
        assert not (source.parent / "SKILL.md").exists()
        assert installed.read_bytes() == b"Edited entry"

    @pytest.mark.parametrize("artifacts", [(Path("specs"),), (Path("specs"), Path("workflows"))])
    def test_rejects_conflicting_destinations_before_installation(
        self, checkout: Checkout, artifacts: tuple[Path, ...]
    ) -> None:
        """Check all configured destinations even when only one collection is requested."""
        config = (
            _AGENTS_CONFIG + '[specifications]\nroot = "common"\nshared = ["first.md", "conflict.md"]\n'
            '[workflows]\nroot = "common"\nshared = ["conflict.md"]\n'
        )
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        for filename in ("specs/first.md", "specs/conflict.md", "workflows/conflict.md"):
            path = checkout.harness_root / "catalog" / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(filename, encoding="utf-8")

        with pytest.raises(InvalidCatalogMappingError, match=r"conflict\.md"):
            sync_catalog(checkout, CopyDirection.INSTALL, artifacts, {})

        assert not (checkout.project_root / "common/first.md").exists()
        assert not (checkout.project_root / "common/conflict.md").exists()

    def test_rejects_dangling_parent_link_before_installation(self, checkout: Checkout) -> None:
        """Leave earlier files untouched if a later path has a dangling link inside the root."""
        config = _AGENTS_CONFIG + '[specifications]\nshared = ["first.md", "linked/second.md"]\n'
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
            sync_catalog(checkout, CopyDirection.INSTALL, (Path(AssetKind.SPECS),), {})

        assert not (target / "first.md").exists()
        assert link.readlink() == Path("missing")
        assert not (target / "missing").exists()

    def test_rejects_copying_onto_same_file(self, checkout: Checkout) -> None:
        """Protect the catalog when a configured root points back into it."""
        config = _AGENTS_CONFIG + '[specifications]\nroot = "vendor/catalog/specs"\nshared = ["selected.md"]\n'
        (checkout.project_root / ".harness/config.toml").write_text(config, encoding="utf-8")
        source = checkout.harness_root / "catalog/specs/selected.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Shared entry")

        with pytest.raises(InvalidCatalogMappingError, match=r"selected\.md"):
            sync_catalog(checkout, CopyDirection.INSTALL, (Path(AssetKind.SPECS),), {})

        assert source.read_bytes() == b"Shared entry"
