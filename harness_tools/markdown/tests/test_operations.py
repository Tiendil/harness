"""Tests for discovering and reading Markdown documents."""

from pathlib import Path

import pytest

from harness_tools.markdown import documents, files


class TestFiles:
    """Verify recursive Markdown file discovery."""

    def test_selects_markdown_files_in_path_order(self, tmp_path: Path) -> None:
        """Include nested files and exclude directories and other extensions."""
        folder = tmp_path / "directory.md"
        folder.mkdir()
        nested = folder / "second.md"
        nested.write_text("Second", encoding="utf-8")
        first = tmp_path / "first.md"
        first.write_text("First", encoding="utf-8")
        (tmp_path / "other.txt").write_text("Other", encoding="utf-8")

        assert files(tmp_path) == (nested, first)

    def test_missing_directory(self, tmp_path: Path) -> None:
        """Return no Markdown files when the directory does not exist."""
        assert not files(tmp_path / "missing")


class TestDocuments:
    """Verify reading the discovered Markdown files."""

    def test_reads_utf8_content_in_discovery_order(self, tmp_path: Path) -> None:
        """Preserve complete document text and path order."""
        last = tmp_path / "z.md"
        first = tmp_path / "a.md"
        last.write_text("Last\n", encoding="utf-8")
        first.write_text("Goal — details\n\n", encoding="utf-8")

        assert tuple(documents(tmp_path)) == ((first, "Goal — details\n\n"), (last, "Last\n"))

    def test_invalid_utf8(self, tmp_path: Path) -> None:
        """Report invalid UTF-8 in a discovered Markdown file."""
        (tmp_path / "invalid.md").write_bytes(b"\xff")

        with pytest.raises(UnicodeDecodeError):
            tuple(documents(tmp_path))
