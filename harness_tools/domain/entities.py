"""Shared harness value types."""

from typing import NewType

ProjectPath = NewType("ProjectPath", str)


class HarnessError(Exception):
    """Base exception for failures defined by the harness."""
