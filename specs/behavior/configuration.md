# Harness configuration

## Goal of the document

This document describes the project configuration accepted by the shared harness tools.

## Scope

This specification applies to `.harness/config.toml`, worker role presets, and configuration loading by the harness tools.

## Loading

Whenever a harness tools operation reads `.harness/config.toml`, it MUST validate all supported configuration fields before using any of them.
This requirement applies even when the operation uses only one configuration section.
The loader MUST supply the specified defaults for omitted optional fields.
Referenced content files and worker presets MUST be resolved by the operation that consumes them.

## Settings

The loader MUST preserve the declared order of configuration arrays.
Each table is optional unless an operation requires it.

The following TOML template defines the configuration fields and their types.
The values shown for optional fields are their defaults.
Comments identify fields that are required when their table is present.

```toml
skills = []  # Array of catalog skill paths.
specs = []   # Legacy array of catalog specification paths.

[specifications]
root = "specs"  # Installation root path.
specs = []      # Array of catalog specification paths.

[workflows]
root = ".harness/workflows"  # Installation root path.
fragments = []              # Array of catalog workflow fragment paths.

[agents_md]
fragments = []                     # Required array of fragment paths.
skipped_fragments = []             # Required array of fragment paths.
embedded_specs = []                # Array of specification paths.
index_goal_prefixes_to_remove = [] # Array of strings.

[codex]
enabled_mcp_servers = []  # Array of non-empty server names.

[workers]
role = []  # Array of worker role tables.

[repository]
url = "<repository URL>"  # Required non-empty string.
ref = "<repository ref>"  # Required non-empty string.
```

The legacy top-level `specs` array supplies the selection when the `specifications` table is omitted.
The `agents_md` table MUST be present for operations that generate `AGENTS.md` or collect its inputs.

Path strings in configuration arrays MUST be non-empty.
Each catalog selection path MUST be relative to its collection and MUST NOT refer to the collection root or contain a `..` component.
Configured installation roots MUST be non-empty relative paths that resolve inside the target checkout.
Catalog synchronization MUST check the containment of each resolved installation root when it uses it.

## Worker roles

Each worker role entry MUST define a complete role or reference a preset using a non-empty `import` file path.
A complete role MUST have a `name`, a `description`, and a `fragments` array of file paths.
The role name MUST start with an ASCII letter or digit and contain only ASCII letters, digits, underscores, or hyphens.
The description MUST be a non-empty string or a table containing a single non-empty `file` path.
A preset MUST contain a complete role definition.
An entry that imports a preset MAY override the entire value of any of the three role fields.
Inline file references, preset imports, and file references in overrides resolve relative to the target checkout.
File references inherited from a preset resolve relative to the preset's directory.
Resolved worker role names MUST be unique.
