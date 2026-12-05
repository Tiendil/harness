"""Tests for reading and rendering TOML documents."""

import datetime
import tomllib
from pathlib import Path
from typing import cast

import pytest

from harness_tools.core import read_toml, render_toml


class TestReadToml:
    """Verify TOML reading from a selected path."""

    def test_reads_utf8_table(self, tmp_path: Path) -> None:
        """Return the parsed values."""
        path = tmp_path / "input.toml"
        path.write_text('[role]\nname = "Éditeur"\n', encoding="utf-8")

        assert read_toml(path) == {"role": {"name": "Éditeur"}}

    def test_missing_file(self, tmp_path: Path) -> None:
        """Report a missing input file."""
        with pytest.raises(FileNotFoundError):
            read_toml(tmp_path / "missing.toml")

    def test_invalid_toml(self, tmp_path: Path) -> None:
        """Report an unclosed TOML array."""
        path = tmp_path / "input.toml"
        path.write_text("fragments = [\n", encoding="utf-8")

        with pytest.raises(tomllib.TOMLDecodeError):
            read_toml(path)


class TestRenderToml:
    """Verify the serialized representation and supported TOML values."""

    def test_empty_mapping(self) -> None:
        """Render no assignments for an empty mapping."""
        assert render_toml({}) == ""

    @pytest.mark.parametrize(
        "value",
        [
            "",
            'Éditeur ☃ "quoted" \\backslash\n\t\r\b\f\x00\x1f\x7f',
            True,
            False,
            123,
            -42,
            1.25,
            datetime.datetime(2024, 2, 29, 9, 30, 1, 123456),
            datetime.datetime(2024, 2, 29, 9, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=2))),
            datetime.date(2024, 2, 29),
            datetime.time(9, 30, 1, 123456),
            [],
            [1, "two", True, ["nested"]],
            {},
            {"name": "worker", "nested.key": {"with space": [1, 2]}, "": False},
        ],
    )
    def test_round_trips_supported_values(self, value: object) -> None:
        """Preserve the TOML type and value when the rendered document is read."""
        parsed = cast(dict[str, object], tomllib.loads(render_toml({"value": value})))

        assert parsed == {"value": value}
        # Check both directions because bool is a subclass of int.
        assert isinstance(parsed["value"], type(value))
        assert isinstance(value, type(parsed["value"]))

    def test_renders_keys_in_mapping_order(self) -> None:
        """Preserve the caller's order and leave valid bare keys unquoted."""
        values: dict[str, object] = {"zeta": 1, "a key": 2, "A_B-2": 3, "123": 4}

        assert render_toml(values) == 'zeta = 1\n"a key" = 2\nA_B-2 = 3\n123 = 4\n'

    @pytest.mark.parametrize(
        ("key", "rendered_key"),
        [
            ("literal.dot", '"literal.dot"'),
            ("with space", '"with space"'),
            ("", '""'),
            ("Éditeur", '"Éditeur"'),
            ('quote"', '"quote\\""'),
        ],
    )
    def test_quotes_non_bare_keys(self, key: str, rendered_key: str) -> None:
        """Treat non-bare keys as literal names, not table or dotted-key syntax."""
        rendered = render_toml({key: 1})

        assert rendered == f"{rendered_key} = 1\n"
        assert cast(dict[str, object], tomllib.loads(rendered)) == {key: 1}

    def test_renders_nested_tables_as_inline_tables(self) -> None:
        """Retain quoted keys in inline tables, including nested tables."""
        values: dict[str, object] = {"config": {"worker": {"dotted.key": "editor"}}}

        assert render_toml(values) == 'config = { "worker" = { "dotted.key" = "editor" } }\n'

    @pytest.mark.parametrize("value", [None, (1, 2), [None], {"nested": None}])
    def test_rejects_unsupported_values(self, value: object) -> None:
        """Report unsupported values even when they appear in a collection."""
        with pytest.raises(TypeError):
            render_toml({"value": value})

    def test_rejects_invalid_rendered_toml(self) -> None:
        """Reject a time with an offset, which TOML cannot represent by itself."""
        value = datetime.time(9, 30, tzinfo=datetime.timezone.utc)

        with pytest.raises(tomllib.TOMLDecodeError):
            render_toml({"value": value})
