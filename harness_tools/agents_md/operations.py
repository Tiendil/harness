"""Run the AGENTS.md rendering tools."""

import subprocess  # noqa: S404

from harness_tools.mise import apply_dotfile
from harness_tools.project import Checkout


def render_agents_md(checkout: Checkout) -> None:
    """Apply the mise template and expand its Cog blocks in the target checkout."""
    destination = checkout.project_root / "AGENTS.md"
    apply_dotfile(checkout.project_root, destination)
    generated = subprocess.run(  # noqa: S603, S607
        ["cog", "-I", str(checkout.harness_root), "-d", str(destination)],
        cwd=checkout.project_root,
        stdout=subprocess.PIPE,
        check=True,
    )
    destination.write_bytes(generated.stdout.rstrip(b"\n") + b"\n")
