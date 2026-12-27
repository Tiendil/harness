"""Tests for lock input discovery, recording, and comparison."""

import hashlib
import json
import os
import shlex
from pathlib import Path

import pytest

from harness_tools.catalog import CatalogFileMapping, CopyDirection, restore_deleted, sync_catalog
from harness_tools.domain import ProjectPath, Sha256Digest
from harness_tools.lock import check_lock, record_lock, recorded_sources
from harness_tools.lock.domain import _catalog_drift, collect_sources
from harness_tools.lock.entities import HarnessLock
from harness_tools.lock.errors import CatalogDriftError
from harness_tools.lock.operations import read_lock, write_lock
from harness_tools.project import Checkout

_SHARED_SPEC = ProjectPath("specs/reused.md")
_CATALOG_SPEC = ProjectPath("vendor/catalog/specs/reused.md")
_CONFIG = ProjectPath(".harness/config.toml")
_LOCK = ".harness/version.lock"
_PRESET = ProjectPath("team/editor.toml")
_CATALOG_PRESET = ProjectPath("vendor/catalog/workers/editor.toml")
_ORIGINAL_CONFIG = '[agents_md]\nfragments = []\n[specifications]\nshared = ["reused.md"]\n'


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Checkout:
    project = tmp_path / "project"
    harness = project / "vendor"
    targets = (
        (project / _CONFIG, _ORIGINAL_CONFIG),
        (project / _SHARED_SPEC, "Shared content\n"),
        (harness / "catalog/specs/reused.md", "Shared content\n"),
        (project / ".harness/agents.md.d/AGENTS.md.tera", "Instructions template\n"),
        (harness / "catalog/codex/config.toml", "project_doc_max_bytes = 1048576\n"),
        (tmp_path / "mise", "#!/bin/sh\nprintf '%s\\n' '[]'\n"),
    )
    for path, content in targets:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    (tmp_path / "mise").chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path), prepend=os.pathsep)
    return Checkout(harness_root=harness, project_root=project)


@pytest.fixture(name="deleted_source")
def _deleted_source(checkout: Checkout) -> Path:
    config = checkout.project_root / _CONFIG
    config.write_text(config.read_text(encoding="utf-8") + '[skills]\nshared = ["session"]\n', encoding="utf-8")
    source = checkout.harness_root / "catalog/skills/session/guide.md"
    installed = checkout.project_root / ".agents/skills/session/guide.md"
    for path in (source, installed):
        path.parent.mkdir(parents=True)
        (path.parent / "SKILL.md").write_bytes(b"Session")
        path.write_bytes(b"Shared guide")
    record_lock(checkout)
    source.unlink()
    return source


def _add_shared_preset(checkout: Checkout) -> None:
    project = checkout.project_root
    config = project / _CONFIG
    config.write_text(
        config.read_text(encoding="utf-8") + '[workers]\nroot = "team"\nshared = ["editor.toml"]\n'
        '[[workers.role]]\nimport = "team/editor.toml"\n',
        encoding="utf-8",
    )
    for path in (project / _PRESET, project / _CATALOG_PRESET):
        path.parent.mkdir(parents=True)
        path.write_text('name = "editor"\ndescription = "Editor"\nfragments = []\n', encoding="utf-8")


@pytest.fixture(name="invalid_preset")
def _invalid_preset(checkout: Checkout) -> Checkout:
    _add_shared_preset(checkout)
    record_lock(checkout)
    (checkout.project_root / _PRESET).write_text("name = [\n", encoding="utf-8")
    return checkout


@pytest.fixture(name="mixed_changes")
def _mixed_changes(checkout: Checkout) -> Checkout:
    _add_shared_preset(checkout)
    project = checkout.project_root
    (project / "specs/old.md").write_bytes(b"Old")
    record_lock(checkout)
    (project / _PRESET).unlink()
    (project / _SHARED_SPEC).write_bytes(b"Local edit")
    (project / "specs/old.md").rename(project / "specs/new.md")
    return checkout


def _assert_invalid_preset_diagnostic(error: CatalogDriftError) -> None:
    diagnostic = str(error)
    assert _PRESET in diagnostic.split()
    assert _CATALOG_PRESET in diagnostic.split()
    assert "Could not load" in diagnostic
    assert "preset" in diagnostic
    assert "Invalid value" in diagnostic


