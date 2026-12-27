"""Read instruction fragments and specifications and render AGENTS.md."""

import subprocess  # noqa: S404
from pathlib import Path

from harness_tools.core import write_bytes_atomically
from harness_tools.project import Checkout, read_config


def embedded_specifications(checkout: Checkout) -> str:
    """Render the full text of the selected specifications in configuration order."""
    paths = read_config(checkout).agents_md.embedded_specs
    if not paths:
        return ""

    sections = ["<!--\nThe following specifications are included in full and apply within their stated scopes.\n-->"]
    for path in paths:
        content = (checkout.project_root / path).read_text(encoding="utf-8")
        sections.append(f"<!-- BEGIN SPECIFICATION: {path} -->\n\n{content}\n<!-- END SPECIFICATION: {path} -->")
    return "\n\n".join(sections)


def render_agents_md(checkout: Checkout, fragments: tuple[Path, ...]) -> None:
    """Expand Cog once over all fragments so blocks share the same Python scope."""
    document = "".join(f"\n{path.read_text(encoding='utf-8').strip()}\n" for path in fragments)
    generated = subprocess.run(  # noqa: S603, S607
        ["cog", "-I", str(checkout.harness_root), "-d", "-"],
        cwd=checkout.project_root,
        input=document.encode("utf-8"),
        stdout=subprocess.PIPE,
        check=True,
    )
    destination = checkout.project_root / "AGENTS.md"
    write_bytes_atomically(destination, generated.stdout.rstrip(b"\n") + b"\n")
    destination.chmod(0o644)
