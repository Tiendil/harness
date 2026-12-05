"""Tests for parsing worker roles and applying preset overrides."""

from pathlib import Path

import pytest

from harness_tools.codex.settings import load_worker_roles
from harness_tools.project import ImportedWorkerRoleConfig, WorkerRoleName, WorkersConfig


class TestLoadWorkerRoles:
    """Verify inline roles and preset imports use the same validation."""

    def test_defaults_to_no_roles(self, tmp_path: Path) -> None:
        """Treat the default worker configuration as an empty list."""
        assert not load_worker_roles(tmp_path, WorkersConfig())

    def test_keeps_origins_of_preset_and_overridden_fields(self, tmp_path: Path) -> None:
        """Resolve inherited and overridden paths from their own directories."""
        presets = tmp_path / "presets"
        presets.mkdir()
        (presets / "editor.toml").write_text(
            'name = "editor"\ndescription = { file = "description.md" }\nfragments = ["base.md"]\n',
            encoding="utf-8",
        )
        config = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(preset=Path("presets/editor.toml")),
                ImportedWorkerRoleConfig(
                    preset=Path("presets/editor.toml"),
                    name=WorkerRoleName("custom"),
                    fragments=(Path("custom.md"),),
                ),
            ),
        )

        roles = load_worker_roles(tmp_path, config)
        assert len(roles) == 2
        original, custom = roles[0], roles[1]

        assert original.name == "editor"
        assert original.description == presets / "description.md"
        assert original.fragments == (presets / "base.md",)
        assert custom.name == "custom"
        assert custom.description == presets / "description.md"
        assert custom.fragments == (tmp_path / "custom.md",)

    def test_empty_fragments_override_preset(self, tmp_path: Path) -> None:
        """Keep an explicit empty override and resolve the custom description from the project."""
        presets = tmp_path / "presets"
        presets.mkdir()
        (presets / "editor.toml").write_text(
            'name = "editor"\ndescription = "Editor"\nfragments = ["base.md"]\n',
            encoding="utf-8",
        )
        config = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(
                    preset=Path("presets/editor.toml"),
                    description=Path("description.md"),
                    fragments=(),
                ),
            ),
        )

        roles = load_worker_roles(tmp_path, config)
        assert len(roles) == 1
        role = roles[0]

        assert role.description == tmp_path / "description.md"
        assert not role.fragments

    def test_rejects_duplicate_effective_names(self, tmp_path: Path) -> None:
        """Detect a collision after applying the second name override."""
        (tmp_path / "worker.toml").write_text(
            'name = "worker"\ndescription = "Worker"\nfragments = []\n',
            encoding="utf-8",
        )
        config = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(preset=Path("worker.toml")),
                ImportedWorkerRoleConfig(preset=Path("worker.toml"), name=WorkerRoleName("worker")),
            ),
        )

        with pytest.raises(ValueError, match="Duplicate Codex role name"):
            load_worker_roles(tmp_path, config)

    def test_overrides_do_not_bypass_preset_validation(self, tmp_path: Path) -> None:
        """Require a complete role in the imported file before applying overrides."""
        (tmp_path / "invalid.toml").write_text('name = "worker"\n', encoding="utf-8")
        config = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(
                    preset=Path("invalid.toml"),
                    name=WorkerRoleName("worker"),
                    description="Override",
                    fragments=(),
                ),
            ),
        )

        with pytest.raises(ValueError, match="description"):
            load_worker_roles(tmp_path, config)
