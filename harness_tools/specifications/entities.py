"""Metadata of installed specifications."""

from dataclasses import dataclass

from harness_tools.domain import ProjectPath


@dataclass(frozen=True, slots=True)
class SpecificationMetadata:
    """Project-relative identity and goal of an installed specification."""

    path: ProjectPath
    goal: str
