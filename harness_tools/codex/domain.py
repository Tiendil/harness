"""Generate Codex configuration and roles from harness settings."""

from pathlib import Path

from harness_tools.codex.operations import config_sources, render_role, role_source_path, write_config, write_roles
from harness_tools.codex.settings import load_config, load_worker_roles
from harness_tools.project import Checkout, HarnessConfig, read_config


def generate_config(checkout: Checkout) -> None:
    """Generate the target checkout's Codex configuration."""
    write_config(checkout.project_root, load_config(checkout))


def generate_roles(checkout: Checkout) -> int:
    """Generate the target checkout's worker roles and return their count."""
    roles = load_worker_roles(checkout.project_root, read_config(checkout).workers)
    rendered = {f"{role.name}.toml": render_role(role) for role in roles}
    write_roles(checkout.project_root, rendered)
    return len(rendered)


def input_paths(checkout: Checkout, config: HarnessConfig) -> tuple[Path, ...]:
    """Collect config files, imported presets, and role instructions for locking."""
    defaults, overrides = config_sources(checkout)
    sources = [defaults]
    if overrides is not None:
        sources.append(overrides)

    role_sources: set[Path] = set()
    for role in load_worker_roles(checkout.project_root, config.workers):
        if role.preset is not None:
            role_sources.add(role.preset)
        if isinstance(role.description, Path):
            role_sources.add(role.description)
        role_sources.update(role.fragments)

    sources.extend(role_source_path(checkout.project_root, path) for path in sorted(role_sources))
    return tuple(sources)
