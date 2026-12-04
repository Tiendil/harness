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

1. Introduction — what Harness provides and who maintains it.
2. Why a separate repository — common parts across different project harnesses.
3. Philosophy — the principles behind Harness.
4. Working with Harness — how projects adopt Harness and develop their own practices.
5. Base entities — the four kinds of artifacts and their roles.
6. Repository layout — where artifacts live in Harness and in a target repository.
7. `AGENTS.md` — how maintainers assemble and update agent instructions.
8. Specifications — how projects select and apply requirements.
9. Skills — how projects add reusable task instructions and agents use them.
10. Workflows — how projects define and run repeatable tasks.
11. Tools — what each supported tool does and when it applies.
12. Development and updates — how maintainers develop Harness and apply shared changes.
13. Reference projects — where to see Harness in use.

It MAY choose section titles, subsections, and examples that help readers follow that order.

## Required wording

This specification MUST present required README wording in fenced code blocks tagged `markdown`.
Each sentence in a block MUST be on its own source line.
The README MUST reproduce that wording verbatim in the corresponding topic.

## Introduction

The introduction MUST identify Tiendil as the author.
It MUST present Harness as his personal harness for developing software with coding agents.
It MUST explain that Harness provides reusable files for defining project rules and running development processes.
It SHOULD link to [Tiendil's site](https://tiendil.org).

## Why a separate repository

The README MUST explain why Tiendil moved the common parts of his project harnesses into a separate repository.

```markdown
I work on multiple projects.
They differ from one another, and so do their harnesses.
The projects and their harnesses share many elements, including requirements, tools, conventions, and processes.
Maintaining and evolving these shared components independently is painful and inefficient, so I placed them in a separate repository to share and evolve them together.
```

## Philosophy

The README MUST introduce the philosophy using the following list.

```markdown
- **Unix way** — Prefer tools that "do one thing and do it well".
- **Everything is a code** — Every part of the harness should be defined in human-readable text, configuration, or code.
- **Composition over inheritance** — Provide building blocks that can be combined into harnesses tailored to particular needs.
- **Processes over ad-hoc decisions** — Keep quality consistent by defining, following, and improving repeatable work processes.
- **You don't pay for what you don't use** — There should be no penalty for using only the parts of the harness you need.
```

The README MUST explain that a project's harness is part of the project and evolves with it.
It MUST explain that the harness defines project invariants, including which practices and changes are acceptable for anyone working on the project.

The README MUST explain how version-controlled instructions, configuration, and procedures support working entirely from the command line.
It MUST explain how composition makes the applicable rules explicit and avoids a hierarchy of inherited or specialized specifications.
It MUST explain how agreed checks let developers and agents move forward without repeatedly reviewing unchanged files in full.
It MUST describe the options of setting up the full vendored harness, copying individual specifications, or using the tool list to choose individual tools.

## Working with Harness

The README MUST introduce a target repository as a repository that adopts some or all of Harness.
It MUST explain that vendoring places a Harness source checkout inside the target repository.
It MUST explain that the shared setup copies selected files from that checkout and generates project-specific artifacts.
It MUST explain that maintainers commit those files so a fresh clone has the Harness files needed for ordinary development.
It MUST explain that keeping those artifacts in version control makes the effects of applying an update visible in the target project's diff.
It MUST describe when shared maintenance or an enabled integration needs the vendored checkout.

The README MUST encourage readers to grow their own harness and present the shared specifications as a starting point for project rules.
It MUST explain how target repositories add and maintain their own artifacts alongside the shared ones.
It MUST explain that a project-owned artifact can move to Harness after it proves useful and several projects need to share it.
It MUST recommend using a personal fork and merging chosen upstream changes explicitly.

## Base entities

The README MUST introduce the following entities using these definitions.

```markdown
- `AGENTS.md` tells coding agents how to work in a repository.
- A specification is a Markdown document that states requirements for a project.
- A skill packages reusable instructions for a particular kind of task in a directory with a `SKILL.md` file.
- A workflow defines the steps and decisions for carrying out a repeatable task.
```

## Repository layout

The README MUST show the Harness repository layout and a representative target repository layout using current paths.
The Harness layout MUST show where the shared artifacts are maintained and which files control generation.
The target layout MUST show where the vendored checkout, project configuration, and local inputs live.
It MUST identify the paths where the target project uses the copied and generated artifacts.

## AGENTS.md

The README MUST explain how the target project's `.harness/config.toml` selects and orders shared and project-owned fragments for `AGENTS.md`.
It MUST explain that maintainers change the source fragments or their selection and regenerate `AGENTS.md`.
It MUST describe the generated specifications index and the option to embed selected specifications.

## Specifications

The README MUST explain how a target project selects and copies shared specifications alongside its own specifications.
It MUST explain that Depmesh connects artifacts to the specifications that apply to them and that agents read those specifications before working on an artifact.

## Skills

The README MUST explain how a target project chooses and copies shared skills into `.agents/skills/` alongside its own skills.
It MUST explain how an agent uses a skill's instructions when the task calls for that skill.

## Workflows

The README MUST explain that target projects define repeatable tasks as Donna workflows and can include selected shared workflow fragments copied into the target repository.
It MUST explain that Donna follows the workflow's defined steps and requests agent decisions or actions when the workflow calls for them.

## Tools

The README MUST list all tools Harness directly uses or explicitly supports.
The list MUST cover tools across these sources.

- Shared agent instructions.
- Harness task definitions.
- Integration and CI configuration.
- Tool guidance in specifications, skills, and workflow fragments.

Each entry MUST give a short description of the tool's role and link to its official repository or documentation.
The list MUST explain when each tool applies so developers can identify the tools for the parts they adopt.

## Development and updates

The README MUST explain how maintainers change Harness source files, refresh the affected generated artifacts, and verify that the source lock reflects the applied inputs.
It MUST explain how maintainers of a target repository update the selected Harness source, reapply their selected shared artifacts, regenerate the outputs, and review and commit the resulting changes.
It SHOULD refer readers to the current project tasks for the commands used in those procedures.

## Reference projects

The README MUST link to projects that use Harness and give each project a one-line description.
It MUST include Feeds Fun as a reference project and describe it as a self-hosted feed reader with AI-assisted tagging. [Feeds Fun repository](https://github.com/Tiendil/feeds.fun)
