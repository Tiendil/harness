"""Tests for specification goal metadata."""

from pathlib import Path

import pytest

from harness_tools.domain import ProjectPath
from harness_tools.specifications import SpecificationMetadata, metadata

_ROOT = Path("docs/specs")


class TestMetadata:
    """Verify specification metadata and its required goal section."""

    def test_returns_relative_paths_and_normalized_goals_in_order(self, tmp_path: Path) -> None:
        """Use project-relative POSIX paths and normalize multiline goals."""
        directory = tmp_path / _ROOT
        (directory / "nested").mkdir(parents=True)
        (directory / "nested/second.md").write_text(
            "# Second\n## Goal of the document\n  Second goal.\n", encoding="utf-8"
        )
        (directory / "first.md").write_text(
            "# First\n## Goal of the document\n  First goal\n\n  with details.\n## Scope\nOther text\n",
            encoding="utf-8",
        )

        assert metadata(tmp_path, _ROOT) == (
            SpecificationMetadata(path=ProjectPath("docs/specs/first.md"), goal="First goal with details."),
            SpecificationMetadata(path=ProjectPath("docs/specs/nested/second.md"), goal="Second goal."),
        )

    def test_removes_longest_matching_prefix_once(self, tmp_path: Path) -> None:
        """Remove the longest applicable prefix without repeatedly trimming the goal."""
        directory = tmp_path / _ROOT
        directory.mkdir(parents=True)
        (directory / "example.md").write_text(
            "# Example\n## Goal of the document\nThis document describes This document describes the topic.\n",
            encoding="utf-8",
        )

        assert metadata(tmp_path, _ROOT, ("This document ", "This document describes ")) == (
            SpecificationMetadata(
                path=ProjectPath("docs/specs/example.md"), goal="This document describes the topic."
            ),
        )

    def test_preserves_goal_when_no_prefix_matches(self, tmp_path: Path) -> None:
        """Keep the original goal if the configured prefix does not match."""
        directory = tmp_path / _ROOT
        directory.mkdir(parents=True)
        (directory / "example.md").write_text(
            "# Example\n## Goal of the document\nAn independent goal.\n", encoding="utf-8"
        )

        assert metadata(tmp_path, _ROOT, ("This document describes ",)) == (
            SpecificationMetadata(path=ProjectPath("docs/specs/example.md"), goal="An independent goal."),
        )

    @pytest.mark.parametrize(
        "markdown",
        [
            "# Example\n## Scope\nNo goal\n",
            "# Example\n## Goal of the document\n \n\t\n## Scope\n",
            "# Example\n### Goal of the document\nWrong level\n",
            "# Example\n```markdown\n## Goal of the document\nFenced goal\n```\n",
        ],
    )
    def test_rejects_specification_without_nonempty_goal(self, tmp_path: Path, markdown: str) -> None:
        """Identify a specification whose required goal section is unavailable."""
        directory = tmp_path / _ROOT
        directory.mkdir(parents=True)
        (directory / "invalid.md").write_text(markdown, encoding="utf-8")

        with pytest.raises(ValueError, match=r"docs/specs/invalid\.md: missing or empty"):
            metadata(tmp_path, _ROOT)

    def test_empty_specifications_root(self, tmp_path: Path) -> None:
        """Return empty metadata for a directory without specifications."""
        assert not metadata(tmp_path, _ROOT)
