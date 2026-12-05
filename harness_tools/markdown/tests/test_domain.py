"""Tests for finding sections within Markdown documents."""

import pytest

from harness_tools.markdown import section_text


class TestSectionText:
    """Verify heading recognition and section boundaries."""

    @pytest.mark.parametrize("level", [1, 2, 3, 4, 5, 6])
    def test_finds_each_heading_level(self, level: int) -> None:
        """Find headings at every supported level."""
        markdown = f'{"#" * level} Topic\nBody\n'

        assert section_text(markdown, "Topic", level=level) == "Body"

    def test_preserves_lines_and_spaces(self) -> None:
        """Return the section's lines without normalizing their whitespace."""
        markdown = "## Topic\nFirst  \n\n  Second\n## Next\nOther text\n"

        assert section_text(markdown, "Topic", level=2) == "First  \n\n  Second"

    @pytest.mark.parametrize("next_level", [1, 2, 3])
    def test_stops_at_same_or_shallower_heading(self, next_level: int) -> None:
        """Include nested headings and stop before the next surrounding section."""
        expected = "Content\n#### Child\nChild text"
        markdown = f'### Topic\n{expected}\n{"#" * next_level} Next\nOther text\n'

        assert section_text(markdown, "Topic", level=3) == expected

    @pytest.mark.parametrize("fence", ["```", "~~~"])
    def test_ignores_headings_in_fenced_code(self, fence: str) -> None:
        """Ignore a fenced match and a fenced apparent section boundary."""
        before = f"{fence}markdown\n## Topic\nWrong text\n{fence}\n"
        expected = f"Real text\n{fence}\n## Boundary\nExample text\n{fence}\nMore text"
        markdown = f"{before}## Topic\n{expected}\n## Next\nOther text\n"

        assert section_text(markdown, "Topic", level=2) == expected

    @pytest.mark.parametrize(("opening", "invalid_close"), [("````", "```"), ("~~~~", "```")])
    def test_ignores_short_or_different_closing_fence(self, opening: str, invalid_close: str) -> None:
        """Keep ignoring apparent headings until the matching fence closes."""
        markdown = f"{opening}\n{invalid_close}\n## Topic\nWrong text\n{opening}\n## Topic\nReal text"

        assert section_text(markdown, "Topic", level=2) == "Real text"

    def test_supports_indented_heading_with_closing_hashes(self) -> None:
        """Recognize the heading title without its closing markers."""
        markdown = "  ## Topic ## \nBody\n## Next\n"

        assert section_text(markdown, "Topic", level=2) == "Body"

    @pytest.mark.parametrize("boundary", ["##", "## ###"])
    def test_empty_atx_heading_stops_section(self, boundary: str) -> None:
        """Treat an untitled heading at the same level as a section boundary."""
        markdown = f"## Topic\nBody\n{boundary}\nOther text\n"

        assert section_text(markdown, "Topic", level=2) == "Body"

    def test_missing_heading(self) -> None:
        """Return none when the heading exists only at another level."""
        assert section_text("### Topic\nText\n", "Topic", level=2) is None

    def test_empty_section(self) -> None:
        """Distinguish an empty section from a missing section."""
        assert section_text("## Topic\n## Next\nText\n", "Topic", level=2) == ""

    @pytest.mark.parametrize("level", [0, 7])
    def test_invalid_heading_level(self, level: int) -> None:
        """Reject levels outside Markdown's six heading levels."""
        with pytest.raises(ValueError, match="[Ll]evel"):
            section_text("## Topic\nText\n", "Topic", level=level)
