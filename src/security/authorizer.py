"""Gold Tier Security - Authorizer
Authorization implementation for Gold Tier v2.0.0
"""

import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import fnmatch


logger = logging.getLogger(__name__)


class Permission(Enum):
    READ = "read"
    WRITE = "write"
    DELETE = "delete"
    EXECUTE = "execute"
    ADMIN = "admin"


class AccessLevel(Enum):
    NONE = "none"
    READ_ONLY = "read_only"
    LIMITED = "limited"
    STANDARD = "standard"
    PRIVILEGED = "privileged"
    ADMIN = "admin"


@dataclass
class ResourceAccessRule:
    resource_pattern: str  # Glob pattern for resource matching
    required_permissions: List[Permission]
    allowed_roles: List[str]
    priority: int = 0
    enabled: bool = True
    created_at: datetime = None

    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now()


@dataclass
class AuthorizationRequest:
    user_id: str
    resource: str
    action: Permission
    roles: List[str]
    context: Dict[str, Any] = None


@dataclass
class AuthorizationResult:
    allowed: bool
    reason: str
    granted_permissions: List[Permission]
    effective_access_level: AccessLevel


class Authorizer:
    """Core authorization service for security"""

    def __init__(self):
        self._access_rules: List[ResourceAccessRule] = []
        self._role_hierarchy: Dict[str, List[str]] = {}  # role -> inherited roles
        self._user_roles: Dict[str, List[str]] = {}  # user -> roles
        self._resource_attributes: Dict[str, Dict[str, Any]] = {}  # resource -> attributes

    def add_access_rule(
        self,
        resource_pattern: str,
        required_permissions: List[Permission],
        allowed_roles: List[str],
        priority: int = 0,
        enabled: bool = True
    ) -> None:
        """Add a new access control rule"""
        rule = ResourceAccessRule(
            resource_pattern=resource_pattern,
            required_permissions=required_permissions,
            allowed_roles=allowed_roles,
            priority=priority,
            enabled=enabled
        )
        self._access_rules.append(rule)
        self._access_rules.sort(key=lambda r: r.priority, reverse=True)
        logger.info(f"Added access rule: {resource_pattern} -> {required_permissions}")

    def remove_access_rule(self, resource_pattern: str) -> bool:
        """Remove an access control rule"""
        initial_count = len(self._access_rules)
        self._access_rules = [
            rule for rule in self._access_rules
            if rule.resource_pattern != resource_pattern
        ]
        removed = len(self._access_rules) != initial_count

        if removed:
            logger.info(f"Removed access rule: {resource_pattern}")

        return removed

    def assign_role_to_user(self, user_id: str, role: str) -> None:
        """Assign a role to a user"""
        if user_id not in self._user_roles:
            self._user_roles[user_id] = []

        if role not in self._user_roles[user_id]:
            self._user_roles[user_id].append(role)
            logger.info(f"Assigned role '{role}' to user '{user_id}'")

    def remove_role_from_user(self, user_id: str, role: str) -> bool:
        """Remove a role from a user"""
        if user_id in self._user_roles and role in self._user_roles[user_id]:
            self._user_roles[user_id].remove(role)
            logger.info(f"Removed role '{role}' from user '{user_id}'")
            return True
        return False

    def set_role_hierarchy(self, role: str, inherits_from: List[str]) -> None:
        """Define role inheritance relationships"""
        self._role_hierarchy[role] = inherits_from
        logger.info(f"Set role hierarchy: {role} inherits from {inherits_from}")

    def get_effective_roles(self, user_id: str) -> List[str]:
        """Get all roles for a user, including inherited roles"""
        if user_id not in self._user_roles:
            return []

        user_roles = set(self._user_roles[user_id])

        # Add inherited roles based on hierarchy
        all_roles = set(user_roles)
        changed = True

        while changed:
            changed = False
            current_roles = list(all_roles)

            for role in current_roles:
                if role in self._role_hierarchy:
                    for inherited_role in self._role_hierarchy[role]:
                        if inherited_role not in all_roles:
                            all_roles.add(inherited_role)
                            changed = True

        return list(all_roles)

    def set_resource_attributes(self, resource: str, attributes: Dict[str, Any]) -> None:
        """Set attributes for a resource that can be used in authorization decisions"""
        self._resource_attributes[resource] = attributes
        logger.debug(f"Set attributes for resource '{resource}'")

    def check_access(self, request: AuthorizationRequest) -> AuthorizationResult:
        """Check if a user has access to perform an action on a resource"""
        effective_roles = self.get_effective_roles(request.user_id)

        # Find applicable rules for this resource
        applicable_rules = [
            rule for rule in self._access_rules
            if rule.enabled and fnmatch.fnmatch(request.resource, rule.resource_pattern)
        ]

        if not applicable_rules:
            # Default to deny if no rules match
            return AuthorizationResult(
                allowed=False,
                reason=f"No applicable rules for resource: {request.resource}",
                granted_permissions=[],
                effective_access_level=AccessLevel.NONE
            )

        # Sort rules by specificity (longest pattern first) and then by priority
        applicable_rules.sort(
            key=lambda r: (len(r.resource_pattern.replace('*', '').replace('?', '')), r.priority),
            reverse=True
        )

        # Check each rule in order
        for rule in applicable_rules:
            # Check if user has required roles
            has_required_roles = any(role in effective_roles for role in rule.allowed_roles)

            if not has_required_roles:
                continue

            # Check if user has required permissions
            has_required_permissions = all(
                perm in request.roles or perm in effective_roles
                for perm in rule.required_permissions
            )

            if has_required_permissions:
                # Determine effective access level
                access_level = self._determine_access_level(rule.required_permissions)

                return AuthorizationResult(
                    allowed=True,
                    reason=f"Access granted by rule: {rule.resource_pattern}",
                    granted_permissions=rule.required_permissions,
                    effective_access_level=access_level
                )

        # If no rule grants access, deny
        return AuthorizationResult(
            allowed=False,
            reason=f"No matching rule grants access to {request.resource} for user roles {effective_roles}",
            granted_permissions=[],
            effective_access_level=AccessLevel.NONE
        )

    def _determine_access_level(self, permissions: List[Permission]) -> AccessLevel:
        """Determine the effective access level based on granted permissions"""
        perm_values = [p.value for p in permissions]

        if Permission.ADMIN in permissions:
            return AccessLevel.ADMIN
        elif Permission.DELETE in permissions:
            return AccessLevel.PRIVILEGED
        elif Permission.WRITE in permissions:
            return AccessLevel.STANDARD
        elif Permission.READ in permissions:
            return AccessLevel.READ_ONLY
        else:
            return AccessLevel.NONE

    def batch_check_access(self, requests: List[AuthorizationRequest]) -> List[AuthorizationResult]:
        """Check access for multiple requests efficiently"""
        return [self.check_access(request) for request in requests]

    def get_user_permissions(self, user_id: str, resource: str) -> List[Permission]:
        """Get all permissions a user has for a specific resource"""
        effective_roles = self.get_effective_roles(user_id)
        permissions = set()

        applicable_rules = [
            rule for rule in self._access_rules
            if rule.enabled and fnmatch.fnmatch(resource, rule.resource_pattern)
        ]

        for rule in applicable_rules:
            if any(role in effective_roles for role in rule.allowed_roles):
                permissions.update(rule.required_permissions)

        return list(permissions)

    def get_access_matrix(self, user_id: str, resources: List[str]) -> Dict[str, AuthorizationResult]:
        """Get access results for a user across multiple resources"""
        effective_roles = self.get_effective_roles(user_id)
        matrix = {}

        for resource in resources:
            request = AuthorizationRequest(
                user_id=user_id,
                resource=resource,
                action=Permission.READ,  # Default action
                roles=effective_roles
            )
            matrix[resource] = self.check_access(request)

        return matrix

    def get_authorization_summary(self) -> Dict[str, Any]:
        """Get a summary of authorization configuration"""
        return {
            'total_rules': len(self._access_rules),
            'enabled_rules': len([r for r in self._access_rules if r.enabled]),
            'unique_resources': len(set(r.resource_pattern for r in self._access_rules)),
            'unique_roles': len(set(role for rule in self._access_rules for role in rule.allowed_roles)),
            'configured_users': len(self._user_roles)
        }

    def validate_resource_pattern(self, pattern: str) -> bool:
        """Validate that a resource pattern is well-formed"""
        try:
            # Test the pattern with a dummy resource
            fnmatch.fnmatch("dummy", pattern)
            return True
        except Exception:
            return False

    def get_matching_rules(self, resource: str) -> List[ResourceAccessRule]:
        """Get all rules that match a given resource pattern"""
        return [
            rule for rule in self._access_rules
            if fnmatch.fnmatch(resource, rule.resource_pattern)
        ]