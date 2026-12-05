"""Tests for selecting and synchronizing catalog files."""

from pathlib import Path

import pytest

from harness_tools.catalog import AssetKind, CatalogFileMapping, CopyDirection, file_pairs, sync_catalog
from harness_tools.project import CatalogPath, Checkout, HarnessConfig, SpecificationsConfig, WorkflowsConfig


class TestFilePairs:
    """Verify configured asset paths and validation."""

    def test_selects_nested_skill_files(self, tmp_path: Path) -> None:
        """Find files below a selected skill directory."""
        checkout = Checkout(harness_root=tmp_path / "source", project_root=tmp_path / "project")
        skill = checkout.harness_root / "catalog/skills/session"
        nested_file = skill / "details/guide.md"
        nested_file.parent.mkdir(parents=True)
        nested_file.write_text("Guide\n", encoding="utf-8")
        main_file = skill / "SKILL.md"
        main_file.write_text("Skill\n", encoding="utf-8")

        assert file_pairs(checkout, HarnessConfig(skills=(CatalogPath("session"),))) == (
            CatalogFileMapping(main_file, checkout.project_root / ".agents/skills/session/SKILL.md"),
            CatalogFileMapping(nested_file, checkout.project_root / ".agents/skills/session/details/guide.md"),
        )

    def test_uses_default_specification_directory(self, tmp_path: Path) -> None:
        """Use the default destination for shared specifications."""
        checkout = Checkout(harness_root=tmp_path / "source", project_root=tmp_path / "project")
        config = HarnessConfig(specifications=SpecificationsConfig(specs=(CatalogPath("example.md"),)))

        assert file_pairs(checkout, config) == (
            CatalogFileMapping(
                checkout.harness_root / "catalog/specs/example.md", checkout.project_root / "specs/example.md"
            ),
        )

    def test_maps_selected_workflow_to_configured_destination(self, tmp_path: Path) -> None:
        """Use the configured workflow directory inside the target checkout."""
        checkout = Checkout(harness_root=tmp_path / "source", project_root=tmp_path / "project")
        config = HarnessConfig(
            workflows=WorkflowsConfig(root=Path("my-workflows"), fragments=(CatalogPath("part.md"),))
        )

        assert file_pairs(checkout, config) == (
            CatalogFileMapping(
                checkout.harness_root / "catalog/workflows/part.md", checkout.project_root / "my-workflows/part.md"
            ),
        )

    def test_rejects_symlink_install_root_outside_project(self, tmp_path: Path) -> None:
        """Reject a relative destination that resolves outside the project."""
        checkout = Checkout(harness_root=tmp_path / "source", project_root=tmp_path / "project")
        checkout.project_root.mkdir()
        (checkout.project_root / "outside").symlink_to(tmp_path, target_is_directory=True)
        config = HarnessConfig(
            specifications=SpecificationsConfig(root=Path("outside"), specs=(CatalogPath("valid.md"),))
        )

        with pytest.raises(ValueError, match="install root must be relative"):
            file_pairs(checkout, config)

    def test_rejects_parent_install_root_outside_project(self, tmp_path: Path) -> None:
        """Reject installation when the configured path escapes the checkout."""
        checkout = Checkout(harness_root=tmp_path / "source", project_root=tmp_path / "project")
        config = HarnessConfig(
            specifications=SpecificationsConfig(root=Path("../outside"), specs=(CatalogPath("valid.md"),))
        )

        with pytest.raises(ValueError, match="install root must be relative"):
            file_pairs(checkout, config)


class TestSyncCatalog:
    """Verify the selected synchronization direction and files."""

    checkout: Checkout
    source: Path

    @pytest.fixture(autouse=True)
    def _prepare_checkout(self, tmp_path: Path) -> None:
        self.checkout = Checkout(harness_root=tmp_path / "source", project_root=tmp_path / "project")
        self.source = self.checkout.harness_root / "catalog/specs"
        self.source.mkdir(parents=True)
        (self.source / "selected.md").write_text("Shared spec\n", encoding="utf-8")
        (self.source / "unselected.md").write_text("Other spec\n", encoding="utf-8")
        config = self.checkout.project_root / ".harness/config.toml"
        config.parent.mkdir(parents=True)
        config.write_text('[specifications]\nspecs = ["selected.md"]\n', encoding="utf-8")

    def test_installs_only_selected_file(self) -> None:
        """Install the selected catalog file into the target checkout."""
        sync_catalog(self.checkout, CopyDirection.INSTALL, (AssetKind.SPECS,))

        specs = self.checkout.project_root / "specs"
        assert (specs / "selected.md").read_text(encoding="utf-8") == "Shared spec\n"
        assert not (specs / "unselected.md").exists()

    def test_returns_edit_to_selected_catalog_file(self) -> None:
        """Return the edited installed file to its canonical source."""
        sync_catalog(self.checkout, CopyDirection.INSTALL, (AssetKind.SPECS,))
        (self.checkout.project_root / "specs/selected.md").write_text("Edited spec\n", encoding="utf-8")

        sync_catalog(self.checkout, CopyDirection.RETURN, (AssetKind.SPECS,))

        assert (self.source / "selected.md").read_text(encoding="utf-8") == "Edited spec\n"
        assert (self.source / "unselected.md").read_text(encoding="utf-8") == "Other spec\n"