class TestCatalogDrift:
    """Verify diagnostics for each state of a selected pair."""

    def test_equal_hashes(self, checkout: Checkout) -> None:
        """Accept a complete pair when both digests match."""
        pair = CatalogFileMapping(checkout.project_root / _CATALOG_SPEC, checkout.project_root / _SHARED_SPEC)
        digest = Sha256Digest(hashlib.sha256(b"Shared").hexdigest())

        assert _catalog_drift(checkout, (pair,), {_CATALOG_SPEC: digest, _SHARED_SPEC: digest}) is None

    @pytest.mark.parametrize(
        ("present", "diagnostic"),
        [
            ((), "Missing both"),
            ((_CATALOG_SPEC,), "Missing installed"),
            ((_SHARED_SPEC,), "Missing catalog"),
            ((_SHARED_SPEC, _CATALOG_SPEC), "differs"),
        ],
    )
    def test_identifies_both_paths(
        self, checkout: Checkout, present: tuple[ProjectPath, ...], diagnostic: str
    ) -> None:
        """Report the affected pair and the reason it cannot form a baseline."""
        pair = CatalogFileMapping(checkout.project_root / _CATALOG_SPEC, checkout.project_root / _SHARED_SPEC)
        hashes = {path: Sha256Digest(hashlib.sha256(path.encode()).hexdigest()) for path in present}

        drift = _catalog_drift(checkout, (pair,), hashes)

        assert drift is not None
        rendered = str(drift)
        assert diagnostic in rendered
        assert _SHARED_SPEC in rendered.split()
        assert _CATALOG_SPEC in rendered.split()


class TestRecordedSources:
    """Verify which recorded paths are available for synchronization."""

    def test_new_skill_files_enter_the_lock_on_return_and_recording(self, checkout: Checkout) -> None:
        """Track a new nested file without changing the configured skill selection."""
        config = checkout.project_root / _CONFIG
        config.write_text(_ORIGINAL_CONFIG + '[skills]\nshared = ["session"]\n', encoding="utf-8")
        catalog = checkout.harness_root / "catalog/skills/session"
        installed = checkout.project_root / ".agents/skills/session"
        (catalog / "docs").mkdir(parents=True)
        (catalog / "SKILL.md").write_bytes(b"Session")
        (catalog / "docs/guide.md").write_bytes(b"Guide")

        sync_catalog(checkout, CopyDirection.INSTALL, (), {})
        assert (installed / "SKILL.md").read_bytes() == b"Session"
        assert (installed / "docs/guide.md").read_bytes() == b"Guide"
        record_lock(checkout)
        (installed / "docs/local.md").write_bytes(b"Local")
        comparison = check_lock(checkout)
        assert comparison.added == (ProjectPath(".agents/skills/session/docs/local.md"),)
        assert comparison.catalog_drift is not None
        assert "vendor/catalog/skills/session/docs/local.md" in comparison.catalog_drift
        assert ".agents/skills/session/docs/local.md" in comparison.catalog_drift

        (installed / "SKILL.md").write_bytes(b"Updated session")
        (installed / "docs/guide.md").write_bytes(b"Updated guide")
        sync_catalog(checkout, CopyDirection.RETURN, (), recorded_sources(checkout))
        assert (catalog / "SKILL.md").read_bytes() == b"Updated session"
        assert (catalog / "docs/guide.md").read_bytes() == b"Updated guide"
        assert (catalog / "docs/local.md").read_bytes() == b"Local"
        record_lock(checkout)
        recorded = recorded_sources(checkout)
        assert recorded[catalog / "docs/local.md"] == recorded[installed / "docs/local.md"]
        _assert_matching_lock(checkout)

    def test_only_shared_rendered_fragments_have_a_catalog_baseline(self, checkout: Checkout) -> None:
        """Return shared edits while keeping local validation and an overridden tool project-owned."""
        project = checkout.project_root
        (project / _CONFIG).write_text(
            '[agents_md]\nshared = ["behavior/introducing_changes.md"]\n'
            'fragments = [".harness/agents.md.d/behavior/introducing_changes.md", '
            '".harness/agents.md.d/behavior/depmesh_validation.md", '
            '".harness/agents.md.d/cli_tools/depmesh.md"]\n',
            encoding="utf-8",
        )
        catalog = checkout.harness_root / "catalog/agents.md.d"
        target = project / ".harness/agents.md.d"
        shared = catalog / "behavior/introducing_changes.md"
        installed = target / "behavior/introducing_changes.md"
        validation = target / "behavior/depmesh_validation.md"
        unselected = catalog / "cli_tools/depmesh.md"
        local = target / "cli_tools/depmesh.md"
        for path, content in (
            (shared, b"Shared"),
            (validation, b"Validation"),
            (unselected, b"Default tool"),
            (local, b"Project tool"),
        ):
            path.parent.mkdir(parents=True)
            path.write_bytes(content)
        sync_catalog(checkout, CopyDirection.INSTALL, (), {})
        record_lock(checkout)

        recorded = recorded_sources(checkout)

        assert recorded[shared] == recorded[installed]
        assert validation in recorded
        assert local in recorded
        assert unselected not in recorded
        assert local.read_bytes() == b"Project tool"
        (catalog / "behavior/new.md").write_bytes(b"New catalog entry")
        _assert_matching_lock(checkout)
        installed.write_bytes(b"Shared edit")
        validation.write_bytes(b"Validation edit")
        local.write_bytes(b"Local edit")
        sync_catalog(checkout, CopyDirection.RETURN, (), recorded)

        assert shared.read_bytes() == b"Shared edit"
        assert not (catalog / "behavior/depmesh_validation.md").exists()
        assert validation.read_bytes() == b"Validation edit"
        assert unselected.read_bytes() == b"Default tool"
        assert local.read_bytes() == b"Local edit"

    def test_missing_lock(self, checkout: Checkout) -> None:
        """Start with no baselines before the first lock recording."""
        assert recorded_sources(checkout) == {}

    def test_pairs_by_absolute_paths(self, checkout: Checkout) -> None:
        """Expose file hashes under the paths used by catalog operations."""
        record_lock(checkout)

        recorded = recorded_sources(checkout)

        digest = Sha256Digest(hashlib.sha256(b"Shared content\n").hexdigest())
        assert recorded[checkout.project_root / _CATALOG_SPEC] == digest
        assert recorded[checkout.project_root / _SHARED_SPEC] == digest


