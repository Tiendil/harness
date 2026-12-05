"""Mise task metadata."""

from dataclasses import dataclass

from harness_tools.domain import ProjectPath


@dataclass(frozen=True, slots=True)
class AgentTask:
    """Name, description, and project-relative source of an agent task."""

    name: str
    description: str
    source: ProjectPath
