"""Tests for parsing worker roles and applying preset overrides."""

from pathlib import Path

import pytest

from harness_tools.codex.settings import load_worker_roles
from harness_tools.project import (
    AgentsMdConfig,
    CatalogPath,
    Checkout,
    HarnessConfig,
    ImportedWorkerRoleConfig,
    InlineWorkerRoleConfig,
    WorkerRoleName,
    WorkersConfig,
)


@pytest.fixture(name="checkout")
def _checkout(tmp_path: Path) -> Checkout:
    return Checkout(harness_root=tmp_path / "vendor", project_root=tmp_path)


def _config(workers: WorkersConfig) -> HarnessConfig:
    return HarnessConfig(agents_md=AgentsMdConfig(fragments=()), workers=workers)


class TestLoadWorkerRoles:
    """Verify inline roles and preset imports use the same validation."""

    def test_defaults_to_no_roles(self, checkout: Checkout) -> None:
        """Treat the default worker configuration as an empty list."""
        assert not load_worker_roles(checkout, _config(WorkersConfig()))

    def test_maps_only_selected_fragments_in_role_order(self, checkout: Checkout) -> None:
        """Keep a project fragment between shared inputs selected in the opposite order."""
        catalog = Path("vendor/catalog/workers")
        role = InlineWorkerRoleConfig(
            name=WorkerRoleName("editor"),
            description="Editor",
            fragments=(catalog / "roles/editor.md", Path("roles/editor.md"), catalog / "behaviors/common.md"),
        )
        workers = WorkersConfig(
            roles=(role,),
            shared=(CatalogPath("behaviors/common.md"), CatalogPath("roles/editor.md")),
        )

        roles = load_worker_roles(checkout, _config(workers))
        assert len(roles) == 1

        installed = checkout.project_root / ".harness/workers"
        assert roles[0].fragments == (
            installed / "roles/editor.md",
            checkout.project_root / "roles/editor.md",
            installed / "behaviors/common.md",
        )

    def test_keeps_origins_of_preset_and_overridden_fields(self, checkout: Checkout) -> None:
        """Resolve inherited and overridden paths from their own directories."""
        presets = checkout.project_root / "presets"
        presets.mkdir()
        (presets / "editor.toml").write_text(
            'name = "editor"\ndescription = { file = "description.md" }\nfragments = ["base.md"]\n',
            encoding="utf-8",
        )
        workers = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(preset=Path("presets/editor.toml")),
                ImportedWorkerRoleConfig(
                    preset=Path("presets/editor.toml"),
                    name=WorkerRoleName("custom"),
                    fragments=(Path("custom.md"),),
                ),
            ),
        )

        roles = load_worker_roles(checkout, _config(workers))
        assert len(roles) == 2
        original, custom = roles[0], roles[1]

        assert original.name == "editor"
        assert original.description == presets / "description.md"
        assert original.fragments == (presets / "base.md",)
        assert custom.name == "custom"
        assert custom.description == presets / "description.md"
        assert custom.fragments == (checkout.project_root / "custom.md",)

    def test_empty_fragments_override_preset(self, checkout: Checkout) -> None:
        """Keep an explicit empty override and resolve the custom description from the project."""
        presets = checkout.project_root / "presets"
        presets.mkdir()
        (presets / "editor.toml").write_text(
            'name = "editor"\ndescription = "Editor"\nfragments = ["base.md"]\n',
            encoding="utf-8",
        )
        workers = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(
                    preset=Path("presets/editor.toml"),
                    description=Path("description.md"),
                    fragments=(),
                ),
            ),
        )

        roles = load_worker_roles(checkout, _config(workers))
        assert len(roles) == 1
        role = roles[0]

        assert role.description == checkout.project_root / "description.md"
        assert not role.fragments

    def test_rejects_duplicate_effective_names(self, checkout: Checkout) -> None:
        """Detect a collision after applying the second name override."""
        (checkout.project_root / "worker.toml").write_text(
            'name = "worker"\ndescription = "Worker"\nfragments = []\n',
            encoding="utf-8",
        )
        workers = WorkersConfig(
            roles=(
                ImportedWorkerRoleConfig(preset=Path("worker.toml")),
                ImportedWorkerRoleConfig(preset=Path("worker.toml"), name=WorkerRoleName("worker")),
            ),
        )

        with pytest.raises(ValueError, match="Duplicate Codex role name"):
            load_worker_roles(checkout, _config(workers))

    def test_overrides_do_not_bypass_preset_validation(self, checkout: Checkout) -> None:
        """Require a complete role in the imported file before applying overrides."""
        (checkout.project_root / "invalid.toml").write_text('name = "worker"\n', encoding="utf-8")
        workers = WorkersConfig(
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
            load_worker_roles(checkout, _config(workers))
