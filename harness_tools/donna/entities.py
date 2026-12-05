"""Metadata for Donna workflows."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DonnaWorkflowMetadata:
    """Metadata returned by Donna workflow discovery."""

    artifact_id: str
    title: str
    content: str
