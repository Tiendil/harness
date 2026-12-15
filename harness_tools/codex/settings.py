"""Resolve Codex configuration and worker roles from harness settings."""

from dataclasses import replace
from pathlib import Path
from typing import assert_never, cast

from harness_tools.catalog import generation_pairs
from harness_tools.codex.entities import WorkerRole
from harness_tools.codex.operations import config_sources
from harness_tools.core import read_toml
from harness_tools.domain import AssetKind
from harness_tools.project import (
    Checkout,
    HarnessConfig,
    ImportedWorkerRoleConfig,
    InlineWorkerRoleConfig,
    WorkerRoleName,
    read_config,
    read_worker_preset,
)


def _resolve_description(description: str | Path, directory: Path) -> str | Path:
    if isinstance(description, Path):
        return directory / description
    return description


def _resolve_inline_role(entry: InlineWorkerRoleConfig, directory: Path) -> WorkerRole:
    return WorkerRole(
        name=entry.name,
        description=_resolve_description(entry.description, directory),
        fragments=tuple(directory / fragment for fragment in entry.fragments),
    )


def _resolve_imported_role(entry: ImportedWorkerRoleConfig, project_root: Path, label: str) -> WorkerRole:
    preset_path = project_root / entry.preset
    definition = read_worker_preset(preset_path, f"{label} preset {entry.preset.as_posix()!r}")
    preset = _resolve_inline_role(definition, preset_path.parent)

    name = preset.name if entry.name is None else entry.name
    description = preset.description
    if entry.description is not None:
        description = _resolve_description(entry.description, project_root)
    fragments = preset.fragments
    if entry.fragments is not None:
        fragments = tuple(project_root / fragment for fragment in entry.fragments)

    return WorkerRole(name=name, description=description, fragments=fragments, preset=preset_path)


def load_worker_roles(checkout: Checkout, config: HarnessConfig) -> list[WorkerRole]:
    """Resolve roles in configuration order and use installed paths for shared instructions."""
    project_root = checkout.project_root
    pairs = generation_pairs(checkout, config, AssetKind.WORKERS)
    installed = {pair.source.resolve(): pair.installed for pair in pairs}
    roles: list[WorkerRole] = []
    names: set[WorkerRoleName] = set()
    for index, entry in enumerate(config.workers.roles, start=1):
        match entry:
            case InlineWorkerRoleConfig():
                role = _resolve_inline_role(entry, project_root)
            case ImportedWorkerRoleConfig():
                role = _resolve_imported_role(entry, project_root, f"workers.role entry {index}")
            case _:
                assert_never(entry)

        if role.name in names:
            raise ValueError(f"Duplicate Codex role name: {role.name}")
        names.add(role.name)
        fragments = tuple(installed.get(path.resolve(), path) for path in role.fragments)
        roles.append(replace(role, fragments=fragments))
    return roles


def _enable_mcp_servers(config: dict[str, object], enabled: tuple[str, ...]) -> None:
    if not enabled:
        return
    value = config.get("mcp_servers", {})
    if not isinstance(value, dict):
        raise ValueError("mcp_servers must be a table")
    servers = cast(dict[str, object], value)

    for name in enabled:
        if name not in servers:
            raise ValueError(f"Unknown MCP server in codex.enabled_mcp_servers: {name}")
        server = servers[name]
        if not isinstance(server, dict):
            raise ValueError(f"mcp_servers.{name} must be a table")
        cast(dict[str, object], server)["enabled"] = True


def load_config(checkout: Checkout) -> dict[str, object]:
    """Merge project overrides and enable the selected shared MCP servers."""
    settings = read_config(checkout).codex
    defaults, overrides = config_sources(checkout)
    config = read_toml(defaults)
    if overrides is not None:
        config.update(read_toml(overrides))

    _enable_mcp_servers(config, settings.enabled_mcp_servers)
    return config
