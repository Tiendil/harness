"""Extract metadata from installed specifications."""

from pathlib import Path

from harness_tools.domain import ProjectPath, project_path
from harness_tools.markdown import documents, section_text
from harness_tools.specifications.entities import SpecificationMetadata


def _goal(markdown: str, path: ProjectPath) -> str:
    section = section_text(markdown, "Goal of the document", level=2)
    goal = " ".join(line.strip() for line in (section or "").splitlines() if line.strip())
    if not goal:
        raise ValueError(f"{path}: missing or empty 'Goal of the document' section")
    return goal


def _without_goal_prefix(goal: str, prefixes: tuple[str, ...]) -> str:
    for prefix in prefixes:
        if goal.startswith(prefix):
            return goal.removeprefix(prefix)
    return goal


def metadata(
    project_root: Path, root: Path, goal_prefixes_to_remove: tuple[str, ...] = ()
) -> tuple[SpecificationMetadata, ...]:
    """Read specification goals, requiring a nonempty goal section in each file."""
    prefixes = tuple(sorted(goal_prefixes_to_remove, key=len, reverse=True))
    result = []
    for path, markdown in documents(project_root / root):
        relative = project_path(project_root, path)
        goal = _without_goal_prefix(_goal(markdown, relative), prefixes)
        result.append(SpecificationMetadata(path=relative, goal=goal))
    return tuple(result)
