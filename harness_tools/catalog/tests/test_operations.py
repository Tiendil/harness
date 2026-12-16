"""Tests for expanding catalog selections and copying individual files."""

import hashlib
from pathlib import Path

import pytest

from harness_tools.catalog.entities import CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import InvalidCatalogMappingError
from harness_tools.catalog.operations import _directory_files, _validate_path, copy_pair, is_paired, selection_files
from harness_tools.domain import Sha256Digest
from harness_tools.project import CatalogPath

_DIGEST = Sha256Digest(hashlib.sha256(b"Original").hexdigest())
_SOURCE = Path("/catalog/shared")
_TARGET = Path("/installed/shared")


@pytest.fixture(name="selection")
def _selection(tmp_path: Path) -> CatalogCollectionMapping:
    source = tmp_path / "catalog"
    destination = tmp_path / "installed"
    (source / "selected").mkdir(parents=True)
    (destination / "selected").mkdir(parents=True)
    return CatalogCollectionMapping(
        source_directory=source,
        installed_directory=destination,
        names=(CatalogPath("selected"),),
    )


class TestIsPaired:  # pylint: disable=too-few-public-methods
    """Verify that both recorded paths share one digest."""

    @pytest.mark.parametrize(
        ("recorded", "expected"),
        [
            ({_SOURCE: _DIGEST, _TARGET: _DIGEST}, True),
            ({}, False),
            ({_SOURCE: _DIGEST}, False),
            ({_TARGET: _DIGEST}, False),
            ({_SOURCE: _DIGEST, _TARGET: Sha256Digest(hashlib.sha256(b"Other").hexdigest())}, False),
        ],
    )
    def test_requires_matching_recorded_hashes(self, recorded: dict[Path, Sha256Digest], expected: bool) -> None:
        """A project-only input or differing hashes cannot establish a shared baseline."""
        assert is_paired(CatalogFileMapping(_SOURCE, _TARGET), recorded) == expected


class TestDirectoryFiles:
    """Verify which files a selected directory contributes to the mapping."""

    def test_yields_existing_catalog_file_once_with_a_baseline(self, selection: CatalogCollectionMapping) -> None:
        """A recorded file still present in the catalog belongs to the directory once."""
        directory = CatalogFileMapping(
            selection.source_directory / "selected", selection.installed_directory / "selected"
        )
        pair = CatalogFileMapping(directory.source / "file", directory.installed / "file")
        pair.source.write_bytes(b"Original")
        pair.installed.write_bytes(b"Original")

        assert tuple(_directory_files(directory, {pair.source: _DIGEST, pair.installed: _DIGEST})) == (pair,)

    def test_retains_only_previously_synchronized_target_files(self, selection: CatalogCollectionMapping) -> None:
        """Only matching recorded digests identify shared files removed from the catalog."""
        source = selection.source_directory / "selected"
        installed = selection.installed_directory / "selected"
        (installed / "shared").write_bytes(b"Changed")
        (installed / "local").write_bytes(b"Local")
        recorded = {
            source / "shared": _DIGEST,
            installed / "shared": _DIGEST,
            installed / "local": _DIGEST,
            source / "gone": _DIGEST,
            installed / "gone": _DIGEST,
        }

        assert tuple(_directory_files(CatalogFileMapping(source, installed), recorded)) == (
            CatalogFileMapping(source / "shared", installed / "shared"),
        )


class TestValidatePath:
    """Verify resolved path containment."""

    def test_allows_a_link_within_the_root(self, tmp_path: Path) -> None:
        """A link may resolve to another location in the same root."""
        (tmp_path / "folder").mkdir()
        (tmp_path / "alias").symlink_to("folder", target_is_directory=True)

        _validate_path(tmp_path / "alias/file", tmp_path)

    def test_rejects_parent_symlink(self, tmp_path: Path) -> None:
        """Reject a path whose parent redirects to an unrelated directory."""
        root = tmp_path / "root"
        root.mkdir()
        (root / "link").symlink_to(tmp_path, target_is_directory=True)

        with pytest.raises(InvalidCatalogMappingError):
            _validate_path(root / "link/file", root)


class TestSelectionFiles:
    """Verify that paths are checked during selection expansion."""

    def test_empty_directory_has_no_pairs(self, selection: CatalogCollectionMapping) -> None:
        """An empty catalog directory leaves a local file unselected."""
        (selection.installed_directory / "selected/local").write_bytes(b"Local")

        assert not tuple(selection_files(selection, {}))

    @pytest.mark.parametrize("linked_side", ["catalog", "installed"])
    def test_rejects_file_outside_its_root(
        self, selection: CatalogCollectionMapping, tmp_path: Path, linked_side: str
    ) -> None:
        """Validate each nested file in a directory selection."""
        outside = tmp_path / "outside.md"
        outside.write_bytes(b"Unrelated")
        if linked_side == "installed":
            (selection.source_directory / "selected/linked.md").write_bytes(b"Shared")
        (tmp_path / linked_side / "selected/linked.md").symlink_to(outside)

        with pytest.raises(InvalidCatalogMappingError):
            tuple(selection_files(selection, {}))


class TestCopyPair:
    """Verify copy direction and creation of parent directories."""

    def test_installs_catalog_file(self, tmp_path: Path) -> None:
        """Copy the selected file under its mapped installed root."""
        pair = CatalogFileMapping(tmp_path / "file", tmp_path / "nested/file")
        pair.source.write_bytes(b"Mapped content")

        copy_pair(pair, CopyDirection.INSTALL)

        assert pair.installed.read_bytes() == b"Mapped content"

    def test_preserves_target_only_file_during_installation(self, tmp_path: Path) -> None:
        """Skip an unpaired file whose catalog source has yet to be published."""
        pair = CatalogFileMapping(tmp_path / "nested/file", tmp_path / "file")
        pair.installed.write_bytes(b"Project only")

        copy_pair(pair, CopyDirection.INSTALL)

        assert pair.installed.read_bytes() == b"Project only"
        assert not pair.source.exists()

    def test_returns_installed_file(self, tmp_path: Path) -> None:
        """Create the catalog file in a missing directory on return."""
        pair = CatalogFileMapping(tmp_path / "nested/file", tmp_path / "file")
        pair.installed.write_bytes(b"New entry")

        copy_pair(pair, CopyDirection.RETURN)

        assert pair.source.read_bytes() == b"New entry"
