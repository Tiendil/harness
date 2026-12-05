# Harness README

## Goal of the document

This document describes the audience, structure, and content of the Harness README.

## Scope

This specification applies to the root `README.md` in the Harness repository.

## Audience and style

The README MUST address developers who want to understand Harness or adapt it to their own projects.
It SHOULD use Tiendil's first-person voice when describing his experience, motivations, or decisions.
It SHOULD state general principles and definitions directly.
It MUST use plain language and explain unfamiliar concepts as they become relevant.
It SHOULD use short paragraphs and practical examples where they help readers act.
Its claims about setup and use MUST match the current repository and its tooling.
It SHOULD summarize procedures and link to the relevant files or tool documentation for details.

## Structure

The README MUST start with a single h1 containing the project name, followed by introductory prose.
It MUST cover these topics in order.

1. Introduction — what Harness provides and key repository terms.
2. How the constructor works — the operations for assembling and maintaining project-specific harnesses.
3. Philosophy — the principles behind Harness.
4. Core concepts — the five kinds of artifacts and their roles.
5. Harness structure — the target and source repository layouts, building blocks, and configuration.
   - Target repository layout.
   - Harness source repository layout.
   - Configuration.
   - Version lock.
6. Working with Harness — how projects adopt Harness and develop their own practices.
   - Disclaimer.
   - Ways to use Harness.
   - Installation.
7. `AGENTS.md` — how maintainers assemble and update agent instructions.
8. Specifications — how projects select and apply requirements.
9. Skills — how projects add reusable task instructions and agents use them.
10. Workflows — how projects define and run repeatable tasks.
11. Codex — how target projects configure Codex settings and worker roles.
12. Tools — what each supported tool does and when it applies.
13. Development and updates — how changes are evaluated, developed, and applied.
   - How I evaluate changes (collapsed spoiler).
14. Reference projects — where to see Harness in use.
15. FAQ — common questions about Harness.
   - Why a separate repository.

It MAY choose section titles, subsections, and examples that help readers follow that order, subject to the requirements below.

## Required wording

This specification MUST present required README wording in fenced code blocks tagged `markdown`.
Each sentence in a block MUST be on its own source line.
The README MUST reproduce that wording verbatim in the corresponding topic.

## Introduction

```markdown
This is my harness constructor.
It provides reusable components for building project-specific harnesses.

Throughout this README, I use two terms:

- **harness repo** — this repo.
- **target repo** — a repo that uses components from the harness repo to construct its own harness.
```

## How the constructor works

```markdown
Constructor:

- Copies selected specifications, skills, and workflow fragments.
- Generates `AGENTS.md`, Codex settings, and worker/subagents configurations from shared and project-owned components.
- Provides mise tools for updating harness components and tracking changes in it.

After the harness is initialized, your agents will have a full set of instructions on how to work with your project, which tools to use, which specs to follow, etc.
```

## Philosophy

```markdown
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
```

## Core concepts

```markdown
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
```

## Harness structure

The README MUST use the subsection names and order below.

### Target repository layout

The README MUST show a representative directory tree of an installed harness in a target repository using current paths.
It MUST identify where the vendored checkout, project configuration, and local inputs live.
It MUST identify the paths where the target project uses the copied and generated artifacts.

The README MUST explain the roles of the basic building blocks.

- Complete text documents, such as specifications and skill instructions.
- Reusable text fragments for assembling instructions and workflows.
- Configuration files that select inputs and control installation and generation.

It MUST explain how these building blocks are used to assemble a project harness and distinguish the following groups of files.

- Selected shared specifications, skills, and workflow fragments copied into the target repository.
- Generated `AGENTS.md`, Codex configuration, and worker role files built from shared and project-owned inputs.
- Project-owned configuration, instruction fragments, and other local artifacts maintained directly in the target repository.
- Shared templates, task definitions, unselected files, and other source inputs retained in the vendored checkout.

### Harness source repository layout

The README MUST show the shared Harness repository layout using current paths.
It MUST show where the shared artifacts are maintained and which files control generation.

### Configuration

The README MUST explain how `.harness/config.toml` defines the desired harness for the target repository.
It MUST describe the purpose of its configuration groups, including:

- the selected Harness repository and ref.
- selected specifications, skills, and workflow fragments, including configurable copy destinations.
- included and skipped `AGENTS.md` fragments and embedded specifications.
- optional Codex integrations and worker role presets or local role definitions.

It SHOULD explain the relationship to the separately maintained mise configuration and project-specific Codex overrides.
It MUST include a representative `.harness/config.toml` example in a fenced code block tagged `toml` inside a `<details>` block that is collapsed by default.
The example MUST use the current configuration format and agree with the representative target layout.

### Version lock

The README MUST briefly explain that `.harness/version.lock` tracks the applied source inputs to help detect changes that need to be applied to the project's harness.
It MUST explain that the lock records SHA-256 hashes of relevant shared and project-owned source files.
It MUST describe how `harness:lock:record` records the hashes after applying and reviewing changes, and how `harness:lock:check` recalculates them, reports added, changed, or removed inputs, and fails on a mismatch.
It MUST explain that maintainers commit the lock alongside the copied and generated artifacts and that CI uses the same check.

