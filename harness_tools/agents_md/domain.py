"""Validate fragment selection and build the shared AGENTS.md indexes."""

import shlex
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from harness_tools.agents_md.operations import render_agents_md
from harness_tools.catalog import validate_installed_inputs
from harness_tools.domain import AssetKind
from harness_tools.donna import workflows
from harness_tools.markdown import files as markdown_files
from harness_tools.mise import MiseTask, tasks_by_tags
from harness_tools.project import AgentsMdConfig, Checkout, HarnessConfig, read_config
from harness_tools.specifications import files as specification_files
from harness_tools.specifications import metadata as specification_metadata


def _validation_failure(errors: list[str]) -> ValueError:
    return ValueError("AGENTS.md fragment validation failed:\n\n" + "\n\n".join(errors))


def _path_list(paths: Iterable[Path]) -> str:
    return "\n".join(f"- {path.as_posix()}" for path in sorted(paths, key=Path.as_posix))


def _validate_fragments(checkout: Checkout, selection: AgentsMdConfig) -> None:
    root = checkout.project_root / selection.root
    resolved_root = root.resolve()
    catalog = (checkout.harness_root / "catalog").resolve()
    accessible = {
        path.relative_to(checkout.project_root)
        for path in markdown_files(root)
        if (resolved := path.resolve()).is_relative_to(resolved_root) and not resolved.is_relative_to(catalog)
    }

    counts = Counter(selection.fragments)
    errors = []

    duplicates = {path for path, count in counts.items() if count > 1}
    if duplicates:
        errors.append(f"Duplicate entries in agents_md.fragments:\n{_path_list(duplicates)}")

    unavailable = counts.keys() - accessible
    if unavailable:
        errors.append(
            f"Configured paths are not accessible Markdown fragments under {selection.root}:\n"
            f"{_path_list(unavailable)}"
        )

    missing = accessible - counts.keys()
    if missing:
        errors.append(f"Missing entries in agents_md.fragments:\n{_path_list(missing)}")

    embedded_fragments = {
        path
        for path in selection.embedded_specs
        if (checkout.project_root / path).resolve().is_relative_to(catalog / AssetKind.AGENTS_MD)
    }
    if embedded_fragments:
        errors.append(f"Catalog fragments in agents_md.embedded_specs:\n{_path_list(embedded_fragments)}")

    if errors:
        raise _validation_failure(errors)


def _template_and_fragments(project_root: Path, selection: AgentsMdConfig) -> tuple[Path, ...]:
    """Resolve the project's rendering template and ordered instruction fragments."""
    return (
        project_root / selection.root / "AGENTS.md.tera",
        *(project_root / path for path in selection.fragments),
    )


def generate(checkout: Checkout) -> None:
    """Validate the fragment selection and regenerate AGENTS.md."""
    config = read_config(checkout)
    selection = config.agents_md
    inputs = _template_and_fragments(checkout.project_root, selection)
    validate_installed_inputs(checkout, config, AssetKind.AGENTS_MD, inputs)
    validate_installed_inputs(checkout, config, AssetKind.SPECS)
    _validate_fragments(checkout, selection)
    sys.stdout.write(f"Validated {len(selection.fragments)} AGENTS.md fragments.\n")
    sys.stdout.flush()
    render_agents_md(checkout)


def input_paths(checkout: Checkout, config: HarnessConfig) -> tuple[Path, ...]:
    """Return the template and project files consumed by AGENTS.md generation."""
    agents_config = config.agents_md
    return (
        *_template_and_fragments(checkout.project_root, agents_config),
        *(checkout.project_root / path for path in agents_config.embedded_specs),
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
