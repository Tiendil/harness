"""Tests for shared filesystem operations."""

import os
import stat
from pathlib import Path

import pytest

from harness_tools.core import copy_file, copy_paths, find_files, write_bytes_atomically

_SELECTED = Path("selected")


@pytest.fixture(name="roots")
def _roots(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "source"
    destination = tmp_path / "destination"
    source.mkdir()
    destination.mkdir()
    return source, destination


class TestFindFiles:
    """Verify recursive file discovery with a caller-supplied pattern."""

    def test_matches_files_in_posix_path_order(self, tmp_path: Path) -> None:
        """Find nested matches without returning directories or other extensions."""
        directory = tmp_path / "folder.txt"
        directory.mkdir()
        nested = directory / "second.txt"
        nested.write_text("Second", encoding="utf-8")
        first = tmp_path / "first.txt"
        first.write_text("First", encoding="utf-8")
        (tmp_path / "other.md").write_text("Other", encoding="utf-8")

        assert find_files(tmp_path, "*.txt") == (first, nested)

    def test_matches_symlink_to_regular_file(self, tmp_path: Path) -> None:
        """Include a matching symbolic link when its target is a file."""
        target = tmp_path / "target.data"
        target.write_bytes(b"content")
        link = tmp_path / "link.txt"
        link.symlink_to(target)
        (tmp_path / "missing.txt").symlink_to(tmp_path / "missing")

        assert find_files(tmp_path, "*.txt") == (link,)

    def test_missing_root(self, tmp_path: Path) -> None:
        """Return no matches for an absent root."""
        assert not find_files(tmp_path / "missing", "*")


class TestCopyFile:
    """Verify copies to an individual destination."""

    def test_keeps_unchanged_destination(self, roots: tuple[Path, Path]) -> None:
        """Keep the original file when a second copy has identical contents."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        installed = destination_root / _SELECTED
        source.write_bytes(b"Shared")
        copy_file(source, installed)
        inode = installed.stat().st_ino

        copy_file(source, installed)

        assert installed.stat().st_ino == inode
        assert installed.read_bytes() == b"Shared"

    def test_replaces_only_the_named_file(self, roots: tuple[Path, Path]) -> None:
        """Use the destination name and preserve other files in the directory."""
        source_root, destination_root = roots
        source = source_root / "source"
        source.write_bytes(b"Shared")
        installed = destination_root / "installed"
        installed.write_bytes(b"Previous")
        local = destination_root / "local"
        local.write_bytes(b"Project only")

        copy_file(source, installed)

        assert installed.read_bytes() == b"Shared"
        assert local.read_bytes() == b"Project only"
        assert not (destination_root / source.name).exists()


class TestCopyPaths:
    """Verify filesystem copies preserve selected content and unrelated files."""

    def test_merges_nested_directories_and_copies_empty_directories(self, roots: tuple[Path, Path]) -> None:
        """Merge a directory with the destination tree, keeping unrelated files."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        (source / "nested").mkdir(parents=True)
        (source / "empty").mkdir()
        (source / "nested/entry.md").write_text("Shared entry\n", encoding="utf-8")
        destination = destination_root / _SELECTED
        destination.mkdir()
        (destination / "local.md").write_text("Installed only\n", encoding="utf-8")
        unrelated = destination_root / "unselected.md"
        unrelated.write_text("Unrelated\n", encoding="utf-8")

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert (destination / "nested/entry.md").read_text(encoding="utf-8") == "Shared entry\n"
        assert (destination / "empty").is_dir()
        assert (destination / "local.md").read_text(encoding="utf-8") == "Installed only\n"
        assert unrelated.read_text(encoding="utf-8") == "Unrelated\n"

    def test_repeated_copy_preserves_regular_file_inode(self, roots: tuple[Path, Path]) -> None:
        """Keep an unchanged destination file and its identity."""
        source_root, destination_root = roots
        (source_root / _SELECTED).write_bytes(b"Shared content\n")
        copy_paths(source_root, destination_root, (_SELECTED,))
        destination = destination_root / _SELECTED
        inode = destination.stat().st_ino

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert destination.stat().st_ino == inode
        assert destination.read_bytes() == b"Shared content\n"

    def test_copies_changed_contents_with_equal_size_and_mtime(self, roots: tuple[Path, Path]) -> None:
        """Detect content edits even when metadata alone would not detect them."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        source.write_bytes(b"old")
        copy_paths(source_root, destination_root, (_SELECTED,))
        destination = destination_root / _SELECTED
        destination_stat = destination.stat()
        source.write_bytes(b"new")
        os.utime(source, ns=(destination_stat.st_atime_ns, destination_stat.st_mtime_ns))

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert destination.read_bytes() == b"new"

    def test_preserves_source_file_mode(self, roots: tuple[Path, Path]) -> None:
        """Keep the permissions of the source file when copying it."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        source.write_bytes(b"content")
        source.chmod(0o640)

        copy_paths(source_root, destination_root, (_SELECTED,))

        destination = destination_root / _SELECTED
        assert stat.S_IMODE(destination.stat().st_mode) == 0o640

    def test_updates_file_mode_even_when_contents_match(self, roots: tuple[Path, Path]) -> None:
        """Apply a permission change without requiring a content edit."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        source.write_bytes(b"content")
        source.chmod(0o600)
        copy_paths(source_root, destination_root, (_SELECTED,))
        source.chmod(0o640)

        copy_paths(source_root, destination_root, (_SELECTED,))

        destination = destination_root / _SELECTED
        assert stat.S_IMODE(destination.stat().st_mode) == 0o640
        assert destination.read_bytes() == b"content"

    def test_resolving_both_roots_to_same_directory_is_noop(self, roots: tuple[Path, Path], tmp_path: Path) -> None:
        """Leave the tree intact when a root alias refers to the source itself."""
        source_root, _ = roots
        source = source_root / _SELECTED
        source.write_bytes(b"content")
        inode = source.stat().st_ino
        alias = tmp_path / "alias"
        alias.symlink_to(source_root, target_is_directory=True)
        copy_paths(source_root, alias, (_SELECTED,))

        assert alias.is_symlink()
        assert source.stat().st_ino == inode
        assert source.read_bytes() == b"content"

    @pytest.mark.parametrize("target_kind", ["file", "directory", "missing"])
    def test_repeated_copy_preserves_source_symlink(self, roots: tuple[Path, Path], target_kind: str) -> None:
        """Keep the link target and destination link inode across repeated copies."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        referent = source_root / "referent"
        if target_kind == "file":
            referent.write_bytes(b"unselected content")
        elif target_kind == "directory":
            referent.mkdir()
        source.symlink_to("referent", target_is_directory=target_kind == "directory")
        copy_paths(source_root, destination_root, (_SELECTED,))
        destination = destination_root / _SELECTED
        inode = destination.lstat().st_ino

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert destination.is_symlink()
        assert destination.readlink() == Path("referent")
        assert destination.lstat().st_ino == inode
        assert not (destination_root / "referent").exists()

    def test_replaces_destination_file_symlink(self, roots: tuple[Path, Path], tmp_path: Path) -> None:
        """Replace a link without writing into its external referent."""
        source_root, destination_root = roots
        (source_root / _SELECTED).write_bytes(b"shared")
        external = tmp_path / "external.md"
        external.write_bytes(b"external")
        destination = destination_root / _SELECTED
        destination.symlink_to(external)

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert not destination.is_symlink()
        assert destination.read_bytes() == b"shared"
        assert external.read_bytes() == b"external"

    def test_replaces_symlink_in_destination_parent(self, roots: tuple[Path, Path], tmp_path: Path) -> None:
        """Keep a nested file copy within the destination directory."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        source.mkdir()
        (source / "entry.md").write_bytes(b"shared entry")
        external = tmp_path / "external"
        external.mkdir()
        (external / "entry.md").write_bytes(b"external entry")
        destination = destination_root / _SELECTED
        destination.symlink_to(external, target_is_directory=True)
        copy_paths(source_root, destination_root, (Path("selected/entry.md"),))

        assert destination.is_dir()
        assert not destination.is_symlink()
        assert (destination / "entry.md").read_bytes() == b"shared entry"
        assert (external / "entry.md").read_bytes() == b"external entry"

    def test_missing_source_leaves_existing_destination_intact(self, roots: tuple[Path, Path]) -> None:
        """Preserve existing destination content when the selected file is missing."""
        source_root, destination_root = roots
        destination = destination_root / _SELECTED
        destination.write_bytes(b"previous content")
        inode = destination.stat().st_ino

        with pytest.raises(FileNotFoundError):
            copy_paths(source_root, destination_root, (_SELECTED,))

        assert destination.read_bytes() == b"previous content"
        assert destination.stat().st_ino == inode

    def test_rejects_copying_directory_into_its_own_descendant(self, roots: tuple[Path, Path]) -> None:
        """Reject recursive self-copy before making the destination directory."""
        source_root, _ = roots
        source = source_root / _SELECTED
        source.mkdir()
        (source / "entry.md").write_bytes(b"content")
        descendant = source / "descendant"

        with pytest.raises(ValueError, match="into itself"):
            copy_paths(source_root, descendant, (_SELECTED,))

        assert not descendant.exists()
        assert (source / "entry.md").read_bytes() == b"content"

    def test_accepts_iterable_of_selected_paths(self, roots: tuple[Path, Path]) -> None:
        """Consume a path iterator and create a missing destination root."""
        source_root, destination_root = roots
        for name in ("first", "second", "unselected"):
            (source_root / name).write_text(name, encoding="utf-8")
        destination = destination_root / "new"

        copy_paths(source_root, destination, (Path(name) for name in ("first", "second")))

        assert {path.name for path in destination.iterdir()} == {"first", "second"}

    @pytest.mark.parametrize("relative", [Path(), Path(".."), Path("../outside"), Path("nested/../selected")])
    def test_rejects_invalid_relative_entries(self, roots: tuple[Path, Path], relative: Path) -> None:
        """Reject an empty or parent-relative path before changing the destination."""
        source_root, destination_root = roots
        destination = destination_root / _SELECTED
        destination.write_bytes(b"previous")
        (source_root / _SELECTED).write_bytes(b"new")

        with pytest.raises(ValueError, match="relative copy path"):
            copy_paths(source_root, destination_root, (relative,))

        assert destination.read_bytes() == b"previous"
        assert list(destination_root.iterdir()) == [destination]

    def test_rejects_absolute_path(self, roots: tuple[Path, Path]) -> None:
        """Reject an absolute entry even when its file exists under the source root."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        source.write_bytes(b"content")

        with pytest.raises(ValueError, match="relative copy path"):
            copy_paths(source_root, destination_root, (source,))

        assert source.read_bytes() == b"content"
        assert not list(destination_root.iterdir())

    def test_replaces_empty_destination_directory_with_file(self, roots: tuple[Path, Path]) -> None:
        """Replace an empty conflicting directory with the selected file."""
        source_root, destination_root = roots
        (source_root / _SELECTED).write_bytes(b"new file")
        destination = destination_root / _SELECTED
        destination.mkdir()

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert destination.read_bytes() == b"new file"

    def test_preserves_nonempty_destination_directory_on_file_conflict(self, roots: tuple[Path, Path]) -> None:
        """Reject a file copy that would remove an unrelated directory entry."""
        source_root, destination_root = roots
        (source_root / _SELECTED).write_bytes(b"new file")
        destination = destination_root / _SELECTED
        destination.mkdir()
        (destination / "existing.md").write_bytes(b"existing content")

        with pytest.raises(OSError, match="Directory not empty"):
            copy_paths(source_root, destination_root, (_SELECTED,))

        assert (destination / "existing.md").read_bytes() == b"existing content"
        assert list(destination_root.iterdir()) == [destination]

    def test_replaces_destination_file_with_selected_directory(self, roots: tuple[Path, Path]) -> None:
        """Replace a conflicting regular file with the selected directory."""
        source_root, destination_root = roots
        source = source_root / _SELECTED
        source.mkdir()
        (source / "entry.md").write_bytes(b"content")
        destination = destination_root / _SELECTED
        destination.write_bytes(b"old file")

        copy_paths(source_root, destination_root, (_SELECTED,))

        assert (destination / "entry.md").read_bytes() == b"content"


class TestWriteBytesAtomically:
    """Verify the effects of successful and rejected replacements."""

    def test_replaces_existing_file(self, tmp_path: Path) -> None:
        """Replace the old content and remove the temporary file."""
        path = tmp_path / "output"
        write_bytes_atomically(path, b"old")
        write_bytes_atomically(path, b"new")

        assert path.read_bytes() == b"new"
        assert list(tmp_path.iterdir()) == [path]

    def test_cleans_up_if_destination_is_a_directory(self, tmp_path: Path) -> None:
        """Leave the directory intact after the replacement fails."""
        path = tmp_path / "output"
        path.mkdir()

        with pytest.raises(IsADirectoryError):
            write_bytes_atomically(path, b"new")

        assert path.is_dir()
        assert list(tmp_path.iterdir()) == [path]
