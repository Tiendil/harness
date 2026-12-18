"""Tests for expanding catalog selections and copying individual files."""

import hashlib
from pathlib import Path

import pytest

from harness_tools.catalog.entities import CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import InvalidCatalogMappingError
from harness_tools.catalog.operations import _skill_files, _validate_path, copy_pair, is_paired, selection_files
from harness_tools.domain import Sha256Digest
from harness_tools.project import CatalogPath

_DIGEST = Sha256Digest(hashlib.sha256(b"Original").hexdigest())
_SOURCE = Path("/catalog/shared")
_TARGET = Path("/installed/shared")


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


class TestSkillFiles:
    """Verify which files a selected skill contributes to the mapping."""

    def test_includes_files_from_both_directories_once(self, tmp_path: Path) -> None:
        """Include new resources from either checkout and pair the shared file once."""
        source = tmp_path / "catalog"
        installed = tmp_path / "installed"
        for root in (source, installed):
            root.mkdir()
            (root / "SKILL.md").write_bytes(b"Skill")
        (source / "guide.md").write_bytes(b"Guide")
        (installed / "assets").mkdir()
        (installed / "assets/template.txt").write_bytes(b"Template")

        pairs = tuple(_skill_files(CatalogFileMapping(source, installed)))

        names = ("SKILL.md", "guide.md", "assets/template.txt")
        assert len(pairs) == len(names)
        assert set(pairs) == {CatalogFileMapping(source / name, installed / name) for name in names}

    @pytest.mark.parametrize("side", ["catalog", "installed"])
    def test_includes_a_skill_in_only_one_checkout(self, tmp_path: Path, side: str) -> None:
        """Allow installation or return when the other directory is absent."""
        directory = CatalogFileMapping(tmp_path / "catalog", tmp_path / "installed")
        (tmp_path / side).mkdir()
        (tmp_path / side / "SKILL.md").write_bytes(b"Skill")

        assert tuple(_skill_files(directory)) == (
            CatalogFileMapping(directory.source / "SKILL.md", directory.installed / "SKILL.md"),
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

    def test_rejects_an_external_link_in_a_new_local_skill(self, tmp_path: Path) -> None:
        """A resource discovered only on the target side must stay inside the installation root."""
        installed = tmp_path / "custom"
        selection = CatalogCollectionMapping(tmp_path / "catalog/skills", installed, (CatalogPath("session"),))
        (installed / "session/assets").mkdir(parents=True)
        (installed / "session/SKILL.md").write_bytes(b"Skill")
        outside = tmp_path / "outside.txt"
        outside.write_bytes(b"Unrelated")
        (installed / "session/assets/link.txt").symlink_to(outside)

        with pytest.raises(InvalidCatalogMappingError):
            tuple(selection_files(selection))

    def test_maps_only_named_files_even_if_missing(self, tmp_path: Path) -> None:
        """Map explicit paths in selection order regardless of which copies exist."""
        source = tmp_path / "specs"
        installed = tmp_path / "installed"
        for root in (source, installed):
            root.mkdir()
            (root / "other.md").write_bytes(b"Unselected")
        (source / "source.md").write_bytes(b"Catalog")
        (installed / "new.md").write_bytes(b"New")
        names = (CatalogPath("source.md"), CatalogPath("missing.md"), CatalogPath("new.md"))
        selection = CatalogCollectionMapping(source, installed, names)

        assert tuple(selection_files(selection)) == tuple(
            CatalogFileMapping(source / name, installed / name) for name in names
        )

    @pytest.mark.parametrize("linked_side", ["catalog", "installed"])
    def test_rejects_file_outside_its_root(self, tmp_path: Path, linked_side: str) -> None:
        """Validate both paths of an explicitly selected file."""
        selection = CatalogCollectionMapping(tmp_path / "catalog", tmp_path / "installed", (CatalogPath("linked.md"),))
        outside = tmp_path / "outside.md"
        outside.write_bytes(b"Unrelated")
        (tmp_path / linked_side).mkdir()
        (tmp_path / linked_side / "linked.md").symlink_to(outside)

        with pytest.raises(InvalidCatalogMappingError):
            tuple(selection_files(selection))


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
