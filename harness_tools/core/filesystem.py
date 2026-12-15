"""Reusable filesystem discovery, copying, and replacement operations."""

import os
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path


def find_files(directory: Path, pattern: str) -> tuple[Path, ...]:
    """Find matching files recursively, ordered by POSIX path."""
    return tuple(sorted((path for path in directory.rglob(pattern) if path.is_file()), key=Path.as_posix))


def write_bytes_atomically(path: Path, content: bytes) -> None:
    """Replace a file with complete content in its existing directory."""
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(content)
            output.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _ensure_directory(directory: Path) -> None:
    if directory.is_symlink() or directory.is_file():
        directory.unlink()
    directory.mkdir(exist_ok=True)


def _same_contents(source: Path, destination: Path) -> bool:
    if source.is_symlink():
        return destination.is_symlink() and os.readlink(source) == os.readlink(destination)
    if destination.is_symlink() or not destination.is_file():
        return False
    if source.stat().st_size != destination.stat().st_size:
        return False
    return source.read_bytes() == destination.read_bytes()


def copy_file(source: Path, destination: Path) -> None:
    """Copy one file or link into an existing directory, preserving unchanged files."""
    if _same_contents(source, destination):
        source_stat = source.lstat()
        destination_stat = destination.lstat()
        if (source_stat.st_mode, source_stat.st_mtime_ns) != (destination_stat.st_mode, destination_stat.st_mtime_ns):
            shutil.copystat(source, destination, follow_symlinks=False)
        return

    with tempfile.TemporaryDirectory(dir=destination.parent) as directory:
        temporary = Path(directory) / destination.name
        shutil.copy2(source, temporary, follow_symlinks=False)
        if destination.is_dir() and not destination.is_symlink():
            destination.rmdir()
        temporary.replace(destination)


def _copy_path(source: Path, destination: Path) -> None:
    if source.is_symlink() or source.is_file():
        copy_file(source, destination)
        return
    if not source.is_dir():
        raise ValueError(f"Expected a file or directory: {source}")

    _ensure_directory(destination)
    for child in sorted(source.iterdir()):
        _copy_path(child, destination / child.name)
    shutil.copystat(source, destination)


def copy_paths(source_root: Path, destination_root: Path, paths: Iterable[Path]) -> None:  # noqa: CCR001
    """Copy selected relative paths between roots without pruning the destination.

    Merge directories, preserve metadata and symlinks, and leave unchanged files
    in place. Return without copying when both roots resolve to the same directory.
    """
    source, destination = source_root.resolve(), destination_root.resolve()
    if source == destination:
        return

    for relative in paths:
        if relative.is_absolute() or relative == Path(".") or ".." in relative.parts:
            raise ValueError(f"Expected a nonempty relative copy path without parent components: {relative}")

        source_path, destination_path = source / relative, destination / relative
        source_path.lstat()
        source_is_directory = source_path.is_dir() and not source_path.is_symlink()
        if source_is_directory and destination_path.is_relative_to(source_path.resolve()):
            raise ValueError(f"Cannot copy a directory into itself: {source_path}")

        destination.mkdir(parents=True, exist_ok=True)
        parent = destination
        for component in relative.parts[:-1]:
            parent /= component
            _ensure_directory(parent)
        _copy_path(source_path, destination_path)
