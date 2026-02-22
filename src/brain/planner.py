"""Plan document generator for Silver tier approval workflow.

This module generates structured Plan.md documents for sensitive tasks
that require human-in-the-loop approval.
"""

from pathlib import Path
from datetime import datetime
import uuid
import re
from typing import Optional

from .classifier import Classification


class PlanGenerator:
    """Generates structured Plan.md documents for approval workflow."""

    def __init__(self, vault_path: Path):
        """Initialize plan generator with vault path."""
        self.vault_path = vault_path
        self.templates_dir = self.vault_path.parent / "src/vault/templates"

    def generate_plan(
        self,
        task_content: str,
        task_path: Path,
        classification: Classification,
    ) -> Optional[Path]:
        """Generate a Plan.md document for a sensitive task.

        Args:
            task_content: Full content of the task file
            task_path: Path to the original task file
            classification: Classification result for the task

        Returns:
            Path to the generated Plan.md file, or None if generation failed
        """
        try:
            # Extract task metadata
            task_metadata = self._extract_task_metadata(task_content)

            # Generate plan content
            plan_content = self._create_plan_content(
                task_metadata=task_metadata,
                classification=classification,
                task_path=task_path,
            )

            # Create plan filename
            plan_filename = self._generate_plan_filename(task_path, classification)
            pending_dir = self.vault_path / "Pending_Approval"
            pending_dir.mkdir(parents=True, exist_ok=True)
            plan_path = pending_dir / plan_filename

            # Write plan file
            plan_path.write_text(plan_content, encoding="utf-8")

            return plan_path

        except Exception as e:
            print(f"Error generating plan for {task_path}: {e}")
            return None

    def _extract_task_metadata(self, task_content: str) -> dict:
        """Extract metadata from task file content."""
        metadata = {
            "subject": "Unknown Task",
            "source": "unknown",
            "timestamp": datetime.now().isoformat(),
            "summary": "No summary available",
        }

        # Extract subject from frontmatter
        subject_match = re.search(r"^subject:\s*(.+)$", task_content, re.MULTILINE | re.IGNORECASE)
        if subject_match:
            metadata["subject"] = subject_match.group(1).strip()

        # Extract source from frontmatter
        source_match = re.search(r"^source:\s*(.+)$", task_content, re.MULTILINE | re.IGNORECASE)
        if source_match:
            metadata["source"] = source_match.group(1).strip()

        # Extract date from frontmatter
        date_match = re.search(r"^date:\s*(.+)$", task_content, re.MULTILINE | re.IGNORECASE)
        if date_match:
            metadata["timestamp"] = date_match.group(1).strip()

        # Extract summary from content
        content_match = re.search(r"## Content\s*\n(.+?)(?=\n---|\n## |$)", task_content, re.DOTALL)
        if content_match:
            content = content_match.group(1).strip()
            # Create a simple summary (first 200 chars)
            metadata["summary"] = content[:200] + "..." if len(content) > 200 else content

        return metadata

    def _create_plan_content(
        self,
        task_metadata: dict,
        classification: Classification,
        task_path: Path,
    ) -> str:
        """Create the Plan.md content using template."""

        # Read template
        template_path = self.templates_dir / "Plan.md"
        if template_path.exists():
            template = template_path.read_text(encoding="utf-8")
        else:
            # Fallback to basic template
            template = self._get_basic_template()

        # Prepare template variables
        plan_vars = {
            "TASK_TITLE": task_metadata["subject"],
            "SOURCE_TYPE": task_metadata["source"],
            "RECEIVED_TIMESTAMP": task_metadata["timestamp"],
            "TASK_SUMMARY": task_metadata["summary"],
            "ACTION_TYPE": classification.action_type,
            "SENSITIVITY_LEVEL": "High" if classification.is_sensitive else "Low",
            "REQUIRES_APPROVAL": "Yes" if classification.requires_approval else "No",
            "ACTION_STEP_1": self._generate_action_step(classification, 1),
            "ACTION_STEP_2": self._generate_action_step(classification, 2),
            "ACTION_STEP_3": self._generate_action_step(classification, 3),
            "RISK_1": self._generate_risk(classification, 1),
            "RISK_2": self._generate_risk(classification, 2),
            "OUTCOME_1": self._generate_outcome(classification, 1),
            "OUTCOME_2": self._generate_outcome(classification, 2),
            "APPROVAL_REASON": classification.approval_reason or classification.reasoning,
            "GENERATED_TIMESTAMP": datetime.now().isoformat(),
            "PLAN_ID": str(uuid.uuid4())[:8],
        }

        # Replace template variables
        plan_content = template
        for key, value in plan_vars.items():
            placeholder = "{{" + key + "}}"
            plan_content = plan_content.replace(placeholder, str(value))

        # Add task file reference
        plan_content += f"\n## Related Task File\n- **Task Path**: `{task_path.name}`\n"

        return plan_content

    def _generate_plan_filename(self, task_path: Path, classification: Classification) -> str:
        """Generate a filename for the plan document."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        task_name = task_path.stem
        action_type = classification.action_type.replace("_", "-")

        return f"plan_{timestamp}_{task_name}_{action_type}.md"

    def _generate_action_step(self, classification: Classification, step_num: int) -> str:
        """Generate an action step based on classification."""
        action_type = classification.action_type

        steps_by_type = {
            "reply": [
                "Draft response email with appropriate tone",
                "Review response content for accuracy",
                "Schedule email for optimal delivery time",
            ],
            "forward": [
                "Identify appropriate recipients for forwarding",
                "Add context/explanation to forwarded message",
                "Review attachments for sensitivity",
            ],
            "external_action": [
                "Verify external service requirements",
                "Prepare necessary data/documentation",
                "Schedule execution during business hours",
            ],
            "send": [
                "Prepare email content and attachments",
                "Review recipient list and CC/BCC fields",
                "Schedule delivery if time-sensitive",
            ],
        }

        default_steps = [
            "Analyze task requirements and constraints",
            "Prepare appropriate response/documentation",
            "Schedule execution and confirm completion",
        ]

        steps = steps_by_type.get(action_type, default_steps)
        step_index = (step_num - 1) % len(steps)
        return steps[step_index]

    def _generate_risk(self, classification: Classification, risk_num: int) -> str:
        """Generate a risk consideration."""
        risks = [
            "Incorrect interpretation of task requirements",
            "Potential data sensitivity or confidentiality issues",
            "Timing constraints may affect response quality",
            "External dependencies may cause delays",
            "Potential communication misunderstandings",
        ]
        risk_index = (risk_num - 1) % len(risks)
        return risks[risk_index]

    def _generate_outcome(self, classification: Classification, outcome_num: int) -> str:
        """Generate an expected outcome."""
        outcomes = [
            "Task completed successfully and documented",
            "Stakeholders receive timely response/update",
            "All necessary approvals and checks completed",
            "Process documented for future reference",
            "System state updated with completion status",
        ]
        outcome_index = (outcome_num - 1) % len(outcomes)
        return outcomes[outcome_index]

    def _get_basic_template(self) -> str:
        """Return a basic Plan.md template if template file not found."""
        return """# Plan: {{TASK_TITLE}}

