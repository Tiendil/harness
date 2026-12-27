"""Tests for rendering AGENTS.md with Cog."""

import subprocess  # noqa: S404
from pathlib import Path

import pytest

from harness_tools.agents_md.operations import embedded_specifications, render_agents_md
from harness_tools.agents_md.tests.helpers import use_command
from harness_tools.project import Checkout


class TestEmbeddedSpecifications:
    """Verify the text that a Cog fragment can insert into the instructions."""

    def test_no_specifications(self, tmp_path: Path) -> None:
        """Omit the section header when no files are configured."""
        (tmp_path / ".harness").mkdir()
        (tmp_path / ".harness/config.toml").write_bytes(b"[agents_md]\nfragments = []\n")

        assert embedded_specifications(Checkout(harness_root=tmp_path, project_root=tmp_path)) == ""

    def test_configured_order_and_markers(self, tmp_path: Path) -> None:
        """Read the selected files from the target checkout in the declared order."""
        checkout = Checkout(harness_root=tmp_path / "vendor", project_root=tmp_path)
        (tmp_path / ".harness").mkdir()
        (tmp_path / ".harness/config.toml").write_text(
            '[agents_md]\nfragments = []\nembedded_specs = ["second.md", "first.md"]\n', encoding="utf-8"
        )
        (tmp_path / "second.md").write_bytes(b"Second\n")
        (tmp_path / "first.md").write_bytes(b"First")

        assert embedded_specifications(checkout) == (
            "<!--\nThe following specifications are included in full and apply within their stated scopes.\n-->\n\n"
            "<!-- BEGIN SPECIFICATION: second.md -->\n\nSecond\n\n<!-- END SPECIFICATION: second.md -->\n\n"
            "<!-- BEGIN SPECIFICATION: first.md -->\n\nFirst\n<!-- END SPECIFICATION: first.md -->"
        )


class TestRenderAgentsMd:
    """Verify the Cog invocation and when its result replaces the instructions."""

    def test_expands_ordered_fragments_once(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Send the complete document on stdin from the project root and normalize the result."""
        project = tmp_path / "target checkout"
        project.mkdir()
        checkout = Checkout(harness_root=project / "shared harness", project_root=project)
        intro = project / "intro.md"
        detail = project / "detail.md"
        intro.write_bytes(b"  Intro\n\n")
        detail.write_bytes(b"\nDetail\t")
        use_command(
            tmp_path,
            monkeypatch,
            "cog",
            'printf "%s\\n" "$PWD" "$@" >> invocation\ncat > input\nprintf "\\nExpanded\\n\\n"',
        )

        render_agents_md(checkout, (intro, detail))

        assert (project / "invocation").read_text(encoding="utf-8").splitlines() == [
            str(project),
            "-I",
            str(checkout.harness_root),
            "-d",
            "-",
        ]
        assert (project / "input").read_bytes().rstrip(b"\n") == b"\nIntro\n\nDetail"
        assert (project / "AGENTS.md").read_bytes() == b"\nExpanded\n"

    def test_failure_leaves_previous_output_intact(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """A failing Cog process must not replace the previous output with a partial document."""
        checkout = Checkout(harness_root=tmp_path, project_root=tmp_path)
        fragment = tmp_path / "intro.md"
        fragment.write_bytes(b"Intro")
        destination = tmp_path / "AGENTS.md"
        destination.write_bytes(b"Original\n")
        use_command(tmp_path, monkeypatch, "cog", "echo Partial\nexit 7")

        with pytest.raises(subprocess.CalledProcessError) as error:
            render_agents_md(checkout, (fragment,))

        assert error.value.returncode == 7
        assert destination.read_bytes() == b"Original\n"
