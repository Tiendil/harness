"""Tests for copying catalog files and directories."""

from pathlib import Path

import pytest

from harness_tools.catalog.entities import CatalogCollectionMapping, CopyDirection
from harness_tools.catalog.operations import copy_selection
from harness_tools.project import CatalogPath

_SELECTED = "selected"


@pytest.fixture(name="selection")
def _selection(tmp_path: Path) -> CatalogCollectionMapping:
    source = tmp_path / "catalog"
    destination = tmp_path / "installed"
    source.mkdir()
    destination.mkdir()
    return CatalogCollectionMapping(
        source_directory=source,
        installed_directory=destination,
        names=(CatalogPath(_SELECTED),),
    )


class TestCopySelection:
    """Verify catalog mapping and copy direction."""

    def test_installs_only_mapped_entry(self, selection: CatalogCollectionMapping) -> None:
        """Copy the selected catalog file into its mapped installed root."""
        (selection.source_directory / _SELECTED).write_bytes(b"Mapped content")
        (selection.source_directory / "unselected").write_bytes(b"Unselected content")

        copy_selection(selection, CopyDirection.INSTALL)

        assert (selection.installed_directory / _SELECTED).read_bytes() == b"Mapped content"
        assert not (selection.installed_directory / "unselected").exists()

    def test_returns_new_files_in_selected_directory(self, selection: CatalogCollectionMapping) -> None:
        """Include newly added installed files when copying a directory back."""
        source = selection.source_directory / _SELECTED
        source.mkdir()
        (source / "existing.md").write_text("Shared entry\n", encoding="utf-8")
        copy_selection(selection, CopyDirection.INSTALL)
        destination = selection.installed_directory / _SELECTED
        (destination / "new").mkdir()
        (destination / "new/entry.md").write_text("New entry\n", encoding="utf-8")

        copy_selection(selection, CopyDirection.RETURN)

        assert (source / "new/entry.md").read_text(encoding="utf-8") == "New entry\n"
        assert (source / "existing.md").read_text(encoding="utf-8") == "Shared entry\n"