## Working with Harness

The README MUST explain that a project's harness is part of the project and evolves with it.
It MUST explain that the harness defines project invariants, including which practices and changes are acceptable for anyone working on the project.
It MUST encourage readers to grow their own harness and present the shared specifications as a starting point for project rules.
It MUST use the subsection names and order below.

### Disclaimer

The README MUST present the disclaimer in a `<details>` block labeled `Disclaimer` that is collapsed by default.

```markdown
Currently, no one knows how to work with agents properly, so don't expect this harness to be perfect.
Here are some disclaimers:

- This is a personal harness — it is designed to support my work style and my projects.
  It may not be suitable for your workstyle and your projects.
- This is an experimental project — I try new things and approaches here; some of them may be overengineered, some of them may be wrong.
- This project constantly evolves — It may be broken from time to time, and I still haven't figured out how to write its changelog in a convenient way.

However, despite all of that, I promise to respond to issues and PRs ASAP.
```

### Ways to use Harness

```markdown
There are multiple ways to adopt harness or its parts into your project:

1. Copy parts of it that you need.
   Best choice if you just need a few particular specs.
2. Vendor its `main` branch into your repo.
   It is a good approach for experimentation or small projects.
3. Fork it and vendor the fork into your repo.
   This approach gives you control over harness updates and lets you customize its scripts to your needs.
```

### Installation

The README MUST provide installation instructions based on the current project tasks.
It MUST explain how version-controlled instructions, configuration, and procedures support working entirely from the command line.
It MUST explain that vendoring places a Harness source checkout inside the target repository.
It MUST explain that maintainers commit the copied and generated project files so a fresh clone has the Harness files needed for ordinary development.
It MUST explain that keeping those artifacts in version control makes the effects of applying an update visible in the target project's diff.
It MUST describe when shared maintenance or an enabled integration needs the vendored checkout.

## AGENTS.md

The README MUST explain how the target project's `.harness/config.toml` selects and orders shared and project-owned fragments for `AGENTS.md`.
It MUST explain that maintainers change the source fragments or their selection and regenerate `AGENTS.md`.
It MUST describe the generated specifications index and the option to embed selected specifications.

## Specifications

The README MUST explain how a target project selects and copies shared specifications and combines them with its own.
It MUST explain that Depmesh connects artifacts to the specifications that apply to them and that agents read those specifications before working on an artifact.

## Skills

The README MUST explain how a target project chooses and copies shared skills into `.agents/skills/` alongside its own skills.
It MUST explain how an agent uses a skill's instructions when the task calls for that skill.

## Workflows

The README MUST explain that target projects define repeatable tasks as Donna workflows and can include selected shared workflow fragments copied into the target repository.
It MUST explain that Donna follows the workflow's defined steps and requests agent decisions or actions when the workflow calls for them.

## Codex

The README MUST explain how a target project configures Codex settings and worker roles through Harness.

## Tools

The README MUST list all tools Harness directly uses or explicitly supports.
The list MUST cover tools across these sources.

- Shared agent instructions.
- Harness task definitions.
- Integration and CI configuration.
- Tool guidance in specifications, skills, and workflow fragments.

Each entry MUST give a short description of the tool's role and link to its official repository or documentation.
The list MUST explain when each tool applies so developers can identify the tools for the parts they adopt or choose individual tools for their own projects.

## Development and updates

The README MUST begin this section with a `<details>` block labeled `How I evaluate changes` that is collapsed by default.

```markdown
I'm a primary user of this harness, so I evaluate each change in practice: has it improved my work or not?

That means the criterion for evaluating changes is highly subjective, and some choices may be wrong.

On the other hand, there is a lack of real-life objective harness benchmarks, and my 20+ years of experience may not be such a bad criterion.
```

The README MUST explain how target repositories add and maintain their own artifacts alongside the shared ones.
It MUST explain that a project-owned artifact can move to Harness after it proves useful and several projects need to share it.

The README MUST explain how maintainers change Harness source files, refresh the affected generated artifacts, and verify that the source lock reflects the applied inputs.
It MUST explain how maintainers of a target repository update the selected Harness source, reapply their selected shared artifacts, regenerate the outputs, and review and commit the resulting changes.
It MUST explain that maintainers of a personal fork merge chosen upstream changes explicitly.
It SHOULD refer readers to the current project tasks for the commands used in those procedures.

## Reference projects

The README MUST link to projects that use Harness and give each project a one-line description.
It MUST include Feeds Fun as a reference project and describe it as a self-hosted feed reader with AI-assisted tagging. [Feeds Fun repository](https://github.com/Tiendil/feeds.fun)

## FAQ

The README MUST end with a section titled `FAQ` containing the subsections below.

### Why a separate repository

The README MUST explain why Tiendil moved the common parts of his project harnesses into a separate repository.

```markdown
I work on multiple projects.
They differ from one another, and so do their harnesses.
The projects and their harnesses share many elements, including requirements, tools, conventions, and processes.
Maintaining and evolving these shared components independently is painful and inefficient, so I placed them in a separate repository to share and evolve them together.
```
