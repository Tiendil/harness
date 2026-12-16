"""Enumerate and copy catalog files."""

from collections.abc import Iterator, Mapping
from pathlib import Path

from harness_tools.catalog.entities import CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import InvalidCatalogMappingError
from harness_tools.core import copy_file, find_files
from harness_tools.domain import Sha256Digest


def is_paired(pair: CatalogFileMapping, recorded: Mapping[Path, Sha256Digest]) -> bool:
    """Check that the last lock recorded equal hashes for both paths."""
    return pair.source in recorded and recorded[pair.source] == recorded.get(pair.installed)


def _validate_path(path: Path, root: Path) -> None:
    if not path.resolve().is_relative_to(root):
        raise InvalidCatalogMappingError(f"{path} resolves outside {root}")


def _directory_files(
    directory: CatalogFileMapping, recorded: Mapping[Path, Sha256Digest]
) -> Iterator[CatalogFileMapping]:
    yield from (
        CatalogFileMapping(source, directory.installed / source.relative_to(directory.source))
        for source in find_files(directory.source, "*")
    )

    # A target-only file belongs to this directory selection only if the lock paired it.
    for source in recorded:
        if not source.is_relative_to(directory.source) or ".." in source.parts or source.exists():
            continue
        pair = CatalogFileMapping(source, directory.installed / source.relative_to(directory.source))
        if is_paired(pair, recorded) and pair.installed.is_file():
            yield pair


def selection_files(
    selection: CatalogCollectionMapping, recorded: Mapping[Path, Sha256Digest]
) -> Iterator[CatalogFileMapping]:
    """Expand selections from the catalog and the lock without scanning the target tree."""
    for name in selection.names:
        entry = CatalogFileMapping(selection.source_directory / name, selection.installed_directory / name)
        _validate_path(entry.source, selection.source_directory)
        _validate_path(entry.installed, selection.installed_directory)
        target_only_directory = not entry.source.exists() and entry.installed.is_dir()
        if not (entry.source.is_dir() or target_only_directory):
            yield entry
            continue
        for pair in _directory_files(entry, recorded):
            _validate_path(pair.source, selection.source_directory)
            _validate_path(pair.installed, selection.installed_directory)
            yield pair


def copy_pair(pair: CatalogFileMapping, direction: CopyDirection) -> None:
    """Copy one selected file in the requested direction."""
    source, destination = pair.source, pair.installed
    if direction == CopyDirection.RETURN:
        source, destination = destination, source
    if source.is_file():
        destination.parent.mkdir(parents=True, exist_ok=True)
        copy_file(source.resolve(), destination)
