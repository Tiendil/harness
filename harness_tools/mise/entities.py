"""Mise task metadata."""

from dataclasses import dataclass
from enum import StrEnum

from harness_tools.domain import ProjectPath


class AgentTaskTag(StrEnum):
    """Mise tags that determine how agents may run a task."""

    AGENT = "agent"
    AGENT_ASK = "agent-ask"


@dataclass(frozen=True, slots=True)
class MiseTask:
    """A mise task discovered in the target checkout."""

    name: str
    description: str
    source: ProjectPath
    tags: frozenset[str]
