"""Discover installed specification files."""

from pathlib import Path

from harness_tools.markdown import files as markdown_files


def files(project_root: Path, root: Path) -> tuple[Path, ...]:
    """List installed specification files in path order."""
    return markdown_files(project_root / root)
