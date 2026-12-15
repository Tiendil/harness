"""Resolve and synchronize catalog mappings."""

from collections.abc import Collection, Iterable, Iterator, Mapping
from pathlib import Path
from typing import assert_never

from harness_tools.catalog.entities import AssetKind, CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import InvalidCatalogMappingError, MissingInstalledFileError
from harness_tools.catalog.operations import copy_pair, is_paired, selection_files
from harness_tools.domain import Sha256Digest
from harness_tools.project import LOCK_PATH, CatalogPath, Checkout, HarnessConfig, read_config


def _configured_selection(config: HarnessConfig, kind: AssetKind) -> tuple[tuple[CatalogPath, ...], Path]:
    match kind:
        case AssetKind.SPECS:
            return config.specifications.specs, config.specifications.root
        case AssetKind.WORKFLOWS:
            return config.workflows.fragments, config.workflows.root
        case AssetKind.SKILLS:
            return config.skills.shared, config.skills.root
        case AssetKind.AGENTS_MD:
            return config.agents_md.shared, config.agents_md.root
        case AssetKind.WORKERS:
            return config.workers.shared, config.workers.root
    assert_never(kind)


def _installed_directory(project_root: Path, configured_root: Path, kind: AssetKind) -> Path:
    installed_directory = (project_root / configured_root).resolve()
    if configured_root.is_absolute() or not installed_directory.is_relative_to(project_root):
        raise InvalidCatalogMappingError(
            f"{kind} install root must be relative to the project checkout: {str(configured_root)!r}"
        )
    return installed_directory


def catalog_selections(
    checkout: Checkout, config: HarnessConfig, kinds: tuple[AssetKind, ...] = tuple(AssetKind)
) -> Iterator[CatalogCollectionMapping]:
    """Resolve the configured roots and names of the requested collections."""
    for kind in kinds:
        names, configured_root = _configured_selection(config, kind)
        if not names:
            continue
        installed_directory = _installed_directory(checkout.project_root, configured_root, kind)
        source_directory = checkout.harness_root / "catalog" / kind
        if source_directory.resolve() != source_directory:
            raise InvalidCatalogMappingError(f"Catalog directory resolves outside its collection: {source_directory}")
        yield CatalogCollectionMapping(source_directory, installed_directory, names)


def validate_installed_inputs(
    checkout: Checkout, config: HarnessConfig, kind: AssetKind, paths: Iterable[Path] | None = None
) -> None:
    """Require the copies a generator reads, or the whole selection for an index."""
    selections = catalog_selections(checkout, config, (kind,))
    pairs = (pair for selection in selections for pair in selection_files(selection, {}))
    if paths is None:
        missing_pairs = (pair for pair in pairs if not pair.installed.is_file())
    else:
        missing_paths = {path.resolve() for path in paths if not path.is_file()}
        if not missing_paths:
            return
        missing_pairs = (pair for pair in pairs if pair.installed.resolve() in missing_paths)

    pair = next(missing_pairs, None)
    if pair is not None:
        catalog_path = pair.source.relative_to(checkout.harness_root / "catalog")
        raise MissingInstalledFileError(pair.installed, catalog_path)


def _validate_file(path: Path, occupied: Collection[Path]) -> None:
    if path.exists(follow_symlinks=False) and not path.is_file():
        raise InvalidCatalogMappingError(f"Expected a file at {path}")
    for parent in path.parents:
        if parent.exists(follow_symlinks=False) and not parent.is_dir():
            raise InvalidCatalogMappingError(f"Expected a directory at {parent} for {path}")
    if any(parent in occupied for parent in path.resolve().parents):
        raise InvalidCatalogMappingError(f"Cannot map {path} below another selected file")


def _validate_pair(catalog: Path, pair: CatalogFileMapping, occupied: Collection[Path]) -> None:
    if pair.installed.resolve().is_relative_to(catalog):
        raise InvalidCatalogMappingError(f"Installed file {pair.installed} would overwrite the catalog {catalog}")
    if pair.source.is_file() and pair.installed.is_file() and pair.source.samefile(pair.installed):
        raise InvalidCatalogMappingError(f"{pair.source} and {pair.installed} are the same file")
    _validate_file(pair.source, occupied)
    _validate_file(pair.installed, occupied)


def _validate_mappings(catalog: Path, pairs: tuple[CatalogFileMapping, ...]) -> None:
    occupied: dict[Path, CatalogFileMapping] = {}
    for pair in pairs:
        for path in (pair.source, pair.installed):
            resolved = path.resolve()
            if resolved in occupied:
                previous = occupied[resolved]
                raise InvalidCatalogMappingError(
                    f"Conflicting mappings for {path}: {previous.source} to {previous.installed} "
                    f"and {pair.source} to {pair.installed}"
                )
            occupied[resolved] = pair
    for pair in pairs:
        _validate_pair(catalog, pair, occupied)


def file_pairs(
    checkout: Checkout,
    config: HarnessConfig,
    recorded: Mapping[Path, Sha256Digest],
    kinds: tuple[AssetKind, ...] = tuple(AssetKind),
) -> tuple[CatalogFileMapping, ...]:
    """Resolve and validate each distinct pair once in selection order."""
    selections = catalog_selections(checkout, config)
    unique: dict[CatalogFileMapping, None] = dict.fromkeys(
        pair for selection in selections for pair in selection_files(selection, recorded)
    )
    pairs = tuple(unique)
    # Even a single-collection install must respect the other collections' destinations.
    catalog = checkout.harness_root / "catalog"
    _validate_mappings(catalog, pairs)
    lock = (checkout.project_root / LOCK_PATH).resolve()
    for pair in pairs:
        if pair.installed.resolve().is_relative_to(lock) or pair.source.resolve() == lock:
            raise InvalidCatalogMappingError(f"Cannot synchronize {pair.source} and {pair.installed} at {LOCK_PATH}")
    roots = tuple(catalog / kind for kind in kinds)
    return tuple(pair for pair in pairs if any(pair.source.is_relative_to(root) for root in roots))


def _validate_presence(pair: CatalogFileMapping, recorded: Mapping[Path, Sha256Digest]) -> None:
    catalog_exists = pair.source.is_file()
    installed_exists = pair.installed.is_file()
    if not catalog_exists and not installed_exists:
        raise InvalidCatalogMappingError(f"Missing catalog file {pair.source} and installed copy {pair.installed}")
    if is_paired(pair, recorded):
        if not catalog_exists:
            raise InvalidCatalogMappingError(f"Catalog file {pair.source} was deleted. Its copy is {pair.installed}")
        if not installed_exists:
            raise InvalidCatalogMappingError(f"Installed copy {pair.installed} of {pair.source} was deleted")


def sync_catalog(
    checkout: Checkout, direction: CopyDirection, kinds: tuple[AssetKind, ...], recorded: Mapping[Path, Sha256Digest]
) -> None:
    """Synchronize the selected kinds in the given direction."""
    pairs = file_pairs(checkout, read_config(checkout), recorded, kinds)
    for pair in pairs:
        _validate_presence(pair, recorded)
    for pair in pairs:
        copy_pair(pair, direction)
