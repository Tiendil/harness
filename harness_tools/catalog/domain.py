"""Resolve and synchronize catalog mappings."""

from collections.abc import Collection, Iterable, Iterator, Mapping
from pathlib import Path
from typing import assert_never

from harness_tools.catalog.entities import CatalogCollectionMapping, CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import InvalidCatalogMappingError, MissingInstalledFileError
from harness_tools.catalog.operations import copy_pair, is_paired, selection_files
from harness_tools.domain import AssetKind, Sha256Digest, hash_file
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


def generation_pairs(checkout: Checkout, config: HarnessConfig, kind: AssetKind) -> Iterator[CatalogFileMapping]:
    """Map one generator's selected inputs without consulting the source lock."""
    for selection in catalog_selections(checkout, config, (kind,)):
        yield from selection_files(selection, {})


def validate_installed_inputs(
    checkout: Checkout, config: HarnessConfig, kind: AssetKind, paths: Iterable[Path] | None = None
) -> None:
    """Require the copies a generator reads, or the whole selection for an index."""
    pairs = generation_pairs(checkout, config, kind)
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
    return pairs


def _is_selected_directory(catalog: Path, artifact: Path, config: HarnessConfig) -> bool:
    """Recognize configured directories even when they contribute no file pairs."""
    if not artifact.parts or ".." in artifact.parts or artifact.parts[0] not in AssetKind:
        return False
    # Initialization requests each collection, including ones with no configured files.
    if len(artifact.parts) == 1:
        return True

    kind = AssetKind(artifact.parts[0])
    names, _ = _configured_selection(config, kind)
    relative = artifact.relative_to(kind)
    if any(Path(name).is_relative_to(relative) for name in names):
        return True
    directory = catalog / artifact
    if not directory.resolve().is_relative_to(catalog / kind):
        return False
    return directory.is_dir() and any(relative.is_relative_to(name) for name in names)


def _requested_pairs(
    catalog: Path, pairs: tuple[CatalogFileMapping, ...], artifacts: tuple[Path, ...], config: HarnessConfig
) -> tuple[CatalogFileMapping, ...]:
    """Select the union of catalog-relative requests without expanding the configured scope."""
    if not artifacts:
        return pairs

    selected = {pair.source.relative_to(catalog): pair for pair in pairs}
    requested: set[CatalogFileMapping] = set()
    errors = []
    unique: dict[Path, None] = dict.fromkeys(artifacts)
    for artifact in unique:
        matches = [pair for name, pair in selected.items() if name.is_relative_to(artifact)]
        if not artifact.parts or not (matches or _is_selected_directory(catalog, artifact, config)):
            errors.append(f"{artifact} is outside the configured selection")
        requested.update(matches)
    if errors:
        raise InvalidCatalogMappingError("\n".join(errors))
    return tuple(pair for pair in pairs if pair in requested)


def _validate_presence(pair: CatalogFileMapping, recorded: Mapping[Path, Sha256Digest]) -> None:
    catalog_exists = pair.source.is_file()
    installed_exists = pair.installed.is_file()
    if not catalog_exists and not installed_exists:
        raise InvalidCatalogMappingError(f"Missing catalog file {pair.source} and installed copy {pair.installed}")
    if is_paired(pair, recorded):
        if not catalog_exists:
            raise InvalidCatalogMappingError(
                f"Catalog file {pair.source} was deleted. To restore it from {pair.installed}, "
                "use sync return --restore-deleted with the catalog-relative file path."
            )
        if not installed_exists:
            raise InvalidCatalogMappingError(f"Installed copy {pair.installed} of {pair.source} was deleted")


def _needs_copy(pair: CatalogFileMapping, direction: CopyDirection, recorded: Mapping[Path, Sha256Digest]) -> bool:
    """Skip identical files and reject changes that would overwrite an edit."""
    match direction:
        case CopyDirection.INSTALL:
            source, destination = pair.source, pair.installed
            reason = "The installed copy changed"
        case CopyDirection.RETURN:
            source, destination = pair.installed, pair.source
            reason = "The catalog file changed"
        case _:
            assert_never(direction)

    if not source.is_file() or not destination.is_file():
        _validate_presence(pair, recorded)
        return source.is_file()

    incoming = hash_file(source)
    current = hash_file(destination)
    if incoming == current:
        return False
    if not is_paired(pair, recorded):
        raise InvalidCatalogMappingError(
            f"Catalog file {pair.source} and installed copy {pair.installed} differ without a shared baseline"
        )

    baseline = recorded[destination]
    if current == baseline:
        return True
    if incoming != baseline:
        reason = "Both the catalog file and the installed copy changed"
    raise InvalidCatalogMappingError(f"{reason} since synchronization: {pair.source} and {pair.installed}")


def sync_catalog(
    checkout: Checkout, direction: CopyDirection, artifacts: tuple[Path, ...], recorded: Mapping[Path, Sha256Digest]
) -> None:
    """Check all requested files before copying any of them."""
    config = read_config(checkout)
    pairs = file_pairs(checkout, config, recorded)
    pending = []
    conflicts = []
    for pair in _requested_pairs(checkout.harness_root / "catalog", pairs, artifacts, config):
        try:
            if _needs_copy(pair, direction, recorded):
                pending.append(pair)
        except InvalidCatalogMappingError as error:
            conflicts.append(str(error))
    if conflicts:
        raise InvalidCatalogMappingError("\n".join(conflicts))
    for pair in pending:
        copy_pair(pair, direction)


def _validate_restoration(pair: CatalogFileMapping, recorded: Mapping[Path, Sha256Digest]) -> None:
    """Require a previously paired file that remains only in the target checkout."""
    if not is_paired(pair, recorded):
        raise InvalidCatalogMappingError(f"No shared baseline for {pair.source} and {pair.installed}")
    if pair.source.is_file():
        raise InvalidCatalogMappingError(
            f"Cannot restore {pair.source} from {pair.installed} because the catalog file still exists"
        )
    if not pair.installed.is_file():
        raise InvalidCatalogMappingError(f"Cannot restore {pair.source} from missing installed copy {pair.installed}")


def restore_deleted(checkout: Checkout, artifacts: tuple[Path, ...], recorded: Mapping[Path, Sha256Digest]) -> None:
    """Restore only individually named catalog files from previously synchronized copies."""
    if not artifacts:
        raise InvalidCatalogMappingError("--restore-deleted requires at least one catalog-relative file path")

    catalog = checkout.harness_root / "catalog"
    pairs = file_pairs(checkout, read_config(checkout), recorded)
    selected = {pair.source.relative_to(catalog): pair for pair in pairs}
    requested: dict[Path, None] = dict.fromkeys(artifacts)
    pending = [selected[path] for path in requested if path in selected]
    errors = [f"{path} must name a selected file for --restore-deleted" for path in requested if path not in selected]
    for pair in pending:
        try:
            _validate_restoration(pair, recorded)
        except InvalidCatalogMappingError as error:
            errors.append(str(error))
    if errors:
        raise InvalidCatalogMappingError("\n".join(errors))
    for pair in pending:
        copy_pair(pair, CopyDirection.RETURN)
