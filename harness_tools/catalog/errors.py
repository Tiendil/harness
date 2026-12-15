"""Errors in catalog mappings and installed copies."""

from pathlib import Path

from harness_tools.core import HarnessError


class InvalidCatalogMappingError(HarnessError):
    """Selected paths cannot be synchronized safely."""


class MissingInstalledFileError(HarnessError):
    """A generator requires a selected file that has not been installed."""

    def __init__(self, installed: Path, catalog_path: Path) -> None:
        super().__init__(f"Missing installed copy {installed} of {catalog_path}")
        self.catalog_path = catalog_path
