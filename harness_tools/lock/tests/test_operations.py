"""Tests for source hashing and lock file persistence."""

import hashlib
import json
from pathlib import Path

import pytest

from harness_tools.domain import ProjectPath
from harness_tools.lock.entities import HarnessLock, Sha256Digest
from harness_tools.lock.operations import hash_file, package_sources, read_lock, write_lock

_FIRST_DIGEST = Sha256Digest(hashlib.sha256(b"first").hexdigest())
_SECOND_DIGEST = Sha256Digest(hashlib.sha256(b"second").hexdigest())


class TestPackageSources:
    """Verify which harness package files become runtime lock inputs."""

    def test_selects_python_source_and_skips_tests(self, tmp_path: Path) -> None:
        """Track the code used by the package without including pytest inputs."""
        package = tmp_path / "harness_tools"
        production = package / "core/operations.py"
        tests = package / "core/tests/test_operations.py"
        for path in (production, tests, package / "README.md"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")

        assert package_sources(tmp_path) == (production,)

    def test_missing_package_directory(self, tmp_path: Path) -> None:
        """Allow a source fixture containing no runtime package."""
        assert not package_sources(tmp_path)


class TestHashFile:
    """Verify the digest used by the manifest."""

    def test_hashes_file_bytes(self, tmp_path: Path) -> None:
        """Hash bytes without decoding or trimming them."""
        path = tmp_path / "input"
        content = b"\x00\xff\n"
        path.write_bytes(content)

        assert hash_file(path) == Sha256Digest(hashlib.sha256(content).hexdigest())

    def test_missing_input(self, tmp_path: Path) -> None:
        """Report a source file that was removed."""
        with pytest.raises(FileNotFoundError):
            hash_file(tmp_path / "missing")


class TestReadLock:
    """Verify lock loading and failure diagnostics."""

    @pytest.mark.parametrize("name", ["source", "../outside.md", "linked/../outside.md", "path with spaces.md"])
    def test_reads_version_one_lock(self, tmp_path: Path, name: str) -> None:
        """Return a recorded lock without normalizing its valid relative paths."""
        path = tmp_path / "version.lock"
        lock = HarnessLock(files={ProjectPath(name): _FIRST_DIGEST})
        write_lock(path, lock)

        assert read_lock(path) == lock

    def test_accepts_empty_file_mapping(self, tmp_path: Path) -> None:
        """Allow a lock with no sources."""
        path = tmp_path / "version.lock"
        lock = HarnessLock(files={})
        write_lock(path, lock)

        assert read_lock(path) == lock

    def test_ignores_unknown_fields(self, tmp_path: Path) -> None:
        """Ignore extra metadata in an otherwise valid version-one lock."""
        path = tmp_path / "version.lock"
        _write_foreign_lock(path, {"format_version": 1, "files": {"source": _FIRST_DIGEST}, "extra": "metadata"})

        assert read_lock(path) == HarnessLock(files={ProjectPath("source"): _FIRST_DIGEST})

    def test_missing_lock(self, tmp_path: Path) -> None:
        """Describe the missing lock so it can be recorded."""
        with pytest.raises(ValueError, match="version.lock is missing"):
            read_lock(tmp_path / "version.lock")

    @pytest.mark.parametrize("content", [b"{", b"\xff"])
    def test_rejects_invalid_json(self, tmp_path: Path, content: bytes) -> None:
        """Report malformed JSON or invalid UTF-8 as an invalid lock document."""
        path = tmp_path / "version.lock"
        # The current writer emits valid UTF-8 JSON, so prepare the damaged artifact directly.
        path.write_bytes(content)

        with pytest.raises(ValueError, match="Invalid JSON"):
            read_lock(path)

    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ([], "Unsupported format"),
            ("value", "Unsupported format"),
            (None, "Unsupported format"),
            ({"files": {}}, "Unsupported format"),
            ({"format_version": 2, "files": {}}, "Unsupported format"),
            ({"format_version": True, "files": {}}, "Unsupported format"),
            ({"format_version": 1.0, "files": {}}, "Unsupported format"),
            ({"format_version": "1", "files": {}}, "Unsupported format"),
            ({"format_version": 1}, "Invalid file hashes"),
            ({"format_version": 1, "files": None}, "Invalid file hashes"),
            ({"format_version": 1, "files": []}, "Invalid file hashes"),
        ],
    )
    def test_rejects_corrupted_lock(self, tmp_path: Path, payload: object, message: str) -> None:
        """Reject legacy or damaged states the current writer cannot produce."""
        path = tmp_path / "version.lock"
        _write_foreign_lock(path, payload)

        with pytest.raises(ValueError, match=message):
            read_lock(path)

    @pytest.mark.parametrize(
        "name",
        [
            "",
            ".",
            "..",
            "/",
            "/source.md",
            "nested/..",
            "../..",
            "nested//source.md",
            "./source.md",
            "nested/./source.md",
            "nested/.",
            "source.md/",
            "with\x00nul.md",
        ],
    )
    def test_rejects_invalid_file_paths(self, tmp_path: Path, name: str) -> None:
        """Reject noncanonical paths and paths that cannot refer to files."""
        path = tmp_path / "version.lock"
        _write_foreign_lock(path, {"format_version": 1, "files": {name: _FIRST_DIGEST}})

        with pytest.raises(ValueError, match="Invalid file path"):
            read_lock(path)

    @pytest.mark.parametrize("digest", [None, 123, [], "", "0" * 63, "0" * 65, "g" * 64, str(_FIRST_DIGEST).upper()])
    def test_rejects_invalid_file_hashes(self, tmp_path: Path, digest: object) -> None:
        """Require a lowercase SHA-256 digest for every file."""
        path = tmp_path / "version.lock"
        _write_foreign_lock(path, {"format_version": 1, "files": {"source": digest}})

        with pytest.raises(ValueError, match="Invalid file hashes"):
            read_lock(path)


class TestWriteLock:
    """Verify that lock serialization is deterministic."""

    def test_key_order_does_not_change_manifest_bytes(self, tmp_path: Path) -> None:
        """Write equal hashes in the same order for equal manifests."""
        path = tmp_path / "version.lock"
        first, second = ProjectPath("first"), ProjectPath("second")
        write_lock(path, HarnessLock(files={second: _SECOND_DIGEST, first: _FIRST_DIGEST}))
        recorded = path.read_bytes()

        write_lock(path, HarnessLock(files={first: _FIRST_DIGEST, second: _SECOND_DIGEST}))

        assert path.read_bytes() == recorded
        assert recorded == (
            '{\n  "files": {\n'
            f'    "first": "{_FIRST_DIGEST}",\n'
            f'    "second": "{_SECOND_DIGEST}"\n'
            '  },\n  "format_version": 1\n}\n'
        ).encode("utf-8")

    def test_records_new_values(self, tmp_path: Path) -> None:
        """Replace the old manifest when a digest changes."""
        path = tmp_path / "version.lock"
        previous = HarnessLock(files={ProjectPath("source"): _FIRST_DIGEST})
        current = HarnessLock(files={ProjectPath("source"): _SECOND_DIGEST})
        write_lock(path, previous)
        write_lock(path, current)

        assert read_lock(path) == current


def _write_foreign_lock(path: Path, payload: object) -> None:
    # The current writer cannot produce malformed records or unknown metadata through its typed interface.
    path.write_text(json.dumps(payload), encoding="utf-8")
