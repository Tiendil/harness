"""Generate Codex configuration and roles from harness settings."""

from collections.abc import Collection
from dataclasses import replace
from pathlib import Path

from harness_tools.catalog import validate_installed_inputs
from harness_tools.codex.entities import WorkerRole
from harness_tools.codex.operations import config_sources, render_role, role_source_path, write_config, write_roles
from harness_tools.codex.settings import load_config, load_worker_roles
from harness_tools.domain import AssetKind
from harness_tools.project import Checkout, HarnessConfig, ImportedWorkerRoleConfig, read_config


def generate_config(checkout: Checkout) -> None:
    """Generate the target checkout's Codex configuration."""
    write_config(checkout.project_root, load_config(checkout))


def _role_input_paths(roles: list[WorkerRole]) -> set[Path]:
    """Collect role inputs after applying all preset overrides."""
    paths: set[Path] = set()
    for role in roles:
        if role.preset is not None:
            paths.add(role.preset)
        if isinstance(role.description, Path):
            paths.add(role.description)
        paths.update(role.fragments)
    return paths


def generate_roles(checkout: Checkout) -> int:
    """Generate the target checkout's worker roles and return their count."""
    config = read_config(checkout)
    presets = (
        checkout.project_root / entry.preset
        for entry in config.workers.roles
        if isinstance(entry, ImportedWorkerRoleConfig)
    )
    validate_installed_inputs(checkout, config, AssetKind.WORKERS, presets)
    roles = load_worker_roles(checkout, config)
    validate_installed_inputs(checkout, config, AssetKind.WORKERS, _role_input_paths(roles))
    rendered = {f"{role.name}.toml": render_role(role) for role in roles}
    write_roles(checkout.project_root, rendered)
    return len(rendered)


def input_paths(checkout: Checkout, config: HarnessConfig, missing: Collection[Path] = ()) -> tuple[Path, ...]:
    """Collect Codex inputs without opening copies the lock already identified as missing."""
    defaults, overrides = config_sources(checkout)
    sources = [defaults]
    if overrides is not None:
        sources.append(overrides)

    root = checkout.project_root
    workers = config.workers
    if missing:
        entries = tuple(
            entry
            for entry in workers.roles
            if not isinstance(entry, ImportedWorkerRoleConfig) or (root / entry.preset).resolve() not in missing
        )
        config = replace(config, workers=replace(workers, roles=entries))

    role_sources = _role_input_paths(load_worker_roles(checkout, config))
    sources.extend(
        role_source_path(root, path) for path in sorted(role_sources) if not missing or path.resolve() not in missing
    )
    return tuple(sources)
