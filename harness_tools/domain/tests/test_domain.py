"""Tests for target checkout paths."""

from pathlib import Path

import pytest

from harness_tools.domain import project_path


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
