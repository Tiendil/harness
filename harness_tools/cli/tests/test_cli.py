"""Tests for CLI diagnostics derived from a lock comparison."""

import pytest

from harness_tools.cli.cli import _report_lock
from harness_tools.domain import ProjectPath
from harness_tools.lock import LockComparison


class TestReportLock:
    """Verify the status and diagnostics at the lock CLI boundary."""

    def test_matching_lock(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Report the number of sources and return success."""
        comparison = LockComparison(source_count=3, added=(), removed=(), changed=())

        assert _report_lock(comparison) == 0
        captured = capsys.readouterr()
        assert captured.out == ".harness/version.lock matches 3 harness sources.\n"
        assert not captured.err

    def test_stale_lock(self, capsys: pytest.CaptureFixture[str]) -> None:
        """Report each change category on stderr and return failure."""
        comparison = LockComparison(
            source_count=2,
            added=(ProjectPath("new"),),
            removed=(ProjectPath("old"),),
            changed=(ProjectPath("edited"),),
        )

        assert _report_lock(comparison) == 1
        captured = capsys.readouterr()
        assert not captured.out
        assert "Added: new\n" in captured.err
        assert "Removed: old\n" in captured.err
        assert "Changed: edited\n" in captured.err
