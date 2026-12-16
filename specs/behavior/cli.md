# CLI behavior

## Goal of the document

This document describes the command-line interface for the shared harness tools.

## Scope

This specification covers how callers invoke the harness tools, the command forms they use, and command completion and failure behavior.

## Root command

The `harness:tools` mise task MUST start `python3 -m harness_tools` from the shared harness checkout.
For an operation, the command-line interface MUST require the target checkout as `--project-root` before the command.
Operations that read or write project files MUST resolve project paths from that root.

## Commands

The command-line interface MUST expose the following command forms.

- `generate agents-md`
- `generate codex-config`
- `generate codex-roles`
- `sync install [ARTIFACT ...]`
- `sync return [--restore-deleted] [ARTIFACT ...]`
- `lock check`
- `lock record`

## Catalog operations

Both synchronization commands MUST apply the [shared catalog synchronization rules](catalog.md) to the [configured selections](configuration.md).
With no arguments, `sync install` and `sync return` MUST process the entire configured selection.
With artifact arguments, each command MUST process the union of the requested subsets in one operation.

Each `ARTIFACT` MUST identify a collection, directory, or file by its path relative to the shared harness's `catalog/` directory.
A collection or directory MUST select exactly the configured file pairs below it.
The command MUST reject invalid paths and requests outside the configured selection before writing any file.
For example, with `skills.shared = ["session"]`, `sync return skills/session` includes the entire skill even if it exists only in the target checkout.

`sync return --restore-deleted` MUST fail without writing any files if no paths are supplied.
It MUST reject the entire request if any argument names a collection, a directory, or a file that fails the [restoration conditions](catalog.md#deletion-conflicts).
It MUST recreate each eligible catalog file from the target copy.
For example, `sync return --restore-deleted specs/python/language.md` authorizes restoration of that file alone.

The `generate` commands MUST run independently of synchronization and lock checks.

## Mise tasks

The `harness:install` and `harness:return` mise tasks MUST expose the corresponding synchronization command with the same arguments and defaults.
`harness:generate` MUST generate project outputs without loading the harness, installing content, or checking the lock.
`harness:initialize` MUST load the harness, install selected content, generate outputs, and check the lock in that order.

## Completion and failure

Successful commands MUST exit with status `0`.
Invalid invocation syntax MUST retain the argument parser's standard diagnostics on stderr and exit status `2`.
Handled operation failures MUST report a diagnostic on stderr and exit with status `1`.
A generation command that fails because an external tool exits unsuccessfully MAY instead preserve that tool's exit status without emitting a separate diagnostic.

If synchronization fails its checks, the diagnostic MUST identify the affected paths and the reason for each failure.
If a selected catalog file and its installed copy differ, `lock check` and `lock record` MUST identify both paths and exit with status `1`.
The `lock check` command MUST distinguish differences within file pairs from changes to the recorded source inventory.
When the lock matches, `lock check` MUST report a matching lock and the source count on stdout and exit with status `0`.
When the current source inventory differs from the recorded lock, it MUST report the added, removed, and changed paths on stderr and exit with status `1`.
