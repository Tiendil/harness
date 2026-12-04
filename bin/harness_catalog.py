"""Resolve and sync the shared files selected by a checkout."""

import argparse
import subprocess
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any


class AssetKind(StrEnum):
    SPECS = "specs"
    WORKFLOWS = "workflows"
    SKILLS = "skills"


class CopyDirection(StrEnum):
    INSTALL = "install"
    RETURN = "return"


@dataclass(frozen=True, slots=True)
class CatalogSelection:
    source_directory: Path
    installed_directory: Path
    names: tuple[str, ...]

    def files(self) -> Iterator[tuple[Path, Path]]:
        """Yield the catalog and installed paths for each selected file."""
        for name in self.names:
            source = self.source_directory / name
            if source.is_dir():
                for child in sorted(source.rglob("*")):
                    if child.is_file():
                        yield child, self.installed_directory / child.relative_to(self.source_directory)
            else:
                yield source, self.installed_directory / name


def catalog_selections(
    config: dict[str, Any],
    harness_root: Path,
    project_root: Path,
    kinds: Iterable[AssetKind] = tuple(AssetKind),
) -> Iterator[CatalogSelection]:
    """Resolve the same catalog selections for installation, return, and locking."""
    for kind in kinds:
        match kind:
            case AssetKind.SPECS:
                section = config.get("specifications", {})
                names = section.get("specs", []) if "specifications" in config else config.get("specs", [])
                installed_root = section.get("root", "specs")
            case AssetKind.WORKFLOWS:
                section = config.get("workflows", {})
                names = section.get("fragments", [])
                installed_root = section.get("root", ".harness/workflows")
            case AssetKind.SKILLS:
                names = config.get("skills", [])
                installed_root = ".agents/skills"

        if not isinstance(names, list) or any(not isinstance(name, str) or not name.strip() for name in names):
            raise ValueError(f"{kind} selection must be an array of non-empty paths")
        if not names:
            continue
        if not isinstance(installed_root, str) or not installed_root.strip():
            raise ValueError(f"{kind} install root must be a non-empty path")

        for name in names:
            path = Path(name)
            if path.is_absolute() or path == Path(".") or ".." in path.parts:
                raise ValueError(f"{kind} catalog path must be relative to its collection: {name!r}")

        installed_directory = (project_root / installed_root).resolve()
        if Path(installed_root).is_absolute() or not installed_directory.is_relative_to(project_root):
            raise ValueError(f"{kind} install root must be relative to the project checkout: {installed_root!r}")

        yield CatalogSelection(harness_root / "catalog" / kind, installed_directory, tuple(names))


def copy_selection(selection: CatalogSelection, direction: CopyDirection) -> None:
    source, destination = selection.source_directory, selection.installed_directory
    if direction == CopyDirection.RETURN:
        source, destination = destination, source
    if source.resolve() == destination.resolve():
        return

    destination.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "rsync",
            "--archive",
            "--recursive",
            "--relative",
            "--checksum",
            "--itemize-changes",
            "--from0",
            "--files-from=-",
            "--",
            f"{source}/",
            f"{destination}/",
        ],
        input="\0".join(selection.names) + "\0",
        text=True,
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("direction", type=CopyDirection, choices=list(CopyDirection))
    parser.add_argument("kinds", type=AssetKind, choices=list(AssetKind), nargs="+")
    args = parser.parse_args()

    harness_root = Path(__file__).resolve().parents[1]
    project_root = Path.cwd()
    with (project_root / ".harness/config.toml").open("rb") as config_file:
        config = tomllib.load(config_file)
    for selection in catalog_selections(config, harness_root, project_root, args.kinds):
        copy_selection(selection, args.direction)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from error
    except (OSError, ValueError) as error:
        raise SystemExit(f"Could not sync the harness catalog: {error}") from error
