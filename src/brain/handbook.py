"""Handbook parser - loads and validates Company_Handbook.md rules."""

from pathlib import Path
from dataclasses import dataclass
import yaml


@dataclass
class HandbookRules:
    """Parsed handbook rules for action classification."""

    simple_actions: list[str]
    sensitive_actions: list[str]
    default_classification: str

    def classify_action(self, action: str) -> str:
        """
        Classify an action as 'simple' or 'sensitive'.

        Args:
            action: The action type to classify (e.g., 'summarize', 'reply')

        Returns:
            'simple' or 'sensitive'
        """
        action_lower = action.lower().strip()

        if action_lower in self.simple_actions:
            return "simple"
        elif action_lower in self.sensitive_actions:
            return "sensitive"
        else:
            return self.default_classification

    def is_simple(self, action: str) -> bool:
        """Check if an action is classified as simple (auto-execute)."""
        return self.classify_action(action) == "simple"

    def is_sensitive(self, action: str) -> bool:
        """Check if an action is classified as sensitive (requires approval)."""
        return self.classify_action(action) == "sensitive"


class HandbookError(Exception):
    """Raised when handbook cannot be loaded or is invalid."""

    pass


def parse_handbook(handbook_path: str | Path) -> HandbookRules:
    """
    Parse the Company_Handbook.md file and extract rules.

    Args:
        handbook_path: Path to Company_Handbook.md

    Returns:
        HandbookRules object with parsed rules

    Raises:
        HandbookError: If handbook is missing, invalid, or malformed
    """
    handbook_path = Path(handbook_path)

    # Check file exists
    if not handbook_path.exists():
        raise HandbookError(f"Handbook not found: {handbook_path}")

    # Read file content
    try:
        content = handbook_path.read_text(encoding="utf-8")
    except OSError as e:
        raise HandbookError(f"Cannot read handbook: {e}")

    # Extract YAML frontmatter
    if not content.startswith("---"):
        raise HandbookError("Handbook missing YAML frontmatter (must start with ---)")

    # Find end of frontmatter
    end_marker = content.find("---", 3)
    if end_marker == -1:
        raise HandbookError("Handbook YAML frontmatter not closed (missing second ---)")

    frontmatter = content[3:end_marker].strip()

    # Parse YAML
    try:
        data = yaml.safe_load(frontmatter)
    except yaml.YAMLError as e:
        raise HandbookError(f"Invalid YAML in handbook frontmatter: {e}")

    if not isinstance(data, dict):
        raise HandbookError("Handbook frontmatter must be a YAML dictionary")

    # Validate required fields
    return validate_handbook_data(data)


def _validate_action_list(data: dict, field_name: str, errors: list[str]) -> None:
    """
    Validate a single action list field.

    Args:
        data: Parsed YAML dictionary
        field_name: Name of the field to validate ('simple_actions' or 'sensitive_actions')
        errors: List to append error messages to
    """
    if field_name not in data:
        errors.append(f"Missing required field: {field_name}")
        return

    value = data[field_name]

    if not isinstance(value, list):
        errors.append(f"{field_name} must be a list")
        return

    if len(value) == 0:
        errors.append(f"{field_name} cannot be empty")
        return

    # Validate each item in the list
    for i, item in enumerate(value):
        if not isinstance(item, str):
            errors.append(f"{field_name}[{i}] must be a string, got {type(item).__name__}")
        elif item.strip() == "":
            errors.append(f"{field_name}[{i}] cannot be an empty string")

    # Check for duplicates within the list
    if all(isinstance(item, str) for item in value):
        normalized = [item.lower().strip() for item in value]
        seen = set()
        duplicates = []
        for item in normalized:
            if item in seen and item not in duplicates:
                duplicates.append(item)
            seen.add(item)
        if duplicates:
            dup_list = ", ".join(duplicates)
            errors.append(f"{field_name} contains duplicate entries: [{dup_list}]")


def validate_handbook_data(data: dict) -> HandbookRules:
    """
    Validate handbook data and return HandbookRules.

    Args:
        data: Parsed YAML dictionary from handbook frontmatter

    Returns:
        HandbookRules object

    Raises:
        HandbookError: If required fields are missing or invalid
    """
    errors = []

    # Validate action lists
    _validate_action_list(data, "simple_actions", errors)
    _validate_action_list(data, "sensitive_actions", errors)

    # Validate default_classification
    if "default_classification" not in data:
        errors.append("Missing required field: default_classification")
    elif not isinstance(data["default_classification"], str):
        errors.append(
            f"default_classification must be a string, got {type(data['default_classification']).__name__}"
        )
    elif data["default_classification"] not in ("simple", "sensitive"):
        errors.append("default_classification must be 'simple' or 'sensitive'")

    # If there are errors at this point, raise them before overlap check
    if errors:
        raise HandbookError("Handbook validation failed: " + "; ".join(errors))

    # Normalize action lists (lowercase)
    simple = [a.lower().strip() for a in data["simple_actions"]]
    sensitive = [a.lower().strip() for a in data["sensitive_actions"]]

    # Check for overlap - this is a validation error (ambiguous rules)
    overlap = set(simple) & set(sensitive)
    if overlap:
        overlap_list = ", ".join(sorted(overlap))
        raise HandbookError(
            f"Handbook validation failed: Actions appear in both simple_actions "
            f"and sensitive_actions: [{overlap_list}]. Each action must be in "
            f"only one list."
        )

    return HandbookRules(
        simple_actions=simple,
        sensitive_actions=sensitive,
        default_classification=data["default_classification"],
    )


def validate_handbook(vault_path: str | Path) -> dict:
    """
    Validate handbook without loading it into HandbookRules.

    Use this function to check handbook validity and get detailed error information.

    Args:
        vault_path: Path to vault root directory

    Returns:
        dict with:
            - 'valid': bool - True if handbook is valid
            - 'errors': list[str] - List of error messages (empty if valid)
            - 'handbook_path': str - Path to the handbook file
    """
    vault_path = Path(vault_path)
    handbook_path = vault_path / "Company_Handbook.md"

    result = {
        "valid": False,
        "errors": [],
        "handbook_path": str(handbook_path),
    }

    try:
        parse_handbook(handbook_path)
        result["valid"] = True
    except HandbookError as e:
        result["errors"].append(str(e))

    return result


def load_handbook(vault_path: str | Path) -> HandbookRules:
    """
    Convenience function to load handbook from vault root.

    Args:
        vault_path: Path to vault root directory

    Returns:
        HandbookRules object
    """
    vault_path = Path(vault_path)
    handbook_path = vault_path / "Company_Handbook.md"
    return parse_handbook(handbook_path)