class TestCollectSources:
    """Verify which paths and contents the lock covers."""

    def test_includes_only_agent_task_sources(self, checkout: Checkout, tmp_path: Path) -> None:
        """Track both permission groups without adding unrelated task files."""
        tasks = [
            {"name": "check", "description": "Check", "source": "check.toml", "tags": ["agent"]},
            {"name": "load", "description": "Load", "source": "load.toml", "tags": ["ci", "agent-ask"]},
            {"name": "ci", "description": "Build", "source": "ci.toml", "tags": ["ci"]},
            {"name": "plain", "description": "Plain", "source": "plain.toml", "tags": []},
        ]
        for source in ("check.toml", "load.toml", "ci.toml", "plain.toml"):
            (checkout.project_root / source).write_text("# Task source\n", encoding="utf-8")
        payload = shlex.quote(json.dumps(tasks))
        (tmp_path / "mise").write_text(f"#!/bin/sh\nprintf '%s\\n' {payload}\n", encoding="utf-8")

        inventory = collect_sources(checkout)

        assert ProjectPath("check.toml") in inventory.files
        assert ProjectPath("load.toml") in inventory.files
        assert ProjectPath("ci.toml") not in inventory.files
        assert ProjectPath("plain.toml") not in inventory.files

    def test_hashes_catalog_source_and_installed_copy(self, checkout: Checkout) -> None:
        """Track both sides of each installed file."""
        inventory = collect_sources(checkout)
        expected = Sha256Digest(hashlib.sha256(b"Shared content\n").hexdigest())

        assert inventory.files[_CATALOG_SPEC] == expected
        assert inventory.files[_SHARED_SPEC] == expected
        assert inventory.catalog_drift is None

    @pytest.mark.parametrize("root", ["instructions", "alias"])
    def test_missing_selected_fragment_still_referenced_by_generator(self, checkout: Checkout, root: str) -> None:
        """Report a missing fragment without trying to hash it again as an AGENTS.md input."""
        (checkout.project_root / ".harness/agents.md.d").rename(checkout.project_root / "instructions")
        (checkout.project_root / "alias").symlink_to("instructions", target_is_directory=True)
        (checkout.project_root / _CONFIG).write_text(
            f'[agents_md]\nroot = "{root}"\nshared = ["intro.md"]\nfragments = ["{root}/intro.md"]\n',
            encoding="utf-8",
        )
        source = checkout.harness_root / "catalog/agents.md.d/intro.md"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"Intro")

        inventory = collect_sources(checkout)

        assert inventory.catalog_drift is not None
        assert "instructions/intro.md" in inventory.catalog_drift
        assert ProjectPath("instructions/intro.md") not in inventory.files
        assert ProjectPath("alias/intro.md") not in inventory.files
        assert ProjectPath("vendor/catalog/agents.md.d/intro.md") in inventory.files

    def test_preserves_preset_error_when_copies_match(self, checkout: Checkout) -> None:
        """A parsing failure alone does not imply a difference between the two files."""
        _add_shared_preset(checkout)
        for path in (_PRESET, _CATALOG_PRESET):
            (checkout.project_root / path).write_text("name = [\n", encoding="utf-8")

        with pytest.raises(ValueError, match="Could not load .*preset"):
            collect_sources(checkout)

    def test_keeps_checkout_relative_reference_for_external_file(self, checkout: Checkout) -> None:
        """Hash a worker input that lives next to the target checkout."""
        project = checkout.project_root
        outside = project.parent / "outside.md"
        outside.write_text("External instructions\n", encoding="utf-8")
        _add_worker(project, "../outside.md")

        inventory = collect_sources(checkout)

        expected = Sha256Digest(hashlib.sha256(outside.read_bytes()).hexdigest())
        assert inventory.files[ProjectPath("../outside.md")] == expected

    def test_resolves_parent_component_after_directory_symlink(self, checkout: Checkout) -> None:
        """Hash the filesystem target reached through the symlink."""
        project = checkout.project_root
        (project / "real/deeper").mkdir(parents=True)
        target = project / "real/instructions.md"
        target.write_text("Resolved worker input\n", encoding="utf-8")
        (project / "instructions.md").write_text("Different content\n", encoding="utf-8")
        (project / "linked").symlink_to("real/deeper", target_is_directory=True)
        _add_worker(project, "linked/../instructions.md")

        inventory = collect_sources(checkout)

        expected = Sha256Digest(hashlib.sha256(target.read_bytes()).hexdigest())
        assert inventory.files[ProjectPath("real/instructions.md")] == expected
        assert ProjectPath("instructions.md") not in inventory.files


