"""Tests for discovering specification files."""

from pathlib import Path

from harness_tools.specifications import files

_ROOT = Path("docs/specs")


class TestFiles:
    """Verify discovery relative to the selected project."""

    def test_uses_configured_root(self, tmp_path: Path) -> None:
        """List only specifications below the project's configured root."""
        directory = tmp_path / _ROOT
        directory.mkdir(parents=True)
        included = directory / "included.md"
        included.write_text("Selected spec", encoding="utf-8")
        (tmp_path / "outside.md").write_text("Unselected", encoding="utf-8")

        assert files(tmp_path, _ROOT) == (included,)

    def test_empty_specifications_root(self, tmp_path: Path) -> None:
        """Return no specifications when the selected directory is absent."""
        assert not files(tmp_path, _ROOT)
