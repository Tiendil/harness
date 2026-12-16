# Harness specification catalog

## Goal of the document

This document describes where the shared harness maintains reusable specifications and how the harness applies them.

## Scope

This specification applies to the reusable specifications in `./catalog/specs/` and the specification tree of the shared harness checkout.

## Canonical sources and installed copies

The canonical sources of reusable specifications MUST live under `./catalog/specs/`.
The harness MUST install the shared specifications selected in its `.harness/config.toml` at their corresponding paths under `./specs/`.
Installation, editing, and return of these specifications MUST follow the shared catalog synchronization rules in `./specs/behavior/catalog.md`.
Specifications specific to the harness MUST live under `./specs/`.

## Specification roots

For the shared specification directory layout, the logical root of the catalog MUST be `./catalog/`.
In those layout rules, `./specs/` corresponds to `./catalog/specs/`.
The harness code and specification tree MUST follow the applicable specifications under `./specs/`.
When an installed specification governs a reusable specification, the rule MUST cover the catalog source and its installed copy when present.
A specification used solely to govern the catalog MUST be referenced at its canonical path.
