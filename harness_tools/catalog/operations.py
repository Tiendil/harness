"""Enumerate and copy catalog files."""

from collections.abc import Iterator, Mapping
from pathlib import Path

from harness_tools.catalog.entities import CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import InvalidCatalogMappingError
from harness_tools.core import copy_file, find_files
from harness_tools.domain import AssetKind, Sha256Digest


def is_paired(pair: CatalogFileMapping, recorded: Mapping[Path, Sha256Digest]) -> bool:
    """Check that the last lock recorded equal hashes for both paths."""
    return pair.source in recorded and recorded[pair.source] == recorded.get(pair.installed)


def _validate_path(path: Path, root: Path) -> None:
    if not path.resolve().is_relative_to(root):
        raise InvalidCatalogMappingError(f"{path} resolves outside {root}")


def _skill_files(directory: CatalogFileMapping) -> Iterator[CatalogFileMapping]:
    """Include every resource present in either copy of the skill."""
    roots = (directory.source, directory.installed)
    paths = {path.relative_to(root) for root in roots for path in find_files(root, "*")}
    for path in sorted(paths, key=Path.as_posix):
        yield CatalogFileMapping(directory.source / path, directory.installed / path)


def selection_files(selection: CatalogCollectionMapping) -> Iterator[CatalogFileMapping]:
    """Map individual files and expand whole skills."""
    is_skill = selection.source_directory.name == AssetKind.SKILLS
    for name in selection.names:
        entry = CatalogFileMapping(selection.source_directory / name, selection.installed_directory / name)
        _validate_path(entry.source, selection.source_directory)
        _validate_path(entry.installed, selection.installed_directory)
        if not is_skill:
            yield entry
            continue
        for pair in _skill_files(entry):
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
