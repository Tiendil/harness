"""Parse and run commands for the shared harness tools."""

import argparse
import shlex
import subprocess  # noqa: S404
import sys
from enum import StrEnum
from pathlib import Path
from typing import assert_never

from harness_tools.agents_md import generate as generate_agents_md
from harness_tools.catalog import CopyDirection, MissingInstalledFileError, restore_deleted, sync_catalog
from harness_tools.codex import generate_config, generate_roles
from harness_tools.core import HarnessError
from harness_tools.lock import APPLY_HINT, LOCK_PATH, LockComparison, check_lock, record_lock, recorded_sources
from harness_tools.project import Checkout, discover_checkout


class _Command(StrEnum):
    GENERATE = "generate"
    SYNC = "sync"
    LOCK = "lock"


class _GenerationTarget(StrEnum):
    AGENTS_MD = "agents-md"
    CODEX_CONFIG = "codex-config"
    CODEX_ROLES = "codex-roles"


class _LockAction(StrEnum):
    CHECK = "check"
    RECORD = "record"


class _Arguments(argparse.Namespace):  # pylint: disable=too-few-public-methods
    """Fields populated by argparse according to the selected command."""

    __slots__ = ()

    project_root: Path
    command: str
    target: _GenerationTarget
    direction: str
    artifacts: list[Path]
    restore_deleted: bool
    action: _LockAction


def _parse_arguments() -> _Arguments:
    parser = argparse.ArgumentParser(
        prog="harness_tools",
        description="Run shared harness operations.",
    )
    parser.add_argument(
        "--project-root",
        required=True,
        type=Path,
        help="Path to the project checkout.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    generate = commands.add_parser(_Command.GENERATE, help="Generate harness files.")
    targets: tuple[_GenerationTarget, ...] = tuple(_GenerationTarget)
    generate.add_argument("target", type=_GenerationTarget, choices=targets)

    sync = commands.add_parser(_Command.SYNC, help="Copy shared harness assets.")
    sync_commands = sync.add_subparsers(dest="direction", required=True)
    install = sync_commands.add_parser(CopyDirection.INSTALL, help="Install shared assets.")
    install.set_defaults(restore_deleted=False)
    publish = sync_commands.add_parser(
        CopyDirection.RETURN,
        help="Copy edited assets back.",
        description="Returning a skill directory selects all local files under it, including new files.",
        allow_abbrev=False,
    )
    publish.add_argument(
        "--restore-deleted",
        action="store_true",
        help="Restore individually named, previously synchronized files deleted from the catalog.",
    )
    for operation in (install, publish):
        operation.add_argument(
            "artifacts",
            metavar="ARTIFACT",
            type=Path,
            nargs="*",
            help="Collection, directory or file relative to catalog/. Defaults to all configured files.",
        )

    lock = commands.add_parser(_Command.LOCK, help="Manage harness source hashes.")
    actions: tuple[_LockAction, ...] = tuple(_LockAction)
    lock.add_argument("action", type=_LockAction, choices=actions)

    arguments = _Arguments()
    parser.parse_args(namespace=arguments)
    return arguments


def _generate(checkout: Checkout, target: _GenerationTarget) -> int:
    try:
        match target:
            case _GenerationTarget.AGENTS_MD:
                generate_agents_md(checkout)
            case _GenerationTarget.CODEX_CONFIG:
                generate_config(checkout)
            case _GenerationTarget.CODEX_ROLES:
                count = generate_roles(checkout)
                sys.stdout.write(f"Generated {count} Codex roles\n")
            case _:
                assert_never(target)
    except subprocess.CalledProcessError as error:
        return error.returncode
    except MissingInstalledFileError as error:
        sys.stderr.write(
            f"{error}.\n"
            "Restore a deleted copy from project history.\n"
            "For a first installation, run\n"
            f"  mise run harness:install -- {shlex.quote(str(error.catalog_path))}\n"
        )
        return 1
    except (HarnessError, OSError, ValueError) as error:
        prefixes = {
            _GenerationTarget.AGENTS_MD: "",
            _GenerationTarget.CODEX_CONFIG: "Could not generate Codex configuration: ",
            _GenerationTarget.CODEX_ROLES: "Could not generate Codex roles: ",
        }
        sys.stderr.write(f"{prefixes[target]}{error}\n")
        return 1
    return 0


def _sync(checkout: Checkout, arguments: _Arguments) -> int:
    try:
        recorded = recorded_sources(checkout)
        artifacts = tuple(arguments.artifacts)
        if arguments.restore_deleted:
            restore_deleted(checkout, artifacts, recorded)
        else:
            sync_catalog(checkout, CopyDirection(arguments.direction), artifacts, recorded)
    except (HarnessError, OSError, ValueError) as error:
        sys.stderr.write(f"Could not sync the harness catalog: {error}\n")
        return 1
    return 0


def _report_lock(comparison: LockComparison) -> int:
    if comparison.catalog_drift is not None:
        sys.stderr.write(f"{comparison.catalog_drift}\n")
    if not (comparison.added or comparison.removed or comparison.changed):
        if comparison.catalog_drift is not None:
            return 1
        sys.stdout.write(f"{LOCK_PATH} matches {comparison.source_count} harness sources.\n")
        return 0

    sys.stderr.write(f"Harness sources differ from {LOCK_PATH}:\n")
    for label, paths in (
        ("Added", comparison.added),
        ("Removed", comparison.removed),
        ("Changed", comparison.changed),
    ):
        sys.stderr.writelines(f"  {label}: {path}\n" for path in paths)
    if comparison.catalog_drift is None:
        sys.stderr.write(f"{APPLY_HINT}\n")
    return 1


def _lock(checkout: Checkout, action: _LockAction) -> int:
    try:
        match action:
            case _LockAction.CHECK:
                return _report_lock(check_lock(checkout))
            case _LockAction.RECORD:
                count = record_lock(checkout)
                sys.stdout.write(f"Recorded {count} harness sources in {LOCK_PATH}.\n")
                return 0
            case _:
                assert_never(action)
    except (HarnessError, KeyError, OSError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        sys.stderr.write(f"Could not process {LOCK_PATH}: {error}\n")
        return 1


def main() -> int:
    """Run the requested harness operation."""
    arguments = _parse_arguments()
    checkout = discover_checkout(arguments.project_root)
    command = _Command(arguments.command)
    match command:
        case _Command.GENERATE:
            return _generate(checkout, arguments.target)
        case _Command.SYNC:
            return _sync(checkout, arguments)
        case _Command.LOCK:
            return _lock(checkout, arguments.action)
    assert_never(command)
