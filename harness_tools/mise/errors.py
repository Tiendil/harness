"""Errors in mise task metadata."""

from harness_tools.core import HarnessError


class InvalidTaskTagsError(HarnessError):
    """Mise returned malformed or ambiguous agent task tags."""
