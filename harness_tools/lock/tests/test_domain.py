"""Tests for lock input discovery, recording, and comparison."""

import hashlib
import json
import os
import shlex
from pathlib import Path

import pytest

from harness_tools.domain import ProjectPath, Sha256Digest
from harness_tools.lock import check_lock, record_lock, recorded_sources
from harness_tools.lock.domain import build_lock
from harness_tools.lock.operations import read_lock
from harness_tools.project import Checkout

_SHARED_SPEC = ProjectPath("specs/reused.md")
_CATALOG_SPEC = ProjectPath("vendor/catalog/specs/reused.md")
_CONFIG = ProjectPath(".harness/config.toml")
_LOCK = ".harness/version.lock"


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Checkout:
    project = tmp_path / "project"
    harness = project / "vendor"
    targets = (
        (
            project / _CONFIG,
            '[agents_md]\nfragments = []\n[specifications]\nspecs = ["reused.md"]\n',
        ),
        (project / _SHARED_SPEC, "Shared content\n"),
        (harness / "catalog/specs/reused.md", "Shared content\n"),
        (harness / ".harness/AGENTS.md.tera", "Instructions template\n"),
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
        path.write_bytes(b"Shared guide")
    record_lock(checkout)
    source.unlink()
    return source


class TestRecordedSources:
    """Verify which recorded paths are available for synchronization."""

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


class TestBuildLock:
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

        lock = build_lock(checkout)

        assert ProjectPath("check.toml") in lock.files
        assert ProjectPath("load.toml") in lock.files
        assert ProjectPath("ci.toml") not in lock.files
        assert ProjectPath("plain.toml") not in lock.files

    def test_hashes_catalog_source_and_installed_copy(self, checkout: Checkout) -> None:
        """Track both sides of each installed file."""
        lock = build_lock(checkout)
        expected = Sha256Digest(hashlib.sha256(b"Shared content\n").hexdigest())

        assert lock.files[_CATALOG_SPEC] == expected
        assert lock.files[_SHARED_SPEC] == expected

    def test_keeps_checkout_relative_reference_for_external_file(self, checkout: Checkout) -> None:
        """Hash a worker input that lives next to the target checkout."""
        project = checkout.project_root
        outside = project.parent / "outside.md"
        outside.write_text("External instructions\n", encoding="utf-8")
        _add_worker(project, "../outside.md")

        lock = build_lock(checkout)

        expected = Sha256Digest(hashlib.sha256(outside.read_bytes()).hexdigest())
        assert lock.files[ProjectPath("../outside.md")] == expected

    def test_resolves_parent_component_after_directory_symlink(self, checkout: Checkout) -> None:
        """Hash the filesystem target reached through the symlink."""
        project = checkout.project_root
        (project / "real/deeper").mkdir(parents=True)
        target = project / "real/instructions.md"
        target.write_text("Resolved worker input\n", encoding="utf-8")
        (project / "instructions.md").write_text("Different content\n", encoding="utf-8")
        (project / "linked").symlink_to("real/deeper", target_is_directory=True)
        _add_worker(project, "linked/../instructions.md")

        lock = build_lock(checkout)

        expected = Sha256Digest(hashlib.sha256(target.read_bytes()).hexdigest())
        assert lock.files[ProjectPath("real/instructions.md")] == expected
        assert ProjectPath("instructions.md") not in lock.files


class TestCheckLock:
    """Verify how the lock comparison describes the checkout."""

    def test_rejects_missing_catalog_file_in_selected_directory(
        self, checkout: Checkout, deleted_source: Path
    ) -> None:
        """Reject a missing file even after it disappears from the current catalog listing."""
        with pytest.raises((OSError, ValueError), match=r"guide\.md"):
            check_lock(checkout)

        assert not deleted_source.exists()

    def test_matches_recorded_sources(self, checkout: Checkout) -> None:
        """Report an empty difference against the current lock."""
        count = record_lock(checkout)

        comparison = check_lock(checkout)

        assert comparison.source_count == count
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

    def test_retains_lock_after_shared_file_disappears(self, checkout: Checkout, deleted_source: Path) -> None:
        """Protect the lock from dropping a pair whose installed file remains selected."""
        lock_path = checkout.project_root / _LOCK
        original_lock = lock_path.read_bytes()

        with pytest.raises((OSError, ValueError), match=r"guide\.md"):
            record_lock(checkout)

        assert not deleted_source.exists()
        assert lock_path.read_bytes() == original_lock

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

        with pytest.raises(ValueError, match=r"specs/reused\.md differs from vendor/catalog/specs/reused\.md"):
            record_lock(checkout)

        assert lock_path.read_bytes() == original_lock


def _add_worker(project: Path, fragment: str) -> None:
    config = project / _CONFIG
    entry = f'\n[[workers.role]]\nname = "worker"\ndescription = "Worker"\nfragments = ["{fragment}"]\n'
    config.write_text(config.read_text(encoding="utf-8") + entry, encoding="utf-8")
