# Harness

This is my harness constructor.
It provides reusable components for building project-specific harnesses.

Throughout this README, I use two terms:

- **harness repo** — this repo.
- **target repo** — a repo that uses components from the harness repo to construct its own harness.

## How the constructor works

Constructor:

- Copies selected specifications, skills, and workflow fragments.
- Generates `AGENTS.md`, Codex settings, and worker/subagents configurations from shared and project-owned components.
- Provides mise tools for updating harness components and tracking changes in it.

After the harness is initialized, your agents will have a full set of instructions on how to work with your project, which tools to use, which specs to follow, etc.

## Philosophy

- **Unix way** — Prefer tools that "do one thing and do it well".
- **Everything is a code** — Every part of the harness should be defined in human-readable text, configuration, or code.
- **Composition over inheritance** — Provide building blocks that can be combined into harnesses tailored to particular needs.
- **Processes over ad-hoc decisions** — Keep quality consistent by defining, following, and improving repeatable work processes.
- **You don't pay for what you don't use** — There should be no penalty for using only the parts of the harness you need.
- **Quality over all** — When choices are made between quality and speed/tokens/quantity, quality is preferred.
- **Human in the loop** — Work on the target repo is expected to require human attention; it is not a software factory.
- **Copying over linking** — The target repo must be self-sufficient; it should not require the harness repo for ordinary work.
- **Complement, don't constrain** — Shared components should fit into the target repo's own structure and coexist with whatever the project keeps alongside them.
- **Eat your own dog food** — the harness is used as the harness for itself.

## Core concepts

The harness deals with the following entities:

- **AGENTS.md** — instructions that are always present in the context of agents, regardless of compactions, tasks, etc.
- **Specifications** — Markdown documents that describe invariants (what should always be true).
- **Skills** — Instructions for agents on how to perform a particular kind of task.
- **Workflows** — Automated skills that are executed by agents in a deterministic way; look at them as state machines or programs for your agents.
- **Workers** — Configurations for subagents, their roles.

**It is important to understand the differences between Specifications, Skills, and Workflows.**

Skills have two significant problems:

- Agents "randomly" choose whether to use a skill or not.
  This leads to inconsistent results because some changes may be applied by a skill, while others may not.
- Agents execute skills in a non-deterministic way; they may miss/mix/misinterpret steps or rules, which, again, leads to inconsistent results.

To solve these problems, I've introduced two approaches:

