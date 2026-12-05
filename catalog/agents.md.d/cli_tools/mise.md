### `mise`

Use mise to discover and run project tasks. Project tasks tagged `agent` are available to agents, subject to all other project instructions and task-specific restrictions.

You MUST ask the developer for permission before running any other mise task or directly invoking any project script.
Approved tasks and authorized workflows may run their configured scripts and child tasks; this does not authorize invoking those internals directly or bypassing this rule through a generic runner.
Adding the `agent` tag to any other task requires developer approval.

Run `mise tasks ls --no-global --hidden --tag agent` to inspect tagged task metadata.
Pass task arguments after `--`, for example `mise run <task> -- <arguments>`.

The following tasks are available to agents. This list includes task definitions within this repository and its vendored files:

<!-- [[[cog
from pathlib import Path

import cog

from harness_tools.agents_md import mise_index_lines
from harness_tools.project import discover_checkout

for line in mise_index_lines(discover_checkout(Path.cwd())):
    cog.outl(line)
]]] -->
<!-- [[[end]]] -->
