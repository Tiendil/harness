"""Paths and content hashes of harness inputs."""

import hashlib
from pathlib import Path

from harness_tools.domain.entities import ProjectPath, Sha256Digest


def project_path(project_root: Path, source: Path) -> ProjectPath:
    """Express a source reference as a checkout-relative POSIX path."""
    return ProjectPath(source.relative_to(project_root).as_posix())


def hash_file(path: Path) -> Sha256Digest:
    """Hash a single source file with SHA-256."""
    with path.open("rb") as source:
        return Sha256Digest(hashlib.file_digest(source, "sha256").hexdigest())