- Specifications as collections of invariants/rules that should always be true.
  Harness has tools to explicitly validate whether the code complies with the specifications.
  For that, it uses [depmesh](https://github.com/Tiendil/depmesh) and a currently experimental internal consistency tool.
- Workflows are skills-as-state-machines.
  Agents execute workflows via the [donna](https://github.com/Tiendil/donna) tool — Donna controls execution flow and asks agents to perform actions only when they are required by the workflow.

## Harness structure

### Target repository layout

Here is an example of an installed harness in a Python project that uses the shared meta specifications, the session skill, and a fragment of a Python code-checking workflow.

```text
target/
├── AGENTS.md                           # generated
├── .harness/
│   ├── config.toml                     # project configuration
│   ├── agents.md.d/
│   │   └── environment.md              # project-owned instructions
│   ├── codex/
│   │   └── config.toml                 # project-owned Codex overrides
│   ├── workflows/
│   │   └── polish/python/mypy.md       # copied workflow fragment
│   └── version.lock                    # recorded source inputs
├── .agents/skills/
│   └── session/SKILL.md                # copied skill
├── .codex/
│   ├── config.toml                     # generated
│   └── agents/                        # generated worker role files
├── specs/
│   ├── meta/                          # copied specifications
│   │   ├── content.md
│   │   ├── dictionary.md
│   │   ├── directories.md
│   │   ├── format.md
│   │   └── language.md
│   └── project.md                      # example project-owned specification
├── workflows/                          # project-owned Donna workflows, if used
├── donna.toml                          # project workflow configuration, if used
├── depmesh.toml                        # project dependency relations
├── mise.toml                           # project tasks and bootstrap configuration
├── .miserc.toml                         # mise configuration discovery
├── .gitignore
└── .vendor/shared-harness/              # ignored Harness checkout
```

The basic building blocks are:

- **Text documents** — complete artifacts such as specifications and skill instructions.
- **Text fragments** — small reusable pieces of instructions that can be assembled into `AGENTS.md` and worker roles, or included in workflows.
- **Configuration files** — the choices of which components to use, which files to combine, and where the results should go.

These building blocks reach the target repository in different ways:

- Selected shared specifications, skills, and workflow fragments are copied into local directories, preserving their relative paths.
- `AGENTS.md`, the Codex configuration, and worker role files are generated from shared and project-owned inputs.
- Project-specific configuration, fragments, specifications, skills, and workflows are maintained directly in the project and can live alongside the shared artifacts.
- Shared templates, task definitions, and other assembly inputs remain in the vendored checkout and are used when installing or regenerating the harness.

### Harness source repository layout

This repository holds the shared building blocks and the machinery that assembles them.

```text
harness/
├── agents.md.d/                        # shared AGENTS.md fragments
├── specs/                              # shared specifications
├── .agents/skills/                     # shared skills
├── workflows/                          # shared workflow fragments
├── workers/
│   ├── presets/                       # reusable role configurations
│   ├── descriptions/                  # role descriptions
│   ├── roles/                         # role instructions
│   └── behaviors/                     # reusable behavior instructions
├── .harness/
│   ├── AGENTS.md.tera                  # AGENTS.md template
│   ├── mise.toml                       # shared harness tasks
│   ├── config.toml                     # configuration for this repository
│   ├── codex/config.toml               # shared Codex defaults
│   └── version.lock
├── bin/                                # generation and validation scripts
├── mise.toml
├── .miserc.toml
├── depmesh.toml
├── AGENTS.md
└── .codex/
```

Harness uses the same configuration and generation tasks to assemble its own `AGENTS.md` and Codex files.

### Configuration

The file `.harness/config.toml` in the target repo describes the harness that the project wants to have.

- `[repository]` selects the shared repository and its Git ref.
- `[specifications]`, `skills`, and `[workflows]` select the artifacts to copy. Specifications and workflow fragments also support configurable destination roots.
- `[agents_md]` selects and orders shared and project-owned instruction fragments, explicitly skips unused fragments, and selects specifications to embed in full.
- `[codex]` enables optional shared integrations.
- `[[workers.role]]` selects worker presets or defines project-specific roles.

The target project's `mise.toml` uses the repository selection to bootstrap the shared checkout, and `.miserc.toml` makes the shared and project tasks available to mise.
Project-specific Codex settings are kept separately in `.harness/codex/config.toml`.

<details>
<summary>Example configuration</summary>

The following is an example `.harness/config.toml` for the target layout above.
It uses the current shared fragments and worker presets, and adds a project-owned environment fragment.

```toml
skills = ["session"]

[repository]
url = "https://github.com/Tiendil/harness.git"
ref = "main"

[specifications]
root = "specs"
specs = [
  "meta/content.md",
  "meta/dictionary.md",
  "meta/directories.md",
  "meta/format.md",
  "meta/language.md",
]

[workflows]
root = ".harness/workflows"
fragments = ["polish/python/mypy.md"]

[codex]
enabled_mcp_servers = []

[agents_md]
embedded_specs = ["specs/meta/language.md"]
index_goal_prefixes_to_remove = ["This document describes "]
fragments = [
  ".vendor/shared-harness/agents.md.d/intro.md",
  ".vendor/shared-harness/agents.md.d/primary.md",
  ".vendor/shared-harness/agents.md.d/subagents.md",
  ".harness/agents.md.d/environment.md",
  ".vendor/shared-harness/agents.md.d/principles/intro.md",
  ".vendor/shared-harness/agents.md.d/principles/fundamentals.md",
  ".vendor/shared-harness/agents.md.d/principles/design.md",
  ".vendor/shared-harness/agents.md.d/principles/implementation.md",
  ".vendor/shared-harness/agents.md.d/behavior/intro.md",
  ".vendor/shared-harness/agents.md.d/behavior/reaction_on_developer_commands.md",
  ".vendor/shared-harness/agents.md.d/behavior/ask_developer_when.md",
  ".vendor/shared-harness/agents.md.d/behavior/working_with_text_artifacts.md",
  ".vendor/shared-harness/agents.md.d/behavior/introducing_changes.md",
  ".vendor/shared-harness/agents.md.d/behavior/restrictions/intro.md",
  ".vendor/shared-harness/agents.md.d/behavior/restrictions/project.md",
  ".vendor/shared-harness/agents.md.d/behavior/restrictions/dependencies.md",
  ".vendor/shared-harness/agents.md.d/behavior/restrictions/docker.md",
  ".vendor/shared-harness/agents.md.d/behavior/restrictions/git.md",
  ".vendor/shared-harness/agents.md.d/specifications.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/intro.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/mise.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/donna.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/depmesh.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/ast-grep.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/rg.md",
  ".vendor/shared-harness/agents.md.d/cli_tools/difftastic.md",
]
skipped_fragments = []

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/default.toml"

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/qa_automation.toml"

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/research_document_extractor.toml"

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/research_analysis.toml"

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/reviewer_business.toml"

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/reviewer_technical.toml"

[[workers.role]]
import = ".vendor/shared-harness/workers/presets/reviewer_user_experience.toml"

[[workers.role]]
name = "worker"
description = { file = ".vendor/shared-harness/workers/descriptions/disabled.md" }
fragments = [".vendor/shared-harness/workers/descriptions/disabled.md"]

[[workers.role]]
name = "explorer"
description = { file = ".vendor/shared-harness/workers/descriptions/disabled.md" }
fragments = [".vendor/shared-harness/workers/descriptions/disabled.md"]
```

</details>

### Version lock

The purpose of `.harness/version.lock` is to detect source changes that need to be applied to a project's harness.
It records SHA-256 hashes of the relevant shared and project-owned inputs, including configuration, specifications, instruction fragments, worker presets, templates, and selected shared artifacts.

After applying and reviewing changes, `mise run harness:lock:record` records the current hashes.
`mise run harness:lock:check` recalculates them, reports added, changed, or removed inputs, and fails if they differ from the recorded values.

Commit the lock alongside the copied and generated artifacts.
This repository's CI runs the same check.

## Working with Harness

A project's harness is part of the project and evolves with it.
It defines the project's invariants, including the practices and changes that are acceptable for everyone working on it.

Grow your own harness.
The shared specifications are a starting point for the rules of your particular project.

### Disclaimer

<details>
<summary>Disclaimer</summary>

Currently, no one knows how to work with agents properly, so don't expect this harness to be perfect.
Here are some disclaimers:

- This is a personal harness — it is designed to support my work style and my projects.
  It may not be suitable for your workstyle and your projects.
- This is an experimental project — I try new things and approaches here; some of them may be overengineered, some of them may be wrong.
- This project constantly evolves — It may be broken from time to time, and I still haven't figured out how to write its changelog in a convenient way.

However, despite all of that, I promise to respond to issues and PRs ASAP.

</details>

### Ways to use Harness

There are multiple ways to adopt harness or its parts into your project:

1. Copy parts of it that you need.
   Best choice if you just need a few particular specs.
2. Vendor its `main` branch into your repo.
   It is a good approach for experimentation or small projects.
3. Fork it and vendor the fork into your repo.
   This approach gives you control over harness updates and lets you customize its scripts to your needs.

### Installation

To use individual specifications or other text artifacts, copy the parts you need into your repository.
To use the shared installation and generation tasks, work from the target repository root and follow the steps below.

The setup tasks run in a Unix-like shell and use Git, mise with repository bootstrap and dotfile support, Python 3.11 or newer, rsync, and Cog (the `cog` command from the `cogapp` package).
The shared specification governance instructions also use Depmesh.
If the project has a `donna.toml`, Donna must be installed before generating `AGENTS.md` so its workflow index can be generated.
See [Tools](#tools) for links and the tools needed for optional integrations.
Installation, editing, generation, and review can all be done from the command line.

**1. Prepare the project configuration**

Create `.harness/config.toml` using the [example configuration](#configuration) as a starting point.
The repository URL and ref select what is vendored into the target repo, including a personal fork if you use one.
Create the local instruction fragments referenced by your configuration, such as `.harness/agents.md.d/environment.md`, and an empty or project-specific `.harness/codex/config.toml`.
Configure the project's `depmesh.toml` as described in [Specifications](#specifications), and its `donna.toml` and workflow definitions if you use [Workflows](#workflows).

**2. Configure mise and the vendored checkout**

Add the following to `mise.toml`, merging it with any existing project task definitions.

```toml
[vars]
harness_project_root = "{{ config_root | canonicalize }}"

[bootstrap.repos.".vendor/shared-harness"]
url = '{{ read_toml(path=".harness/config.toml")["repository"]["url"] }}'
ref = '{{ read_toml(path=".harness/config.toml")["repository"]["ref"] }}'
```

Configure `.miserc.toml` to discover the shared harness task file and the target project's configuration.

```toml
override_config_filenames = [
  ".vendor/shared-harness/.harness/mise.toml",
  "mise.toml",
  "mise.local.toml",
]
ignored_config_paths = [".vendor/shared-harness/mise.toml"]
```

Add the following entries to the target project's `.gitignore`.

```gitignore
.vendor/shared-harness/
.session/
```

Load the shared Harness repository into the target checkout.

```bash
mise bootstrap repos apply
```

This uses mise's [repository bootstrap](https://mise.jdx.dev/bootstrap/repos.html) functionality.
If mise asks you to trust a configuration file, review the intended configuration and use `mise trust <path>`.

**3. Install and generate the selected artifacts**

Adjust your selection of shared artifacts and instruction fragments to match the checked-out Harness revision, then run the tasks from your project root.

```bash
mise run harness:specs:install
mise run harness:workflows:install
mise run harness:skills:install
mise run harness:agents.md:generate
mise run harness:codex:generate
mise run harness:codex:roles:generate
```

Review the copied and generated files.
Then record the applied source inputs and check that the lock matches them.

```bash
mise run harness:lock:record
mise run harness:lock:check
```

Commit the project configuration, copied files, generated files, and the source lock to the target repository.
Vendoring gives the setup tasks a local source checkout, and committing the resulting artifacts lets you review exactly what changed when the harness is updated.

A fresh clone of your project has the harness files needed for ordinary development.
The vendored checkout is needed for shared maintenance tasks, regeneration, and integrations that invoke tasks from it, such as the optional Playwright MCP integration.

The combined `mise run harness:initialize` task loads the shared repository, installs selected specifications and workflow fragments, and runs `harness:generate`.
The `harness:generate` task regenerates the instructions and Codex files, installs skills, and checks the source lock.
These tasks check the lock rather than record a new one, so use the individual task sequence above when applying new or changed inputs.

The current task definitions are in [`.harness/mise.toml`](.harness/mise.toml).

## AGENTS.md

The target project's `[agents_md].fragments` configuration is an ordered list of Markdown fragments.
It may combine shared fragments from the vendored checkout with project-owned fragments such as `.harness/agents.md.d/environment.md`.

Every available instruction fragment must be classified exactly once, either in the ordered `fragments` list or in `skipped_fragments`.
When an update adds a shared fragment, decide where it belongs in the project's instructions or whether to skip it.

Edit the source fragments or their selection and regenerate the instructions.

```bash
mise run harness:agents.md:generate
```

The [template](.harness/AGENTS.md.tera) combines the fragments.
Cog also generates the index of specifications and the lists of available agent tasks and Donna workflows from the current project, when the corresponding fragments are included.

The specifications index lists the goals of the Markdown documents under the configured specifications root.
Each specification needs a `Goal of the document` section.
Use `agents_md.embedded_specs` to include selected specifications in `AGENTS.md` in full.

The shared instruction fragments are in [`agents.md.d/`](agents.md.d/).

## Specifications

The target project selects the shared specifications it needs in `[specifications].specs`.
The installation task copies those files into `[specifications].root`, which defaults to `specs/`.

```bash
mise run harness:specs:install
```

The project can write its own specifications alongside the imported ones and compose their requirements as needed.
See the shared [specification conventions](specs/meta/format.md) for how to structure a specification.

[Depmesh](https://github.com/Tiendil/depmesh) connects project artifacts to the specifications that govern them.
Each project maintains its own `depmesh.toml` describing these relationships.
For example, this command in the Harness repository discovers the specification for this README.

```bash
depmesh -p llm dependencies --relation governed_by @/README.md
```

Before working on an artifact, an agent discovers and reads all its governing specifications in full, then uses their requirements to guide and review the work.
See [this repository's Depmesh configuration](depmesh.toml) for an example of the `governed_by` and `governs` relations.

## Skills

The top-level `skills` list in `.harness/config.toml` selects the shared skill directories to copy into `.agents/skills/`.

```bash
mise run harness:skills:install
```

Project-owned skills can live in the same directory.
A skill describes a task in its `SKILL.md` file and may contain supporting files; the agent reads and follows those instructions when its task calls for the skill.

For example, the shared [session skill](.agents/skills/session/SKILL.md) gives agents a convention for keeping task-local temporary files in the project's `.session/` directory.

## Workflows

Projects define their own Donna workflows in Markdown files ending in `.donna.md`.
The project's `donna.toml` tells Donna where to find those workflows and where to maintain session state.

[Donna](https://github.com/Tiendil/donna) follows the defined execution flow, runs configured operations, and asks agents to perform actions when the workflow requires them.
For example, a code-checking workflow can run the project's mise checks, expose failures to an agent for repair, and repeat the checks against the resulting changes.

The shared [workflow fragments](workflows/) provide reusable instructions for parts of these workflows.
Choose the fragments in `[workflows].fragments` and copy them to `[workflows].root`, which defaults to `.harness/workflows/`.

```bash
mise run harness:workflows:install
```

A project's Donna workflow can include a shared fragment in its own instructions, for example:

```text
{{ donna.lib.include("@/.harness/workflows/polish/python/mypy.md") }}
```

The project owns its complete workflows and decides when they should run.

## Codex

Harness generates `.codex/config.toml` from the [shared Codex settings](.harness/codex/config.toml) and the target project's `.harness/codex/config.toml`.
Project overrides replace matching top-level values, including whole tables and arrays.

The setting `[codex].enabled_mcp_servers` selects shared MCP integrations to enable.
For example, `enabled_mcp_servers = ["playwright"]` enables the shared browser integration, which uses a temporary Docker container and stores browser artifacts in the project's `.session/playwright/` directory.

Workers are configured with `[[workers.role]]` entries in `.harness/config.toml`.
A role combines a name, a description, and ordered instruction fragments.
Projects can import the shared [worker presets](workers/presets/), override individual preset fields, or define their own roles using local and shared fragments.

The presets include a default worker, QA automation, research document extraction and analysis, and business, technical, and user experience reviewers.
Preset imports and inline file references are relative to the target repository; file references inside a preset are relative to that preset's directory.

Regenerate the Codex configuration and worker role files with:

```bash
mise run harness:codex:generate
mise run harness:codex:roles:generate
```

The role generator writes the configured roles to `.codex/agents/` and removes obsolete generated role files.
Hand-written role files can coexist there, with distinct role names.

## Tools

Choose the tools that support the parts of the harness you want to use.

### Setup and generation

These tools support the shared installation and generation tasks.

- [Git](https://git-scm.com/) — checkout of the shared repository, version control of the installed artifacts, and review of updates.
- [mise](https://mise.jdx.dev/) — repository bootstrap, project tasks, and generation of dotfiles using its [Tera](https://github.com/Keats/tera) template engine.
- [Python](https://docs.python.org/3/) — the helper scripts for validation, worker role generation, and the applied-source lock. The shared specifications also cover Python programming conventions.
- [Cog](https://github.com/nedbat/cog) — generates dynamic sections of `AGENTS.md`, including the specifications index. It is distributed as `cogapp`.
- [rsync](https://rsync.samba.org/) — copies selected shared files into the project and can return edited imported artifacts to the shared checkout.

### Working with agents

The shared agent instructions and integration settings support these tools.

- [Codex](https://github.com/openai/codex) — the coding agent, with generated project configuration and worker roles.
- [Donna](https://github.com/Tiendil/donna) — deterministic execution of project workflows.
- [Depmesh](https://github.com/Tiendil/depmesh) — discovers relationships between artifacts, including which specifications apply.
- [ast-grep](https://github.com/ast-grep/ast-grep) — searches, analyzes, and refactors code using its abstract syntax tree.
- [ripgrep](https://github.com/BurntSushi/ripgrep) (`rg`) — fast text and file searches.
- [Difftastic](https://github.com/Wilfred/difftastic) (`difft`) — syntax-aware diffs for reviewing code changes, with [plain diff](https://www.gnu.org/software/diffutils/manual/html_node/) available for exact line-oriented comparison.
- [Playwright MCP](https://github.com/microsoft/playwright-mcp) — optional interactive browser inspection by agents. The shared integration uses [Docker](https://docs.docker.com/) to run it in a temporary container.

The experimental consistency tool mentioned above is internal to my current workflow; there are no public installation instructions for it here.

### Project-specific tools and technologies

These are supported through shared specifications and workflow fragments, and apply when a project adopts the corresponding guidance.

- [Changy](https://github.com/Tiendil/changy) — maintains changelog source files and generates a changelog.
- [PostgreSQL](https://www.postgresql.org/docs/) — shared relational schema and SQL conventions.
- [Pydantic](https://docs.pydantic.dev/latest/) — Python data model and DTO conventions.
- [pytest](https://docs.pytest.org/en/stable/) — Python testing conventions, including mocking with [pytest-mock](https://pytest-mock.readthedocs.io/en/latest/) and [unittest.mock](https://docs.python.org/3/library/unittest.mock.html), and examples using [RESPX](https://github.com/lundberg/respx).
- [TypeScript](https://www.typescriptlang.org/) — conventions for TypeScript tests.
- [Vitest](https://vitest.dev/) — TypeScript/JavaScript test conventions, including DOM-based tests with [jsdom](https://github.com/jsdom/jsdom).
- [mypy](https://mypy-lang.org/) — Python type checking, with a shared workflow fragment for fixing reported issues.
- [Flake8](https://flake8.pycqa.org/en/latest/) — Python linting, with a shared workflow fragment for fixing reported issues.
- [GitHub Actions](https://docs.github.com/en/actions) — CI that executes project-owned checks. This repository's [workflow](.github/workflows/check-harness.yaml) uses [checkout](https://github.com/actions/checkout), [mise-action](https://github.com/jdx/mise-action), and [setup-python](https://github.com/actions/setup-python) to check the applied-source lock.

## Development and updates

<details>
<summary>How I evaluate changes</summary>

I'm a primary user of this harness, so I evaluate each change in practice: has it improved my work or not?

That means the criterion for evaluating changes is highly subjective, and some choices may be wrong.

On the other hand, there is a lack of real-life objective harness benchmarks, and my 20+ years of experience may not be such a bad criterion.

</details>

### In a target repository

Maintain your own instructions, specifications, skills, and workflows in the project, alongside the shared ones.
When a project-specific artifact proves useful in several projects, it can be moved to the shared Harness repository for reuse.

If the vendored checkout is absent in your local clone, first run `mise bootstrap repos apply`.
If you have changed imported specifications or workflow fragments, the `harness:specs:return` task can copy the selected files back into the vendored checkout for review.
Integrate the changes you want to share before reinstalling those files.
The vendored checkout must be clean before mise will update it.

If you use a fork, choose and merge the upstream changes you want to adopt before updating the checkout.
To update the shared checkout, run:

```bash
mise run harness:load
```

Review the changed shared sources and adjust the project's selections, including the classification of any new instruction fragments.

Reapply the selected artifacts and regenerate the outputs using the [installation task sequence](#installation).
Reinstalling copied artifacts refreshes the selected destination files.
Files removed from the selection remain on disk, so decide whether to keep them as project-owned files or remove them.
Review the resulting diff and new files, record the applied-source lock, check it, and commit the changes together.

### In this repository

Harness uses its own harness during development.
Edit the relevant shared content, source fragments, configuration, or worker presets, then regenerate the affected artifacts using the shared tasks.

For example, changes to the shared instructions or worker configuration can be applied with:

```bash
mise run harness:agents.md:generate
mise run harness:codex:generate
mise run harness:codex:roles:generate
```

Review the result, record the applied inputs with `mise run harness:lock:record`, and check them with `mise run harness:lock:check`.
CI runs the same lock check.
The copy tasks have no work to do when the shared repository is itself the target.

See the [shared task definitions](.harness/mise.toml) for the current generation and maintenance commands.

## Reference projects

- [Feeds Fun](https://github.com/Tiendil/feeds.fun) — a self-hosted feed reader with AI-assisted tagging.

## FAQ

### Why a separate repository

I work on multiple projects.
They differ from one another, and so do their harnesses.
The projects and their harnesses share many elements, including requirements, tools, conventions, and processes.
Maintaining and evolving these shared components independently is painful and inefficient, so I placed them in a separate repository to share and evolve them together.
