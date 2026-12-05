"""Rules for references to harness inputs."""

from pathlib import Path

from harness_tools.domain.entities import ProjectPath


def project_path(project_root: Path, source: Path) -> ProjectPath:
    """Express a source reference as a checkout-relative POSIX path."""
    return ProjectPath(source.relative_to(project_root).as_posix())
