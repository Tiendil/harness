# Shared catalog synchronization

## Goal of the document

This document describes how a project installs shared harness content, edits its copies, and returns changes to the catalog.

## Scope

This specification applies to the harness commands that synchronize files, generate project artifacts, and check or record the source lock.
The shared harness checkout follows the same rules when it serves as the target project.

## Ownership

The shared harness maintains the canonical files under `catalog/`.
The [project configuration](configuration.md) selects the files that the project shares with the catalog.
Each selected file pairs a catalog path with an editable path in the target checkout.
Editing an installed copy MUST leave its catalog source unchanged.
Authors MAY edit these copies on a project branch and return their changes to the catalog in one explicit operation.

Project-owned inputs and generated outputs MUST stay outside synchronization in both directions.
The harness MUST use the following resources directly from the shared harness checkout.

- Harness tools
- Shared mise tasks
- The `AGENTS.md` rendering template
- Shared Codex defaults

## File selection

The harness MUST use the same file pairs for installation, return, and lock verification.
It MUST process each pair once, even when selections overlap.
An explicit file selection MUST include the file even if it exists only in the target checkout.

A directory selection MUST include all files under that catalog directory.
It MUST retain previously synchronized pairs whose catalog files have disappeared while their target files remain.
To share a new target file inside a selected directory, the project MUST name the file explicitly in the configuration.
For example, selecting the skill directory `session` leaves a new local file `session/guide.md` project-owned until the project adds `session/guide.md` to `skills.shared`.

## Generation

When a generator uses a file selected for synchronization, it MUST read the installed copy.
It MUST use local edits even when the catalog or recorded lock differs.
If a required copy is missing, generation MUST fail and identify the missing path and how to install it.
Generation MUST leave the catalog, editable inputs, and source lock unchanged.

## Installation and return

Installation copies from the catalog to the target checkout.
Return copies from the target checkout to the catalog.
The harness MUST write to the catalog only on explicit return.
The harness MUST NOT propagate deletions or remove unrelated files in either direction.

A pair was previously synchronized if the target's `.harness/version.lock` records the same content hash for both paths.
That hash is the pair's baseline.
A target path recorded only as a generation input does not establish a baseline.

The harness MUST apply the following rules to every requested pair.

| Current files | Baseline | Install | Return |
| --- | --- | --- | --- |
| Identical | Either | Leave unchanged | Leave unchanged |
| Catalog only | Absent | Create the target copy | Leave unchanged |
| Target only | Absent | Leave unchanged | Create the catalog file |
| Catalog only | Present | Report a deletion conflict | Report a deletion conflict |
| Target only | Present | Report a deletion conflict | Require explicit restoration |
| Both present and different | Present | Replace only if the target matches the baseline | Replace only if the catalog matches the baseline |
| Both present and different | Absent | Report a conflict | Report a conflict |
| Both missing for an explicit selection | Either | Report the missing path | Report the missing path |

If a replacement would overwrite a change to the destination, the harness MUST report a conflict.
The harness MUST check the entire requested selection before writing any file.
It MUST reject conflicting destinations, copies onto the same file, and paths that resolve outside their respective roots.
Any conflict, missing required path, or invalid selection MUST cause the operation to fail without changing any file.
Conflict diagnostics MUST identify both paths and indicate which side changed or that the baseline is unavailable.

## Deletion conflicts

When a previously synchronized catalog file is missing, ordinary return MUST fail while the target copy remains selected.
The developer can resolve the conflict in one of three ways.

- Accept the deletion by removing the target copy, its references, and any explicit selection of that file.
- Keep the target copy project-owned by removing it from the shared selection.
  If a directory still selects the file, narrow that selection.
- Restore the catalog file from the target copy using the [explicit restoration option](cli.md).

Restoration MUST apply only to explicitly named, previously synchronized files that remain selected and exist only in the target checkout.
All other synchronization checks still apply.
If the target copy alone is missing, the developer can recover it from project history or remove it from the selection.

## Source lock

The source lock MUST include both paths and content hashes of each selected pair alongside the other generation inputs.
Checking the lock MUST fail if a pair is missing or differs, or if the current source inventory differs from the recorded inventory.
Recording the lock MUST fail without replacing it if any selected pair is missing or differs.
After a conflict is resolved, `lock record` MUST use the current selection and retire pairs that are no longer selected.
The developer can then verify the new baseline with `lock check` without editing the lock by hand.
Only an explicit lock recording operation MAY update the lock.