class TestCheckLock:
    """Verify how the lock comparison describes the checkout."""

    def test_reports_both_paths_and_preset_parse_failure(self, invalid_preset: Checkout) -> None:
        """Preserve the drift diagnostic when the edited preset is invalid TOML."""
        lock_path = invalid_preset.project_root / _LOCK
        previous = lock_path.read_bytes()

        with pytest.raises(CatalogDriftError) as error:
            check_lock(invalid_preset)

        _assert_invalid_preset_diagnostic(error.value)
        assert lock_path.read_bytes() == previous

    def test_reports_missing_catalog_file_in_selected_directory(
        self, checkout: Checkout, deleted_source: Path
    ) -> None:
        """Report a deleted source even after it disappears from the current catalog listing."""
        comparison = check_lock(checkout)

        assert comparison.catalog_drift is not None
        assert "vendor/catalog/skills/session/guide.md" in comparison.catalog_drift
        assert ".agents/skills/session/guide.md" in comparison.catalog_drift
        assert comparison.removed == (ProjectPath("vendor/catalog/skills/session/guide.md"),)
        assert not deleted_source.exists()

    def test_reports_pair_and_inventory_changes_together(self, mixed_changes: Checkout) -> None:
        """One missing preset must not mask a changed copy or other inventory changes."""
        comparison = check_lock(mixed_changes)

        assert comparison.catalog_drift is not None
        for path in (_SHARED_SPEC, _CATALOG_SPEC, _PRESET, _CATALOG_PRESET):
            assert path in comparison.catalog_drift.split()
        assert comparison.added == (ProjectPath("specs/new.md"),)
        assert comparison.removed == (ProjectPath("specs/old.md"), _PRESET)
        assert comparison.changed == (_SHARED_SPEC,)

    @pytest.mark.parametrize(
        ("direction", "edited"),
        [(CopyDirection.INSTALL, _CATALOG_SPEC), (CopyDirection.RETURN, _SHARED_SPEC)],
    )
    def test_synchronization_keeps_the_recorded_baseline(
        self, checkout: Checkout, direction: CopyDirection, edited: ProjectPath
    ) -> None:
        """Synchronized edits still change the recorded inventory until explicitly recorded."""
        record_lock(checkout)
        lock_path = checkout.project_root / _LOCK
        previous = lock_path.read_bytes()
        (checkout.project_root / edited).write_bytes(b"Updated")

        sync_catalog(checkout, direction, (Path("specs"),), recorded_sources(checkout))

        comparison = check_lock(checkout)
        assert comparison.catalog_drift is None
        assert comparison.changed == (_SHARED_SPEC, _CATALOG_SPEC)
        assert lock_path.read_bytes() == previous

    def test_matches_recorded_sources(self, checkout: Checkout) -> None:
        """Report an empty difference against the current lock."""
        count = record_lock(checkout)

        comparison = check_lock(checkout)

        assert comparison.source_count == count
        assert comparison.catalog_drift is None
        assert not comparison.added
        assert not comparison.removed
        assert not comparison.changed

    def test_reports_added_source(self, checkout: Checkout) -> None:
        """Report an additional local specification by its project path."""
        record_lock(checkout)
        (checkout.project_root / "specs/local.md").write_text("Local spec\n", encoding="utf-8")

        assert check_lock(checkout).added == (ProjectPath("specs/local.md"),)

    def test_reports_removed_source(self, checkout: Checkout) -> None:
        """Report a removed local specification."""
        spec = checkout.project_root / "specs/local.md"
        spec.write_text("Local spec\n", encoding="utf-8")
        record_lock(checkout)
        spec.unlink()

        assert check_lock(checkout).removed == (ProjectPath("specs/local.md"),)

    def test_reports_changed_source(self, checkout: Checkout) -> None:
        """Report a changed project configuration."""
        record_lock(checkout)
        config = checkout.project_root / _CONFIG
        config.write_bytes(config.read_bytes() + b"\n")

        assert check_lock(checkout).changed == (_CONFIG,)

    def test_compares_recorded_external_source(self, checkout: Checkout) -> None:
        """Preserve an external input's relative name in the recorded lock and compare its contents."""
        project = checkout.project_root
        outside = project.parent / "outside.md"
        outside.write_text("External instructions\n", encoding="utf-8")
        _add_worker(project, "../outside.md")
        count = record_lock(checkout)
        reference = ProjectPath("../outside.md")
        expected = Sha256Digest(hashlib.sha256(outside.read_bytes()).hexdigest())

        assert read_lock(project / _LOCK).files[reference] == expected

        outside.write_text("Edited external instructions\n", encoding="utf-8")
        comparison = check_lock(checkout)

        assert comparison.source_count == count
        assert comparison.changed == (reference,)
        assert not comparison.added
        assert not comparison.removed


