"""Tests for Silver tier vault initialization extensions."""

import pytest
from pathlib import Path
import tempfile
import shutil
import sys

# Add project root to path for Windows compatibility
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.vault.init_vault import init_vault, validate_vault, WORKFLOW_FOLDERS


def test_silver_tier_folders_created():
    """Test that Silver tier folders are created during vault initialization."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir) / "test_vault"

        # Initialize vault
        result = init_vault(vault_path)

        # Check that all required folders were created
        expected_folders = [
            "Needs_Action",
            "In_Progress",
            "Pending_Approval",  # Silver Tier: Approval workflow
            "Approved",          # Silver Tier: Approved tasks
            "Done",
            "Logs"
        ]

        for folder in expected_folders:
            folder_path = vault_path / folder
            assert folder_path.exists(), f"Folder {folder} should exist"
            assert folder_path.is_dir(), f"Folder {folder} should be a directory"

        # Check that Silver tier specific folders are in the result
        created_folders = [Path(f).name for f in result["created_folders"]]
        assert "Pending_Approval" in created_folders, "Pending_Approval folder should be created"
        assert "Approved" in created_folders, "Approved folder should be created"

        # Validate vault structure
        validation_result = validate_vault(vault_path)
        assert validation_result["valid"], "Vault should be valid"
        assert len(validation_result["missing_folders"]) == 0, "No folders should be missing"


def test_plan_template_exists():
    """Test that Plan.md template is available for Silver tier."""
    # Check that Plan.md template file exists in the correct location
    templates_dir = Path(__file__).parent.parent.parent / "src/vault/templates"
    plan_template_path = templates_dir / "Plan.md"

    assert templates_dir.exists(), "Templates directory should exist"
    assert plan_template_path.exists(), "Plan.md template should exist"

    # Verify template content has required placeholders
    template_content = plan_template_path.read_text(encoding="utf-8")
    required_placeholders = [
        "TASK_TITLE",
        "SOURCE_TYPE",
        "RECEIVED_TIMESTAMP",
        "ACTION_TYPE",
        "SENSITIVITY_LEVEL",
        "REQUIRES_APPROVAL"
    ]

    for placeholder in required_placeholders:
        assert f"{{{{{placeholder}}}}}" in template_content, f"Template should contain {placeholder} placeholder"


def test_whatsapp_fixtures_exist():
    """Test that WhatsApp dummy test fixtures exist."""
    fixtures_dir = Path(__file__).parent.parent / "fixtures/sample_whatsapp"

    assert fixtures_dir.exists(), "WhatsApp fixtures directory should exist"

    # Check for expected test files
    expected_files = [
        "simple_message.md",
        "sensitive_message.md"
    ]

    for filename in expected_files:
        file_path = fixtures_dir / filename
        assert file_path.exists(), f"WhatsApp test file {filename} should exist"

        # Verify file content structure
        content = file_path.read_text(encoding="utf-8")
        assert "---" in content, "File should have frontmatter"
        assert "source: whatsapp" in content, "File should specify WhatsApp source"
        assert "## Content" in content, "File should have content section"


def test_bronze_functionality_preserved():
    """Test that Bronze tier functionality remains unchanged."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir) / "test_vault"

        # Initialize vault
        result = init_vault(vault_path)

        # Bronze tier folders must still exist
        bronze_folders = [
            "Needs_Action",
            "In_Progress",
            "Done",
            "Logs"
        ]

        for folder in bronze_folders:
            folder_path = vault_path / folder
            assert folder_path.exists(), f"Bronze folder {folder} should still exist"

        # Bronze tier files must still exist
        bronze_files = [
            "Dashboard.md",
            "Company_Handbook.md"
        ]

        for filename in bronze_files:
            file_path = vault_path / filename
            assert file_path.exists(), f"Bronze file {filename} should still exist"


def test_workflow_folders_constant():
    """Test that WORKFLOW_FOLDERS constant includes Silver tier folders."""
    # Verify WORKFLOW_FOLDERS includes both Bronze and Silver folders
    expected_folders = [
        "Needs_Action",
        "In_Progress",
        "Pending_Approval",  # Silver
        "Approved",          # Silver
        "Done",
        "Logs"
    ]

    for folder in expected_folders:
        assert folder in WORKFLOW_FOLDERS, f"WORKFLOW_FOLDERS should include {folder}"

    # Verify no unexpected folders
    assert len(WORKFLOW_FOLDERS) == len(expected_folders), "WORKFLOW_FOLDERS should match expected count"


def test_validation_includes_silver_folders():
    """Test that vault validation checks for Silver tier folders."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir) / "test_vault"

        # Create only Bronze folders (simulate pre-Silver vault)
        bronze_folders = ["Needs_Action", "In_Progress", "Done", "Logs"]
        for folder in bronze_folders:
            (vault_path / folder).mkdir(parents=True)

        # Validation should fail because Silver folders are missing
        validation_result = validate_vault(vault_path)
        assert not validation_result["valid"], "Vault with missing Silver folders should be invalid"

        # Should report missing Silver folders
        missing_folders = validation_result["missing_folders"]
        assert "Pending_Approval" in missing_folders, "Should report missing Pending_Approval folder"
        assert "Approved" in missing_folders, "Should report missing Approved folder"


if __name__ == "__main__":
    # Run tests
    test_silver_tier_folders_created()
    test_plan_template_exists()
    test_whatsapp_fixtures_exist()
    test_bronze_functionality_preserved()
    test_workflow_folders_constant()
    test_validation_includes_silver_folders()

    print("✅ All Silver tier vault initialization tests passed!")