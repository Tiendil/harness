"""Enumerate and copy catalog files."""

from collections.abc import Iterator
from pathlib import Path

from harness_tools.catalog.entities import CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.core import copy_paths, find_files


def selection_files(selection: CatalogCollectionMapping) -> Iterator[CatalogFileMapping]:
    """Yield the catalog and installed paths for each selected file."""
    for name in selection.names:
        source = selection.source_directory / name
        if not source.is_dir():
            yield CatalogFileMapping(source, selection.installed_directory / name)
            continue
        for child in find_files(source, "*"):
            yield CatalogFileMapping(
                child, selection.installed_directory / child.relative_to(selection.source_directory)
            )


def copy_selection(selection: CatalogCollectionMapping, direction: CopyDirection) -> None:
    """Copy the selection between its catalog and installed directories."""
    source, destination = selection.source_directory, selection.installed_directory
    if direction == CopyDirection.RETURN:
        source, destination = destination, source
    copy_paths(source, destination, (Path(name) for name in selection.names))
