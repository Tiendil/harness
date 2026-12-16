"""Public interface to catalog selection and synchronization."""

from harness_tools.catalog.domain import (
    file_pairs,
    generation_pairs,
    restore_deleted,
    sync_catalog,
    validate_installed_inputs,
)
from harness_tools.catalog.entities import CatalogFileMapping, CopyDirection
from harness_tools.catalog.errors import MissingInstalledFileError

__all__ = [
    "CatalogFileMapping",
    "CopyDirection",
    "MissingInstalledFileError",
    "file_pairs",
    "generation_pairs",
    "restore_deleted",
    "sync_catalog",
    "validate_installed_inputs",
]
