"""Collect, compare, and record the sources used to apply the harness."""

import subprocess  # noqa: S404
from pathlib import Path

from harness_tools.agents_md import input_paths as agents_md_inputs
from harness_tools.catalog import CatalogFileMapping, file_pairs
from harness_tools.codex import input_paths as codex_inputs
from harness_tools.core import HarnessError
from harness_tools.domain import ProjectPath, Sha256Digest, hash_file, project_path
from harness_tools.lock.entities import CatalogDrift, HarnessLock, LockComparison, SourceInventory
from harness_tools.lock.errors import CatalogDriftError
from harness_tools.lock.operations import package_sources, read_lock, write_lock
from harness_tools.mise import AgentTaskTag, project_tasks, tasks_by_tags
from harness_tools.project import CONFIG_PATH, LOCK_PATH, Checkout, read_config


def _catalog_drift(
    checkout: Checkout, files: tuple[CatalogFileMapping, ...], hashes: dict[ProjectPath, Sha256Digest]
) -> CatalogDrift | None:
    differences = []
    for pair in files:
        source = project_path(checkout.project_root, pair.source)
        installed = project_path(checkout.project_root, pair.installed)
        match hashes.get(source), hashes.get(installed):
            case None, None:
                differences.append(f"Missing both {source} and {installed}")
            case None, _:
                differences.append(f"Missing catalog file {source} for {installed}")
            case _, None:
                differences.append(f"Missing installed copy {installed} of {source}")
            case original, copy if original != copy:
                differences.append(f"{installed} differs from {source}")
    if not differences:
        return None
    return CatalogDrift("Catalog files and installed copies are out of sync:\n  " + "\n  ".join(differences))


def recorded_sources(checkout: Checkout, lock: HarnessLock | None = None) -> dict[Path, Sha256Digest]:
    """Expand recorded names without following links that may have changed since recording."""
    if lock is None:
        path = checkout.project_root / LOCK_PATH
        if not path.exists():
            return {}
        lock = read_lock(path)
    return {checkout.project_root / name: digest for name, digest in lock.files.items()}


def collect_sources(checkout: Checkout, recorded: dict[Path, Sha256Digest]) -> SourceInventory:
    """Hash each available input once and report missing or unequal selected copies."""
    config = read_config(checkout)
    project_root = checkout.project_root
    pairs = file_pairs(checkout, config, recorded)
    selected = {path for pair in pairs for path in (pair.source, pair.installed)}
    available = {path for path in selected if path.is_file()}
    missing = {path.resolve() for path in selected - available}
    hashes = {project_path(project_root, path): hash_file(path) for path in sorted(available)}
    drift = _catalog_drift(checkout, pairs, hashes)

    # Keep the pair diagnostics even if another input prevents a complete inventory.
    try:
        sources = set(codex_inputs(checkout, config, missing))
        sources.add(project_root / CONFIG_PATH)
        sources.update(
            path for path in agents_md_inputs(checkout, config) if not missing or path.resolve() not in missing
        )
        sources.update(package_sources(checkout.harness_root))

        mise_configs = (project_root / name for name in ("mise.toml", ".miserc.toml"))
        sources.update(path for path in mise_configs if path.is_file())
        agent_tasks = tasks_by_tags(project_tasks(project_root), *AgentTaskTag)
        sources.update(project_root / task.source for task in agent_tasks)

        for path in sorted(sources - selected):
            hashes[project_path(project_root, path)] = hash_file(path)
    except (HarnessError, OSError, ValueError, subprocess.CalledProcessError) as error:
        if drift is None:
            raise
        raise CatalogDriftError(f"{drift}\nCould not collect all harness inputs: {error}") from error
    return SourceInventory(files=hashes, catalog_drift=drift)


def check_lock(checkout: Checkout) -> LockComparison:
    """Compare current inputs against the recorded lock."""
    lock = read_lock(checkout.project_root / LOCK_PATH)
    inventory = collect_sources(checkout, recorded_sources(checkout, lock))
    current = inventory.files
    recorded = lock.files
    return LockComparison(
        source_count=len(current),
        added=tuple(sorted(current.keys() - recorded.keys())),
        removed=tuple(sorted(recorded.keys() - current.keys())),
        changed=tuple(name for name in sorted(current.keys() & recorded.keys()) if current[name] != recorded[name]),
        catalog_drift=inventory.catalog_drift,
    )


def record_lock(checkout: Checkout) -> int:
    """Record current inputs and report the number of sources."""
    inventory = collect_sources(checkout, recorded_sources(checkout))
    if inventory.catalog_drift is not None:
        raise CatalogDriftError(inventory.catalog_drift)
    write_lock(checkout.project_root / LOCK_PATH, HarnessLock(files=inventory.files))
    return len(inventory.files)
