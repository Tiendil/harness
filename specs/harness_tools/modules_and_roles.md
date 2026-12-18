# Harness tools modules and roles

## Goal of the document

This document describes the package layout, roles, and dependency rules for the shared harness tools.

## Scope

This specification applies to Python source files under `./harness_tools/` in the shared harness checkout.

## File and package layout

The source layout follows `./specs/programming/modules_and_roles.md`.
Each declared module MUST use a Python package.

The `harness_tools` module MUST use `./harness_tools/` as its source directory.
A declared submodule MUST use the subdirectory of its parent module that matches the final component of its package name.
Each Python file MUST belong to the most specific declared module that contains it.

## Modules

A module MUST own the definitions and behavior specific to its responsibility.

- `harness_tools` owns application startup.
- `harness_tools.agents_md` owns instruction fragment selection and validation, index generation, and rendering of `AGENTS.md`.
- `harness_tools.catalog` owns selection, file mapping, and synchronization of catalog assets.
- `harness_tools.cli` owns the command-line interface, including argument parsing, command dispatch, and process exit status.
- `harness_tools.codex` owns worker preset resolution and generation of Codex configuration and roles.
- `harness_tools.core` owns shared domain-neutral technical functionality.
  It owns `HarnessError`, the root exception for all harness tools.
- `harness_tools.domain` owns shared harness concepts and rules.
- `harness_tools.donna` owns interaction with Donna, including workflow discovery.
- `harness_tools.lock` owns the harness lock input inventory, detects catalog drift, and checks and records `.harness/version.lock`.
- `harness_tools.markdown` owns Markdown file discovery, reading, and section extraction independently of harness-specific document conventions.
- `harness_tools.mise` owns interaction with mise, including discovery of agent-tagged tasks and application of dotfiles.
- `harness_tools.project` owns the harness and target checkout context, the typed harness configuration schema, and its loading and validation. See `./specs/behavior/configuration.md`.
- `harness_tools.specifications` owns discovery of installed specifications and extraction and validation of their metadata.

## Roles

Paths in role placement rules are relative to the source directory of the file's most specific declared module.
Each Python source file MUST have one of the following roles.

- **Domain** — `domain.py` implements the rules and workflows owned by its module.
- **Entities** — `entities.py` defines data types and values that represent its module's concepts.
- **Errors** — A module MUST define its exception classes in `errors.py` at its package root, following `./specs/python/errors.exceptions.md`.
  Harness exceptions MUST use single inheritance.
- **Operations** — `operations.py` implements interactions with the filesystem and external tools.
- **Settings** — `settings.py` defines how its module loads and validates its configuration.
- **Tests** — Python files in the module's `tests` subpackage contain its tests and test support code.
  Harness tools tests MUST use pytest.
  Files with the Tests role MUST follow `./specs/python/libs/pytest.md`.
- **Public** — The `__init__.py` at each declared module's package root defines that module's public Python interface.
  The interface MAY be empty.
- **Private** — All other Python files contain initialization or implementation code for their owning module.

## Permitted module and role pairs

Every declared module MAY contain files with the Public, Private, and Tests roles.
The `catalog`, `core`, `lock`, and `mise` modules MAY also use the Errors role.

The following subpackages of `harness_tools` MAY also contain files with the listed roles.

- `core`, `donna`, and `mise` — Entities and Operations.
- `domain` — Domain and Entities.
- `project` — Entities and Settings.
- `codex` — Domain, Entities, Operations, and Settings.
- `catalog`, `lock`, and `specifications` — Domain, Entities, and Operations.
- `agents_md` and `markdown` — Domain and Operations.

## Dependencies and public interfaces

Dependency rules apply to direct Python imports between files with different roles or owning modules.

### Public interfaces

An import of production code from another module MUST use that module's Public interface.
A Public file that exposes a definition from another file in its own module MUST re-export the definition directly.
A module exposes test helpers to other modules' tests through its `tests` subpackage.

### Role dependencies

Role dependency rules apply when files with different roles belong directly to the same module.
Within that scope, files with any role MAY import files with the Errors or Private role.
Other imports within that scope are allowed only when their direction is listed below.

- Domain — Entities, Operations, and Settings.
- Operations — Entities.
- Settings — Entities and Operations.
- Tests — Domain, Entities, Operations, Public, and Settings.
- Public and Private — Domain, Entities, Operations, and Settings.

### Module kinds

#### Definitions

- **Foundational modules** provide shared technical functionality or foundational harness concepts.
- **Shared-service modules** provide reusable access to project configuration, external tools, and installed specifications.
- **Domain-level modules** implement individual harness capabilities.
- **Coordination modules** coordinate and verify inputs across harness capabilities.
- **Edge modules** own application startup and the command-line interface.

#### Membership

The kinds below are ordered from the highest to the lowest dependency layer.
Names other than `harness_tools` refer to its subpackages.

- Edge — `harness_tools` and `cli`.
- Coordination — `lock`.
- Domain-level — `catalog`, `codex`, and `agents_md`.
- Shared-service — `project`, `mise`, `donna`, and `specifications`.
- Foundational — `core`, `domain`, and `markdown`.

### Module dependencies

Only direct imports from production code count as module dependencies.
A module dependency MUST go to a module of the same kind or a lower kind.
The production layers in `tach.toml` MUST follow the kind membership and order defined above.
Each permitted direct module dependency MUST be declared explicitly in `tach.toml`.
The startup module `harness_tools` MAY depend only on `harness_tools.cli`.
