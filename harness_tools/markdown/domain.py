"""Extract named sections from Markdown."""

import re
from collections.abc import Iterator

_OPENING_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?=[ \t]|$)(.*)$")
_CLOSING_HEADING = re.compile(r"[ \t]+#+[ \t]*$")


def _fence_after_line(line: str, fence: str | None) -> str | None:
    if fence is not None:
        if re.fullmatch(rf" {{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*", line):
            return None
        return fence
    match = _OPENING_FENCE.match(line)
    return match.group(1) if match is not None else None


def _headings(lines: list[str]) -> Iterator[tuple[int, int, str]]:
    fence: str | None = None
    for index, line in enumerate(lines):
        next_fence = _fence_after_line(line, fence)
        if fence is None and next_fence is None:
            heading = _HEADING.match(line)
            if heading is not None:
                title = _CLOSING_HEADING.sub("", heading.group(2)).strip()
                yield index, len(heading.group(1)), title
        fence = next_fence


def section_text(markdown: str, heading: str, *, level: int) -> str | None:
    """Return the first matching ATX section body, or None if absent.

    Ignore headings inside code fences and stop at the next heading of the same
    or a shallower level. Preserve the section's content lines.
    """
    if not 1 <= level <= 6:
        raise ValueError("Markdown heading level must be between 1 and 6.")

    lines = markdown.splitlines()
    headings = _headings(lines)
    for index, heading_level, title in headings:
        if heading_level == level and title == heading:
            end = next((position for position, depth, _ in headings if depth <= level), len(lines))
            return "\n".join(lines[index + 1 : end])
    return None
