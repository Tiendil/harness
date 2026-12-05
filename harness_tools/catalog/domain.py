"""Resolve and synchronize catalog mappings."""

from collections.abc import Iterator
from pathlib import Path
from typing import assert_never

from harness_tools.catalog.entities import AssetKind, CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.operations import copy_selection, selection_files
from harness_tools.project import CatalogPath, Checkout, HarnessConfig, read_config


def _configured_selection(config: HarnessConfig, kind: AssetKind) -> tuple[tuple[CatalogPath, ...], Path]:
    match kind:
        case AssetKind.SPECS:
            return config.specifications.specs, config.specifications.root
        case AssetKind.WORKFLOWS:
            return config.workflows.fragments, config.workflows.root
        case AssetKind.SKILLS:
            return config.skills, Path(".agents/skills")
    assert_never(kind)


def _installed_directory(project_root: Path, configured_root: Path, kind: AssetKind) -> Path:
    installed_directory = (project_root / configured_root).resolve()
    if not installed_directory.is_relative_to(project_root):
        raise ValueError(f"{kind} install root must be relative to the project checkout: {str(configured_root)!r}")
    return installed_directory


def catalog_selections(
    checkout: Checkout, config: HarnessConfig, kinds: tuple[AssetKind, ...] = tuple(AssetKind)
) -> Iterator[CatalogCollectionMapping]:
    """Resolve the same catalog selections for installation, return, and locking."""
    for kind in kinds:
        names, configured_root = _configured_selection(config, kind)
        if not names:
            continue
        installed_directory = _installed_directory(checkout.project_root, configured_root, kind)
        yield CatalogCollectionMapping(checkout.harness_root / "catalog" / kind, installed_directory, names)


def file_pairs(checkout: Checkout, config: HarnessConfig) -> tuple[CatalogFileMapping, ...]:
    """Return the file pairs for all catalog selections in the configuration."""
    return tuple(pair for selection in catalog_selections(checkout, config) for pair in selection_files(selection))


def sync_catalog(checkout: Checkout, direction: CopyDirection, kinds: tuple[AssetKind, ...]) -> None:
    """Synchronize the selected kinds in the given direction."""
    for selection in catalog_selections(checkout, read_config(checkout), kinds):
        copy_selection(selection, direction)
