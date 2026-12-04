# Harness tools modules and roles

## Goal of the document

This document describes the package layout, roles, and dependency rules for the shared harness tools.

## Scope

This specification applies to Python source files under `./harness_tools/` in the shared harness checkout.

## File and package layout

The source layout follows `./specs/programming/modules_and_roles.md`.
Each declared module MUST use a Python package at its specified path in the shared harness checkout.

## Modules

- `harness_tools` owns application startup and lives at `./harness_tools/`.
- `harness_tools.cli` owns the command-line interface, including argument parsing and command dispatch, and lives at `./harness_tools/cli/`.

## Roles

Each Python source file MUST have one of the following roles.

- **Public** — The `__init__.py` at each declared module's package root defines that module's public Python interface. The interface MAY be empty.
- **Private** — All other Python files contain initialization or implementation code for their owning module.

## Dependencies and public interfaces

Direct Python imports between modules MUST go from `harness_tools` to the Public interface of `harness_tools.cli`.
Within a module, direct imports between roles MUST go from Public to Private.
A Public file that exposes a Private definition MUST re-export it directly.
