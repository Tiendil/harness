"""Errors in the harness source lock."""

from harness_tools.core import HarnessError


class CatalogDriftError(HarnessError):
    """Selected catalog files and installed copies cannot form a synchronized lock."""
