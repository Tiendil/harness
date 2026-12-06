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
- `sync install {specs,workflows,skills}`
- `sync return`
- `lock check`
- `lock record`

## Completion and failure

Successful commands MUST exit with status `0`.
Invalid invocation syntax MUST retain the argument parser's standard diagnostics on stderr and exit status `2`.
Handled operation failures MUST report a diagnostic on stderr and exit with status `1`.
A generation command that fails because an external tool exits unsuccessfully MAY instead preserve that tool's exit status without emitting a separate diagnostic.

The `lock check` command MUST report a matching lock and the source count on stdout and exit with status `0`.
When the current source inventory differs from the recorded lock, it MUST report the added, removed, and changed paths on stderr and exit with status `1`.
