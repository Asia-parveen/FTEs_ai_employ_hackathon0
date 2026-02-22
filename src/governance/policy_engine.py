"""Gold Tier Governance - Policy Engine
Production-grade policy engine implementation for Gold Tier v2.0.0
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
import json
import fnmatch


logger = logging.getLogger(__name__)


class PolicyAction(Enum):
    ALLOW = "allow"
    DENY = "deny"
    AUDIT = "audit"
    MODIFY = "modify"


class EnforcementPoint(Enum):
    INPUT = "input"
    PROCESSING = "processing"
    OUTPUT = "output"
    ACCESS = "access"


@dataclass
class PolicyRule:
    id: str
    name: str
    description: str
    action: PolicyAction
    enforcement_point: EnforcementPoint
    conditions: Dict[str, Any]  # Condition expressions
    priority: int = 0
    enabled: bool = True
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass
class PolicyEvaluationContext:
    resource: Any
    attributes: Dict[str, Any]
    user_identity: str
    action: str
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class PolicyEvaluationResult:
    rule_id: str
    action: PolicyAction
    allowed: bool
    reason: str
    matched_conditions: List[str]
    timestamp: datetime = field(default_factory=datetime.now)


class PolicyEngine:
    """Core policy engine for governance"""

    def __init__(self):
        self._rules: Dict[str, PolicyRule] = {}
        self._rule_cache = {}
        self._compiled_conditions = {}

    def register_policy_rule(self, rule: PolicyRule) -> None:
        """Register a new policy rule"""
        self._rules[rule.id] = rule
        logger.info(f"Registered policy rule: {rule.id} - {rule.name}")

    def remove_policy_rule(self, rule_id: str) -> bool:
        """Remove a policy rule"""
        if rule_id in self._rules:
            del self._rules[rule_id]
            if rule_id in self._compiled_conditions:
                del self._compiled_conditions[rule_id]
            logger.info(f"Removed policy rule: {rule_id}")
            return True
        return False

    def _evaluate_condition(self, condition: Dict[str, Any], context: PolicyEvaluationContext) -> bool:
        """Evaluate a single condition against the context"""
        try:
            if 'attribute' not in condition or 'operator' not in condition or 'value' not in condition:
                logger.warning(f"Invalid condition format: {condition}")
                return False

            attr_name = condition['attribute']
            operator = condition['operator']
            expected_value = condition['value']

            # Get the actual value from context
            actual_value = self._get_attribute_value(context, attr_name)

            if actual_value is None:
                return False

            # Apply the operator
            if operator == 'equals':
                return actual_value == expected_value
            elif operator == 'not_equals':
                return actual_value != expected_value
            elif operator == 'contains':
                if isinstance(actual_value, list):
                    return expected_value in actual_value
                elif isinstance(actual_value, str):
                    return expected_value in actual_value
                else:
                    return str(expected_value) in str(actual_value)
            elif operator == 'starts_with':
                return str(actual_value).startswith(str(expected_value))
            elif operator == 'ends_with':
                return str(actual_value).endswith(str(expected_value))
            elif operator == 'greater_than':
                return actual_value > expected_value
            elif operator == 'less_than':
                return actual_value < expected_value
            elif operator == 'matches_pattern':
                if isinstance(actual_value, str) and isinstance(expected_value, str):
                    return fnmatch.fnmatch(actual_value, expected_value)
                return False
            else:
                logger.warning(f"Unknown operator: {operator}")
                return False

        except Exception as e:
            logger.error(f"Error evaluating condition {condition}: {str(e)}")
            return False

    def _get_attribute_value(self, context: PolicyEvaluationContext, attr_name: str) -> Any:
        """Extract attribute value from context"""
        # Check in attributes dict first
        if attr_name in context.attributes:
            return context.attributes[attr_name]

        # Check in resource object
        if hasattr(context.resource, attr_name):
            return getattr(context.resource, attr_name)

        # Check special attributes
        if attr_name == 'user_identity':
            return context.user_identity
        elif attr_name == 'action':
            return context.action
        elif attr_name == 'timestamp':
            return context.timestamp

        return None

    async def evaluate_policies(
        self,
        context: PolicyEvaluationContext,
        enforcement_point: EnforcementPoint
    ) -> List[PolicyEvaluationResult]:
        """Evaluate all applicable policies for the given context"""
        results = []

        # Get applicable rules for this enforcement point, sorted by priority
        applicable_rules = [
            rule for rule in self._rules.values()
            if rule.enabled and rule.enforcement_point == enforcement_point
        ]
        applicable_rules.sort(key=lambda r: r.priority, reverse=True)

        for rule in applicable_rules:
            matched_conditions = []
            all_conditions_match = True

            # Evaluate all conditions for this rule
            for condition in rule.conditions:
                if self._evaluate_condition(condition, context):
                    matched_conditions.append(json.dumps(condition))
                else:
                    all_conditions_match = False
                    break

            if all_conditions_match:
                allowed = rule.action in [PolicyAction.ALLOW, PolicyAction.AUDIT, PolicyAction.MODIFY]

                result = PolicyEvaluationResult(
                    rule_id=rule.id,
                    action=rule.action,
                    allowed=allowed,
                    reason=f"Policy rule '{rule.name}' matched",
                    matched_conditions=matched_conditions
                )
                results.append(result)

                # For deny rules, we typically stop evaluation
                if rule.action == PolicyAction.DENY:
                    break

        return results

    async def is_allowed(
        self,
        context: PolicyEvaluationContext,
        enforcement_point: EnforcementPoint
    ) -> bool:
        """Check if an action is allowed based on policies"""
        results = await self.evaluate_policies(context, enforcement_point)

        # If any DENY rule matches, deny the action
        for result in results:
            if result.action == PolicyAction.DENY:
                return False

        # If any ALLOW rule matches (and no DENY rules), allow the action
        for result in results:
            if result.action == PolicyAction.ALLOW:
                return True

        # Default to deny if no rules match
        return False

    def get_policy_summary(self) -> Dict[str, Any]:
        """Get a summary of all registered policies"""
        return {
            'total_rules': len(self._rules),
            'enabled_rules': len([r for r in self._rules.values() if r.enabled]),
            'disabled_rules': len([r for r in self._rules.values() if not r.enabled]),
            'by_enforcement_point': {
                ep.value: len([r for r in self._rules.values() if r.enforcement_point == ep])
                for ep in EnforcementPoint
            },
            'by_action': {
                pa.value: len([r for r in self._rules.values() if r.action == pa])
                for pa in PolicyAction
            }
        }


class ComplianceChecker:
    """Checks compliance with governance policies"""

    def __init__(self, policy_engine: PolicyEngine):
        self.policy_engine = policy_engine
        self._compliance_standards = {}

    def register_compliance_standard(self, name: str, requirements: List[Dict[str, Any]]) -> None:
        """Register a compliance standard with its requirements"""
        self._compliance_standards[name] = requirements
        logger.info(f"Registered compliance standard: {name}")

    async def check_compliance(
        self,
        resource: Any,
        standard_name: str,
        user_identity: str
    ) -> Dict[str, Any]:
        """Check compliance with a specific standard"""
        if standard_name not in self._compliance_standards:
            return {
                'standard': standard_name,
                'compliant': False,
                'errors': [f"Unknown compliance standard: {standard_name}"],
                'details': {}
            }

        requirements = self._compliance_standards[standard_name]
        non_compliant_items = []
        compliant_items = []

        for req in requirements:
            context = PolicyEvaluationContext(
                resource=resource,
                attributes=req.get('attributes', {}),
                user_identity=user_identity,
                action=req.get('action', 'access')
            )

            enforcement_point = EnforcementPoint(req.get('enforcement_point', 'access'))
            is_allowed = await self.policy_engine.is_allowed(context, enforcement_point)

            if req.get('requirement_type') == 'must_allow' and not is_allowed:
                non_compliant_items.append({
                    'requirement': req.get('description', ''),
                    'expected': 'allowed',
                    'actual': 'denied'
                })
            elif req.get('requirement_type') == 'must_deny' and is_allowed:
                non_compliant_items.append({
                    'requirement': req.get('description', ''),
                    'expected': 'denied',
                    'actual': 'allowed'
                })
            else:
                compliant_items.append({
                    'requirement': req.get('description', ''),
                    'status': 'met'
                })

        return {
            'standard': standard_name,
            'compliant': len(non_compliant_items) == 0,
            'compliance_score': len(compliant_items) / len(requirements) if requirements else 1.0,
            'non_compliant_items': non_compliant_items,
            'compliant_items': compliant_items,
            'total_requirements': len(requirements),
            'passed_requirements': len(compliant_items)
        }

    async def get_compliance_report(self, resource: Any, user_identity: str) -> Dict[str, Any]:
        """Generate a comprehensive compliance report"""
        reports = {}
        overall_compliant = True

        for standard_name in self._compliance_standards:
            report = await self.check_compliance(resource, standard_name, user_identity)
            reports[standard_name] = report
            if not report['compliant']:
                overall_compliant = False

        return {
            'timestamp': datetime.now().isoformat(),
            'overall_compliant': overall_compliant,
            'standards_count': len(reports),
            'standards_compliant': sum(1 for report in reports.values() if report['compliant']),
            'reports': reports
        }


class AuditLogger:
    """Logs governance-related events for audit purposes"""

    def __init__(self):
        self._handlers = []
        self._enabled = True

    def add_handler(self, handler: Callable[[Dict[str, Any]], None]) -> None:
        """Add an audit event handler"""
        self._handlers.append(handler)

    def log_event(
        self,
        event_type: str,
        user_identity: str,
        resource: str,
        action: str,
        result: str,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log an audit event"""
        if not self._enabled:
            return

        audit_event = {
            'timestamp': datetime.now().isoformat(),
            'event_type': event_type,
            'user_identity': user_identity,
            'resource': resource,
            'action': action,
            'result': result,
            'details': details or {}
        }

        for handler in self._handlers:
            try:
                handler(audit_event)
            except Exception as e:
                logger.error(f"Error in audit handler: {str(e)}")

    def log_policy_evaluation(
        self,
        rule_id: str,
        user_identity: str,
        resource: str,
        action: str,
        result: PolicyEvaluationResult
    ) -> None:
        """Log a policy evaluation event"""
        self.log_event(
            event_type='POLICY_EVALUATION',
            user_identity=user_identity,
            resource=resource,
            action=action,
            result=result.action.value,
            details={
                'rule_id': rule_id,
                'allowed': result.allowed,
                'reason': result.reason,
                'matched_conditions': result.matched_conditions
            }
        )

    def log_access_attempt(
        self,
        user_identity: str,
        resource: str,
        action: str,
        allowed: bool,
        reason: Optional[str] = None
    ) -> None:
        """Log an access control attempt"""
        self.log_event(
            event_type='ACCESS_ATTEMPT',
            user_identity=user_identity,
            resource=resource,
            action=action,
            result='ALLOWED' if allowed else 'DENIED',
            details={'reason': reason}
        )

    def disable(self) -> None:
        """Temporarily disable audit logging"""
        self._enabled = False

    def enable(self) -> None:
        """Re-enable audit logging"""
        self._enabled = True