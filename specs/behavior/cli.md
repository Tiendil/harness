# CLI behavior

## Goal of the document

This document describes the command-line interface for the shared harness tools.

## Scope

This specification covers how callers invoke the harness tools and the command forms they use.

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