class TestRecordLock:
    """Verify repeatability and protection against catalog drift."""

    def test_rejects_damaged_lock_without_replacing_it(self, checkout: Checkout) -> None:
        """Preserve an existing lock with an invalid file hash."""
        lock_path = checkout.project_root / _LOCK
        write_lock(lock_path, HarnessLock(files={_SHARED_SPEC: Sha256Digest("invalid")}))
        previous = lock_path.read_bytes()

        with pytest.raises(ValueError, match="Invalid file hashes"):
            record_lock(checkout)

        assert lock_path.read_bytes() == previous

    def test_rejects_an_invalid_edited_preset(self, invalid_preset: Checkout) -> None:
        """Keep the original lock and identify both paths and the failed preset load."""
        lock_path = invalid_preset.project_root / _LOCK
        previous = lock_path.read_bytes()

        with pytest.raises(CatalogDriftError) as error:
            record_lock(invalid_preset)

        _assert_invalid_preset_diagnostic(error.value)
        assert lock_path.read_bytes() == previous

    def test_refuses_initial_lock_when_both_selected_paths_are_missing(self, checkout: Checkout) -> None:
        """Do not establish an incomplete baseline on first use."""
        project = checkout.project_root
        (project / _SHARED_SPEC).unlink()
        (project / _CATALOG_SPEC).unlink()

        with pytest.raises(CatalogDriftError, match="Missing both"):
            record_lock(checkout)

        assert not (project / _LOCK).exists()

    def test_retires_deselected_pair_and_keeps_index_input(self, checkout: Checkout) -> None:
        """The local specification remains indexed after its catalog selection is removed."""
        record_lock(checkout)
        project = checkout.project_root
        (project / _CONFIG).write_text("[agents_md]\nfragments = []\n", encoding="utf-8")

        record_lock(checkout)

        recorded = read_lock(project / _LOCK)
        assert _CATALOG_SPEC not in recorded.files
        assert _SHARED_SPEC in recorded.files
        (project / _SHARED_SPEC).write_bytes(b"Project only")
        comparison = check_lock(checkout)
        assert comparison.catalog_drift is None
        assert comparison.changed == (_SHARED_SPEC,)

    def test_rejects_multiple_invalid_pairs_without_replacing_lock(self, mixed_changes: Checkout) -> None:
        """Report a missing preset and an edited copy together before writing anything."""
        lock_path = mixed_changes.project_root / _LOCK
        previous = lock_path.read_bytes()

        with pytest.raises(CatalogDriftError) as error:
            record_lock(mixed_changes)

        for path in (_SHARED_SPEC, _CATALOG_SPEC, _PRESET, _CATALOG_PRESET):
            assert path in str(error.value).split()
        assert lock_path.read_bytes() == previous

    def test_retains_lock_after_shared_file_disappears(self, checkout: Checkout, deleted_source: Path) -> None:
        """Protect the lock from dropping a pair whose installed file remains selected."""
        lock_path = checkout.project_root / _LOCK
        original_lock = lock_path.read_bytes()

        with pytest.raises(CatalogDriftError, match=r"guide\.md"):
            record_lock(checkout)

        assert not deleted_source.exists()
        assert lock_path.read_bytes() == original_lock

    def test_accepts_deletion_after_removing_the_copy(self, checkout: Checkout, deleted_source: Path) -> None:
        """Retire the pair when neither side remains in the selected directory."""
        installed = checkout.project_root / ".agents/skills/session/guide.md"
        installed.unlink()

        record_lock(checkout)

        recorded = recorded_sources(checkout)
        assert deleted_source not in recorded
        assert installed not in recorded
        _assert_matching_lock(checkout)

    def test_keeps_a_deselected_copy_project_owned(self, checkout: Checkout, deleted_source: Path) -> None:
        """A project can keep a local copy by dropping the shared selection."""
        config = checkout.project_root / _CONFIG
        config.write_text(_ORIGINAL_CONFIG, encoding="utf-8")
        installed = checkout.project_root / ".agents/skills/session/guide.md"

        record_lock(checkout)
        sync_catalog(checkout, CopyDirection.RETURN, (), recorded_sources(checkout))

        assert not deleted_source.exists()
        assert installed.read_bytes() == b"Shared guide"
        _assert_matching_lock(checkout)

    def test_records_the_restored_copy(self, checkout: Checkout, deleted_source: Path) -> None:
        """Only explicit recording advances the baseline after restoring a local edit."""
        installed = checkout.project_root / ".agents/skills/session/guide.md"
        installed.write_bytes(b"Updated guide")
        lock_path = checkout.project_root / _LOCK
        previous = lock_path.read_bytes()

        restore_deleted(checkout, (Path("skills/session/guide.md"),), recorded_sources(checkout))

        assert deleted_source.read_bytes() == b"Updated guide"
        assert lock_path.read_bytes() == previous
        record_lock(checkout)
        recorded = recorded_sources(checkout)
        digest = Sha256Digest(hashlib.sha256(b"Updated guide").hexdigest())
        assert recorded[deleted_source] == recorded[installed] == digest
        _assert_matching_lock(checkout)

    def test_repeated_record_keeps_same_bytes(self, checkout: Checkout) -> None:
        """Record the same manifest for the same sources."""
        lock_path = checkout.project_root / _LOCK
        count = record_lock(checkout)
        original_lock = lock_path.read_bytes()

        assert record_lock(checkout) == count
        assert lock_path.read_bytes() == original_lock

    def test_rejects_drift_without_replacing_lock(self, checkout: Checkout) -> None:
        """Keep the previous manifest after a local edit to an installed copy."""
        lock_path = checkout.project_root / _LOCK
        record_lock(checkout)
        original_lock = lock_path.read_bytes()
        (checkout.project_root / _SHARED_SPEC).write_text("Local edit\n", encoding="utf-8")

        with pytest.raises(CatalogDriftError, match=r"specs/reused\.md differs from vendor/catalog/specs/reused\.md"):
            record_lock(checkout)

        assert lock_path.read_bytes() == original_lock


def _assert_matching_lock(checkout: Checkout) -> None:
    comparison = check_lock(checkout)
    assert comparison.catalog_drift is None
    assert not comparison.added
    assert not comparison.removed
    assert not comparison.changed


def _add_worker(project: Path, fragment: str) -> None:
    config = project / _CONFIG
    entry = f'\n[[workers.role]]\nname = "worker"\ndescription = "Worker"\nfragments = ["{fragment}"]\n'
    config.write_text(config.read_text(encoding="utf-8") + entry, encoding="utf-8")
