"""Hash source files and store harness lock records."""

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import cast

from harness_tools.core import find_files, write_bytes_atomically
from harness_tools.domain import ProjectPath, Sha256Digest
from harness_tools.lock.entities import APPLY_HINT, HarnessLock
from harness_tools.project import LOCK_PATH

_SHA256_DIGEST = re.compile(r"[0-9a-f]{64}")
_RESTORE_HINT = "Restore a valid lock from project history."


def package_sources(harness_root: Path) -> tuple[Path, ...]:
    """List the Python sources used by the vendored runtime."""
    package = harness_root / "harness_tools"
    return tuple(path for path in find_files(package, "*.py") if "tests" not in path.relative_to(package).parts)


def hash_file(path: Path) -> Sha256Digest:
    """Hash a single source file with SHA-256."""
    with path.open("rb") as source:
        return Sha256Digest(hashlib.file_digest(source, "sha256").hexdigest())


def _parse_file_path(name: str) -> ProjectPath:
    path = PurePosixPath(name)
    if "\x00" in name or path.is_absolute() or path.name in ("", "..") or path.as_posix() != name:
        raise ValueError(f"Invalid file path in {LOCK_PATH}: {name!r}. {_RESTORE_HINT}")
    return ProjectPath(name)


def _parse_file_hashes(value: object) -> dict[ProjectPath, Sha256Digest]:
    if not isinstance(value, dict):
        raise ValueError(f"Invalid file hashes in {LOCK_PATH}. {_RESTORE_HINT}")

    hashes: dict[ProjectPath, Sha256Digest] = {}
    for name, digest in cast(dict[str, object], value).items():
        file_path = _parse_file_path(name)
        if not isinstance(digest, str) or not _SHA256_DIGEST.fullmatch(digest):
            raise ValueError(
                f"Invalid file hashes in {LOCK_PATH}: {name!r} must have a lowercase SHA-256 digest. {_RESTORE_HINT}"
            )
        hashes[file_path] = Sha256Digest(digest)
    return hashes


def read_lock(path: Path) -> HarnessLock:
    """Read and validate the complete persisted source inventory."""
    try:
        record = cast(object, json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as error:
        raise ValueError(f"{LOCK_PATH} is missing. {APPLY_HINT}") from error
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"Invalid JSON in {LOCK_PATH}. {_RESTORE_HINT}") from error

    if not isinstance(record, dict):
        raise ValueError(f"Unsupported format in {LOCK_PATH}. {_RESTORE_HINT}")
    lock = cast(dict[str, object], record)
    version = lock.get("format_version")
    if isinstance(version, bool) or not isinstance(version, int) or version != HarnessLock.format_version:
        raise ValueError(f"Unsupported format in {LOCK_PATH}. {_RESTORE_HINT}")

    return HarnessLock(files=_parse_file_hashes(lock.get("files")))


def write_lock(path: Path, lock: HarnessLock) -> None:
    """Write a deterministic harness lock record."""
    record = {"format_version": lock.format_version, "files": lock.files}
    content = json.dumps(record, indent=2, sort_keys=True) + "\n"
    write_bytes_atomically(path, content.encode("utf-8"))
