"""Discover and read Markdown files."""

from collections.abc import Iterator
from pathlib import Path

from harness_tools.core import find_files


def files(directory: Path) -> tuple[Path, ...]:
    """List Markdown files in path order."""
    return find_files(directory, "*.md")


def documents(directory: Path) -> Iterator[tuple[Path, str]]:
    """Yield the path and content of each Markdown file."""
    for path in files(directory):
        yield path, path.read_text(encoding="utf-8")
