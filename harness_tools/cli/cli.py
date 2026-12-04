"""Parse commands for the shared harness tools."""

import argparse
import sys
from pathlib import Path


def main() -> int:
    """Parse a command for the harness tools skeleton."""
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

    generate = commands.add_parser("generate", help="Generate harness files.")
    generate.add_argument("target", choices=("agents-md", "codex-config", "codex-roles"))

    sync = commands.add_parser("sync", help="Copy shared harness assets.")
    sync_commands = sync.add_subparsers(dest="action", required=True)
    install = sync_commands.add_parser("install", help="Install shared assets.")
    install.add_argument("asset", choices=("specs", "workflows", "skills"))
    sync_commands.add_parser("return", help="Copy edited assets back.")

    lock = commands.add_parser("lock", help="Manage harness source hashes.")
    lock.add_argument("action", choices=("check", "record"))

    args = parser.parse_args()
    command: str = args.command
    sys.stderr.write(f"The {command!r} command is a stub.\n")
    return 1
