"""Catalog synchronization errors."""

from harness_tools.core import HarnessError


class InvalidCatalogMappingError(HarnessError):
    """Selected paths cannot be synchronized safely."""
