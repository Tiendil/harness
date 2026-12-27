# Harness configuration

## Goal of the document

This document describes the project configuration accepted by the shared harness tools.

## Scope

This specification applies to `.harness/config.toml`, worker role presets, and configuration loading by the harness tools.

## Loading

Whenever a harness tools operation reads `.harness/config.toml`, it MUST validate all supported configuration fields before using any of them.
This requirement applies even when the operation uses only one configuration section.
The loader MUST reject a configuration that omits any required table or field.
The loader MUST reject unknown keys and unexpected value types at every level of the configuration and in worker presets.
Configuration errors MUST identify the affected file.
An error for an unknown key MUST also identify the key and its location in that file.
For the retired keys `specifications.specs` and `workflows.fragments`, the error MUST name the corresponding `shared` field.
The loader MUST supply the specified defaults for omitted optional fields.
Referenced content files and worker presets MUST be resolved by the operation that consumes them.

## Settings

The loader MUST preserve the declared order of configuration arrays.

The following TOML template defines the configuration fields and their types.
The values shown for optional fields are their defaults.
Comments identify required tables and the fields required when a table is present.

```toml
[specifications]
root = "specs"  # Installation root path.
shared = []     # Array of catalog specification file paths.

[workflows]
root = ".harness/workflows"  # Installation root path.
shared = []                 # Array of catalog workflow fragment file paths.

[skills]
root = ".agents/skills"
shared = []  # Array of skill directory paths.

[agents_md]                        # Required.
root = ".harness/agents.md.d"
shared = []                        # Array of catalog instruction fragment paths.
fragments = []                     # Required array of fragment paths in rendering order.
embedded_specs = []                # Specification paths relative to the target checkout.
index_goal_prefixes_to_remove = [] # Array of strings.

[codex]
enabled_mcp_servers = []  # Array of non-empty server names.

[workers]
root = ".harness/workers"
shared = []  # Array of catalog worker file paths.
role = []    # Array of worker role tables.

[repository]
url = "<repository URL>"  # Required non-empty string.
ref = "<repository ref>"  # Required non-empty string.
```

Path strings in configuration arrays MUST be non-empty.

## Catalog selections

The harness MUST use each table's `shared` field to select artifacts for [shared catalog synchronization](catalog.md).
Each table's `root` sets the installation directory in the target checkout.

| Table | Each entry in `shared` | Directory in the shared harness |
| --- | --- | --- |
| `[specifications]` | Specification file | `catalog/specs/` |
| `[workflows]` | Workflow fragment file | `catalog/workflows/` |
| `[skills]` | Skill directory | `catalog/skills/` |
| `[agents_md]` | Instruction fragment | `catalog/agents.md.d/` |
| `[workers]` | Worker file | `catalog/workers/` |

Each selection MUST use paths relative to its catalog directory.
Selection paths MUST NOT be absolute, name the collection root, or contain a `..` component.
Each entry outside `skills.shared` MUST name an individual file.
The loader MUST reject a file selection if it ends in `/` or `/.` or identifies a directory in the catalog or under the installation root.
The loader MUST allow a file path even when the file is absent from either or both locations.
Each entry in `skills.shared` MUST name a directory that directly contains `SKILL.md` in at least one checkout.
Each selected file MUST have the same relative path under its catalog directory and installation root.
Configured roots MUST be non-empty relative paths that resolve inside the target checkout.
Catalog synchronization MUST check the containment of each resolved root when it uses it.

Shared and project-owned files MAY coexist under any installation root.
Neither a file's presence under a root nor a reference to it from a generator selects it for synchronization.

## AGENTS.md generation

The ordered fragments in `agents_md.fragments` form the template for `AGENTS.md`.
`agents_md.fragments` MUST list every Markdown file under `agents_md.root` exactly once, using paths relative to the target checkout.
Generation MUST reject omissions, duplicates, and entries that do not identify a Markdown file under that root.
The generator MUST join the project's fragments in the declared order, trimming surrounding whitespace from each fragment and separating them with a blank line.
It MUST run Cog once on the assembled document so blocks share a Python scope and generated text stays literal.
It MUST replace `AGENTS.md` only after Cog succeeds.

Only `agents_md.shared` determines which files participate in synchronization under this root.
A project MAY use the name of an unselected catalog fragment for a project-owned file.
If both versions are needed, the project MUST give them distinct target paths.

### Embedding specifications

`agents_md.embedded_specs` lists specification paths relative to the target checkout.
The shared `embedded_specs.md` fragment MUST insert the full text of those files in the declared order.
Its position in `agents_md.fragments` determines where the section appears.
The fragment MUST emit no section when the list is empty.
Setting `agents_md.embedded_specs` alone does not insert a section.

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

The `workers.shared` selection covers shared presets, descriptions, and instruction fragments.
Importing a preset MUST NOT implicitly select it or its referenced files for synchronization.
Generation MUST preserve the order of instruction fragments in each resolved role.
Inline role definitions and project overrides MUST remain project-owned.
