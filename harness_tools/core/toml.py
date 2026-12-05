"""Read and render TOML documents."""

import datetime
import json
import re
import tomllib
from pathlib import Path
from typing import cast

_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def read_toml(path: Path) -> dict[str, object]:
    """Read TOML values for validation by the caller."""
    with path.open("rb") as source:
        return cast(dict[str, object], tomllib.load(source))


def _as_toml(value: object) -> str:
    match value:
        case str():
            return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
        case bool():
            return "true" if value else "false"
        case int() | float():
            return repr(value)
        case datetime.date() | datetime.time():
            return value.isoformat()
        case list():
            return "[" + ", ".join(_as_toml(item) for item in cast(list[object], value)) + "]"
        case dict():
            items = cast(dict[str, object], value).items()
            return "{ " + ", ".join(f"{_as_toml(key)} = {_as_toml(item)}" for key, item in items) + " }"
        case _:
            raise TypeError(f"Cannot render {type(value).__name__} as TOML")


def render_toml(values: dict[str, object]) -> str:
    """Render TOML-compatible values in mapping order and validate the document."""
    content = "".join(
        f"{key if _BARE_KEY.fullmatch(key) else _as_toml(key)} = {_as_toml(value)}\n" for key, value in values.items()
    )
    tomllib.loads(content)
    return content