## Original Task
- **Source**: {{SOURCE_TYPE}}
- **Received**: {{RECEIVED_TIMESTAMP}}
- **Request**: {{TASK_SUMMARY}}

## Classification Result
- **Action Type**: {{ACTION_TYPE}}
- **Sensitivity Level**: {{SENSITIVITY_LEVEL}}
- **Requires Approval**: {{REQUIRES_APPROVAL}}

## Proposed Action Steps
1. {{ACTION_STEP_1}}
2. {{ACTION_STEP_2}}
3. {{ACTION_STEP_3}}

## Risks & Considerations
- {{RISK_1}}
- {{RISK_2}}

## Expected Outcomes
- {{OUTCOME_1}}
- {{OUTCOME_2}}

## Approval Required For
- {{APPROVAL_REASON}}

## Generated By
- **System**: Digital FTE Silver Tier
- **Timestamp**: {{GENERATED_TIMESTAMP}}
- **Plan ID**: {{PLAN_ID}}
---
*This plan was automatically generated for approval review.*
"""


def generate_plan(
    task_content: str,
    task_path: Path,
    classification: Classification,
    vault_path: Path,
) -> Optional[Path]:
    """Convenience function for generating a plan."""
    generator = PlanGenerator(vault_path)
    return generator.generate_plan(task_content, task_path, classification)