"""Collect, compare, and record the sources used to apply the harness."""

from pathlib import Path

from harness_tools.agents_md import input_paths as agents_md_inputs
from harness_tools.catalog import CatalogFileMapping, file_pairs
from harness_tools.codex import input_paths as codex_inputs
from harness_tools.domain import ProjectPath, Sha256Digest, project_path
from harness_tools.lock.entities import LOCK_PATH, HarnessLock, LockComparison
from harness_tools.lock.operations import hash_file, package_sources, read_lock, write_lock
from harness_tools.mise import AgentTaskTag, project_tasks, tasks_by_tags
from harness_tools.project import CONFIG_PATH, Checkout, read_config


def _validate_catalog(
    checkout: Checkout, files: tuple[CatalogFileMapping, ...], hashes: dict[ProjectPath, Sha256Digest]
) -> None:
    drift = []
    for pair in files:
        source = project_path(checkout.project_root, pair.source)
        installed = project_path(checkout.project_root, pair.installed)
        if hashes[source] != hashes[installed]:
            drift.append(f"  {installed} differs from {source}")
    if drift:
        details = "\n".join(drift)
        raise ValueError(f"Installed catalog files differ from their sources:\n{details}")


def recorded_sources(checkout: Checkout, lock: HarnessLock | None = None) -> dict[Path, Sha256Digest]:
    """Expand recorded names without following links that may have changed since recording."""
    if lock is None:
        path = checkout.project_root / LOCK_PATH
        if not path.exists():
            return {}
        lock = read_lock(path)
    return {checkout.project_root / name: digest for name, digest in lock.files.items()}


def build_lock(checkout: Checkout, recorded: dict[Path, Sha256Digest] | None = None) -> HarnessLock:
    """Build the source inventory and verify the installed catalog copies."""
    config = read_config(checkout)
    project_root = checkout.project_root
    sources = {project_root / CONFIG_PATH}
    sources.update(agents_md_inputs(checkout, config))
    sources.update(codex_inputs(checkout, config))
    sources.update(package_sources(checkout.harness_root))

    if recorded is None:
        recorded = recorded_sources(checkout)
    installed_files = file_pairs(checkout, config, recorded)
    for pair in installed_files:
        sources.update((pair.source, pair.installed))

    for name in ("mise.toml", ".miserc.toml"):
        path = project_root / name
        if path.is_file():
            sources.add(path)
    agent_tasks = tasks_by_tags(project_tasks(project_root), *AgentTaskTag)
    sources.update(project_root / task.source for task in agent_tasks)

    hashes = {project_path(project_root, path): hash_file(path) for path in sorted(sources)}
    _validate_catalog(checkout, installed_files, hashes)
    return HarnessLock(files=hashes)


def check_lock(checkout: Checkout) -> LockComparison:
    """Compare current inputs against the recorded lock."""
    lock = read_lock(checkout.project_root / LOCK_PATH)
    current = build_lock(checkout, recorded_sources(checkout, lock)).files
    recorded = lock.files
    return LockComparison(
        source_count=len(current),
        added=tuple(sorted(current.keys() - recorded.keys())),
        removed=tuple(sorted(recorded.keys() - current.keys())),
        changed=tuple(name for name in sorted(current.keys() & recorded.keys()) if current[name] != recorded[name]),
    )


def record_lock(checkout: Checkout) -> int:
    """Record current inputs and report the number of sources."""
    lock = build_lock(checkout)
    write_lock(checkout.project_root / LOCK_PATH, lock)
    return len(lock.files)
