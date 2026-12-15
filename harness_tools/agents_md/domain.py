"""Validate fragment selection and build the shared AGENTS.md indexes."""

import os
import shlex
import sys
import tomllib
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from harness_tools.agents_md.operations import render_agents_md
from harness_tools.catalog import AssetKind, validate_installed_inputs
from harness_tools.donna import workflows
from harness_tools.markdown import files as markdown_files
from harness_tools.mise import MiseTask, tasks_by_tags
from harness_tools.project import CONFIG_PATH, AgentsMdConfig, Checkout, HarnessConfig, read_config
from harness_tools.specifications import files as specification_files
from harness_tools.specifications import metadata as specification_metadata


def _validation_failure(errors: list[str]) -> ValueError:
    return ValueError("AGENTS.md fragment validation failed:\n\n" + "\n\n".join(errors))


def _path_list(paths: Iterable[Path]) -> str:
    return "\n".join(f"- {path.as_posix()}" for path in sorted(paths, key=Path.as_posix))


def _duplicate_errors(selection: AgentsMdConfig) -> list[str]:
    errors = []
    for field, paths in (("fragments", selection.fragments), ("skipped_fragments", selection.skipped_fragments)):
        duplicates = {path for path, count in Counter(paths).items() if count > 1}
        if duplicates:
            errors.append(f"Duplicate entries in agents_md.{field}:\n{_path_list(duplicates)}")
    return errors


def _validate_fragments(checkout: Checkout, selection: AgentsMdConfig) -> None:
    errors = _duplicate_errors(selection)
    roots = [selection.root]
    # pylint: disable-next=fixme
    # TODO: Drop legacy roots when both checkouts use installed AGENTS.md fragments.
    if not selection.shared:
        catalog_fragments = checkout.harness_root / "catalog/agents.md.d"
        catalog_root = Path(os.path.relpath(catalog_fragments, checkout.project_root))
        roots.append(Path("agents.md.d"))
        if any(path.is_relative_to(catalog_root) for path in selection.fragments):
            roots.append(catalog_root)
    accessible = {
        path.relative_to(checkout.project_root)
        for root in roots
        for path in markdown_files(checkout.project_root / root)
    }
    included = set(selection.fragments)
    skipped = set(selection.skipped_fragments)

    overlap = included & skipped
    if overlap:
        errors.append(f"Fragments cannot be both included and skipped:\n{_path_list(overlap)}")

    unavailable = (included | skipped) - accessible
    if unavailable:
        fragment_roots = ", ".join(root.as_posix() for root in roots)
        errors.append(
            "Configured paths are not accessible Markdown fragments under the fragment roots:\n"
            f"{_path_list(unavailable)}\nFragment roots: {fragment_roots}"
        )

    undecided = accessible - included - skipped
    if undecided:
        errors.append(
            "Unclassified fragments require a developer decision:\n"
            f"{_path_list(undecided)}\nAsk the developer whether each path belongs in agents_md.fragments or "
            "agents_md.skipped_fragments. Do not classify new fragments automatically."
        )

    if errors:
        raise _validation_failure(errors)


def generate(checkout: Checkout) -> None:
    """Validate the fragment selection and regenerate AGENTS.md."""
    try:
        config = read_config(checkout)
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise _validation_failure([f"Cannot read {CONFIG_PATH}: {error}"]) from error
    except ValueError as error:
        raise _validation_failure([str(error)]) from error

    selection = config.agents_md
    fragments = (checkout.project_root / path for path in selection.fragments)
    validate_installed_inputs(checkout, config, AssetKind.AGENTS_MD, fragments)
    validate_installed_inputs(checkout, config, AssetKind.SPECS)
    _validate_fragments(checkout, selection)
    sys.stdout.write(
        f"Validated {len(selection.fragments)} included and "
        f"{len(selection.skipped_fragments)} skipped AGENTS.md fragments.\n"
    )
    sys.stdout.flush()
    render_agents_md(checkout)


def input_paths(checkout: Checkout, config: HarnessConfig) -> tuple[Path, ...]:
    """Return the template and project files consumed by AGENTS.md generation."""
    agents_config = config.agents_md
    return (
        checkout.harness_root / ".harness/AGENTS.md.tera",
        *(checkout.project_root / path for path in (*agents_config.fragments, *agents_config.embedded_specs)),
        *specification_files(checkout.project_root, config.specifications.root),
    )


def specification_index_lines(checkout: Checkout) -> tuple[str, ...]:
    """List installed specifications and their goals in path order."""
    config = read_config(checkout)
    agents_config = config.agents_md
    specifications = specification_metadata(
        checkout.project_root, config.specifications.root, agents_config.index_goal_prefixes_to_remove
    )
    return tuple(f"- `{specification.path}` — {specification.goal}" for specification in specifications)


def mise_index_lines(tasks: Iterable[MiseTask], tag: str) -> tuple[str, ...]:
    """Format the tasks with the requested tag in name order."""
    selected = list(tasks_by_tags(tasks, tag))
    selected.sort(key=lambda task: task.name)
    if not selected:
        return (f"No mise tasks are tagged `{tag}` in this repository.",)
    return tuple(
        f"- `{shlex.join(['mise', 'run', task.name])}` — {' '.join(task.description.split())}" for task in selected
    )


def donna_index_lines(checkout: Checkout) -> tuple[str, ...]:
    """Build the Donna workflow instructions in discovery order."""
    available_workflows = workflows(checkout.project_root)
    if available_workflows is None:
        return ("No Donna workflows are configured for this repository.",)

    lines: list[str] = []
    for workflow in available_workflows:
        command = shlex.join(["donna", "-p", "llm", "run", workflow.artifact_id])
        lines.extend(
            (f"#### {workflow.title}", "", f"Run `{command}` to execute the workflow.", "", workflow.content, "")
        )
    return tuple(lines)
