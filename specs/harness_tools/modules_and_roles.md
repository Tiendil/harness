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
- `harness_tools.domain` owns shared harness concepts and rules.
- `harness_tools.lock` owns the harness lock input inventory, detects catalog drift, and checks and records `.harness/version.lock`.
- `harness_tools.project` owns the harness and target checkout context, the common harness configuration loader, and discovery of the target checkout's agent-tagged mise tasks.

## Roles

Paths in role placement rules are relative to the source directory of the file's most specific declared module.
Each Python source file MUST have one of the following roles.

- **Domain** — `domain.py` implements the rules and workflows owned by its module.
- **Entities** — `entities.py` defines types and values that represent its module's concepts.
- **Operations** — `operations.py` implements interactions with the filesystem and external tools.
- **Settings** — `settings.py` defines how its module loads and validates its configuration.
- **Tests** — Python files under `tests/` contain their owning module's tests and test support code.
  Harness tools tests MUST use pytest.
  Files with the Tests role MUST follow `./specs/python/libs/pytest.md`.
- **Public** — The `__init__.py` at each declared module's package root defines that module's public Python interface.
  The interface MAY be empty.
- **Private** — All other Python files contain initialization or implementation code for their owning module.

## Permitted module and role pairs

Every declared module MAY contain files with the Public, Private, and Tests roles.

The following subpackages of `harness_tools` MAY also contain files with the listed roles.

- `core` — Entities and Operations.
- `domain` — Domain and Entities.
- `project` — Entities, Operations, and Settings.
- `catalog` and `codex` — Domain, Entities, Operations, and Settings.
- `agents_md` and `lock` — Domain, Entities, and Operations.

## Dependencies and public interfaces

Dependency rules apply to direct Python imports between files with different roles or owning modules.

### Public interfaces

An import from another module MUST use that module's Public interface.
A Public file that exposes a definition from another file in its own module MUST re-export the definition directly.

### Role dependencies

Role dependency rules apply when files with different roles belong directly to the same module.
Within that scope, files with any role MAY import files with the Private role.
Other imports within that scope are allowed only when their direction is listed below.

- Domain — Entities, Operations, and Settings.
- Operations — Entities.
- Settings — Entities and Operations.
- Tests — Domain, Entities, Operations, Public, and Settings.
- Public and Private — Domain, Entities, Operations, and Settings.

### Module dependencies

A dependency between modules is allowed only when this specification permits its direction.
Names other than `harness_tools` refer to its subpackages.

- `harness_tools` — `cli`.
- `domain` — `core`.
- `project` — `core` and `domain`.
- `catalog`, `agents_md`, and `codex` — `core`, `domain`, and `project`.
- `lock` — `core`, `domain`, `project`, `catalog`, `agents_md`, and `codex`.
- `cli` — `core`, `domain`, `project`, `catalog`, `agents_md`, `codex`, and `lock`.
