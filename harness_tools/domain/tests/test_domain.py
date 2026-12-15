"""Tests for target checkout paths and shared file hashes."""

import hashlib
from pathlib import Path

import pytest

from harness_tools.domain import Sha256Digest, hash_file, project_path


class TestHashFile:
    """Verify the digest used by the manifest and catalog synchronization."""

    def test_hashes_file_bytes(self, tmp_path: Path) -> None:
        """Hash bytes without decoding or trimming them."""
        path = tmp_path / "input"
        content = b"\x00\xff\n"
        path.write_bytes(content)

        assert hash_file(path) == Sha256Digest(hashlib.sha256(content).hexdigest())

    def test_missing_input(self, tmp_path: Path) -> None:
        """Report a source file that was removed."""
        with pytest.raises(FileNotFoundError):
            hash_file(tmp_path / "missing")


class TestProjectPath:
    """Verify conversion to a project-relative path."""

    def test_relative_to_checkout(self, tmp_path: Path) -> None:
        """Return a POSIX string relative to the project root."""
        root = tmp_path / "project"

        assert project_path(root, root / "docs/example.md") == "docs/example.md"

    def test_outside_checkout(self, tmp_path: Path) -> None:
        """Reject a path outside the target checkout."""
        with pytest.raises(ValueError, match="subpath"):
            project_path(tmp_path / "project", tmp_path / "elsewhere.md")
