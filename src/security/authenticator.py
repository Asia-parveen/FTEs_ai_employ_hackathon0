"""Gold Tier Security - Authenticator
Authentication implementation for Gold Tier v2.0.0
"""

import hashlib
import hmac
import secrets
import time
import jwt
import logging
from typing import Dict, Optional, Any, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import bcrypt
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend


logger = logging.getLogger(__name__)


class AuthMethod(Enum):
    PASSWORD = "password"
    TOKEN = "token"
    CERTIFICATE = "certificate"
    BIOMETRIC = "biometric"


class AuthResult(Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    LOCKED = "locked"
    EXPIRED = "expired"


@dataclass
class AuthenticationToken:
    token: str
    user_id: str
    issued_at: datetime
    expires_at: datetime
    scopes: list[str]
    method: AuthMethod


@dataclass
class UserCredentials:
    username: str
    password_hash: bytes
    salt: bytes
    created_at: datetime
    last_login: Optional[datetime] = None
    failed_attempts: int = 0
    locked_until: Optional[datetime] = None
    scopes: list[str] = None


class Authenticator:
    """Core authentication service for security"""

    def __init__(self, secret_key: Optional[str] = None):
        self._users: Dict[str, UserCredentials] = {}
        self._active_sessions: Dict[str, AuthenticationToken] = {}
        self._secret_key = secret_key or secrets.token_urlsafe(32)
        self._password_salt_length = 32
        self._token_expiry_minutes = 60
        self._max_failed_attempts = 5
        self._lockout_duration_minutes = 15
        self._algorithm = "HS256"

    def register_user(
        self,
        username: str,
        password: str,
        scopes: Optional[list[str]] = None
    ) -> bool:
        """Register a new user with secure password hashing"""
        if username in self._users:
            logger.warning(f"Attempt to register existing user: {username}")
            return False

        # Generate salt and hash password
        salt = secrets.token_bytes(self._password_salt_length)
        password_hash = self._hash_password(password, salt)

        user = UserCredentials(
            username=username,
            password_hash=password_hash,
            salt=salt,
            created_at=datetime.now(),
            scopes=scopes or []
        )

        self._users[username] = user
        logger.info(f"Registered new user: {username}")
        return True

    def _hash_password(self, password: str, salt: bytes) -> bytes:
        """Hash a password with the given salt using bcrypt"""
        # Combine password and salt, then hash with bcrypt
        pwd_bytes = password.encode('utf-8')
        hashed = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt())
        return hashed

    def _verify_password(self, password: str, stored_hash: bytes) -> bool:
        """Verify a password against the stored hash"""
        pwd_bytes = password.encode('utf-8')
        return bcrypt.checkpw(pwd_bytes, stored_hash)

    def authenticate_password(self, username: str, password: str) -> Tuple[AuthResult, Optional[AuthenticationToken]]:
        """Authenticate using username and password"""
        if username not in self._users:
            logger.warning(f"Authentication failed: user not found - {username}")
            return AuthResult.FAILURE, None

        user = self._users[username]

        # Check if account is locked
        if user.locked_until and user.locked_until > datetime.now():
            logger.warning(f"Authentication failed: account locked - {username}")
            return AuthResult.LOCKED, None

        # Verify password
        if self._verify_password(password, user.password_hash):
            # Reset failed attempts on successful login
            user.failed_attempts = 0
            user.last_login = datetime.now()
            user.locked_until = None

            # Generate authentication token
            token = self._generate_token(user.username, user.scopes or [])
            self._active_sessions[token.token] = token

            logger.info(f"Successful authentication for user: {username}")
            return AuthResult.SUCCESS, token
        else:
            # Increment failed attempts
            user.failed_attempts += 1
            if user.failed_attempts >= self._max_failed_attempts:
                user.locked_until = datetime.now() + timedelta(minutes=self._lockout_duration_minutes)
                logger.warning(f"Account locked due to failed attempts: {username}")
                return AuthResult.LOCKED, None

            logger.warning(f"Authentication failed: invalid password for user - {username}")
            return AuthResult.FAILURE, None

    def authenticate_token(self, token_str: str) -> Tuple[AuthResult, Optional[AuthenticationToken]]:
        """Authenticate using a token"""
        if token_str not in self._active_sessions:
            logger.warning(f"Token authentication failed: token not found")
            return AuthResult.FAILURE, None

        token = self._active_sessions[token_str]

        # Check if token is expired
        if token.expires_at < datetime.now():
            # Remove expired token
            del self._active_sessions[token_str]
            logger.warning(f"Token authentication failed: token expired for user {token.user_id}")
            return AuthResult.EXPIRED, None

        logger.info(f"Successful token authentication for user: {token.user_id}")
        return AuthResult.SUCCESS, token

    def _generate_token(self, user_id: str, scopes: list[str]) -> AuthenticationToken:
        """Generate a new authentication token"""
        issued_at = datetime.now()
        expires_at = issued_at + timedelta(minutes=self._token_expiry_minutes)

        # Create a random token
        token = secrets.token_urlsafe(32)

        auth_token = AuthenticationToken(
            token=token,
            user_id=user_id,
            issued_at=issued_at,
            expires_at=expires_at,
            scopes=scopes,
            method=AuthMethod.TOKEN
        )

        return auth_token

    def refresh_token(self, old_token: str) -> Tuple[bool, Optional[AuthenticationToken]]:
        """Refresh an existing token"""
        result, token_obj = self.authenticate_token(old_token)
        if result != AuthResult.SUCCESS or not token_obj:
            return False, None

        # Remove old token
        if old_token in self._active_sessions:
            del self._active_sessions[old_token]

        # Generate new token with same user info
        new_token = self._generate_token(token_obj.user_id, token_obj.scopes)
        self._active_sessions[new_token.token] = new_token

        logger.info(f"Token refreshed for user: {token_obj.user_id}")
        return True, new_token

    def logout(self, token: str) -> bool:
        """Logout by invalidating the token"""
        if token in self._active_sessions:
            del self._active_sessions[token]
            logger.info(f"Logged out user with token")
            return True
        return False

    def validate_scopes(self, token: str, required_scopes: list[str]) -> bool:
        """Validate that a token has the required scopes"""
        result, token_obj = self.authenticate_token(token)
        if result != AuthResult.SUCCESS or not token_obj:
            return False

        # Check if all required scopes are present in the token
        token_scopes = set(token_obj.scopes)
        required_scopes_set = set(required_scopes)

        return required_scopes_set.issubset(token_scopes)

    def get_user_info(self, token: str) -> Optional[Dict[str, Any]]:
        """Get user information from a valid token"""
        result, token_obj = self.authenticate_token(token)
        if result != AuthResult.SUCCESS or not token_obj:
            return None

        return {
            'user_id': token_obj.user_id,
            'scopes': token_obj.scopes,
            'issued_at': token_obj.issued_at.isoformat(),
            'expires_at': token_obj.expires_at.isoformat(),
            'method': token_obj.method.value
        }

    def set_token_expiry(self, minutes: int) -> None:
        """Set the token expiry time in minutes"""
        self._token_expiry_minutes = minutes

    def set_max_failed_attempts(self, attempts: int) -> None:
        """Set the maximum number of failed attempts before lockout"""
        self._max_failed_attempts = attempts

    def set_lockout_duration(self, minutes: int) -> None:
        """Set the lockout duration in minutes"""
        self._lockout_duration_minutes = minutes

    def cleanup_expired_tokens(self) -> int:
        """Remove expired tokens and return the count of removed tokens"""
        current_time = datetime.now()
        expired_tokens = [
            token for token, auth_token in self._active_sessions.items()
            if auth_token.expires_at < current_time
        ]

        for token in expired_tokens:
            del self._active_sessions[token]

        logger.debug(f"Cleaned up {len(expired_tokens)} expired tokens")
        return len(expired_tokens)

    def get_active_session_count(self) -> int:
        """Get the number of active sessions"""
        # Clean up expired tokens first
        self.cleanup_expired_tokens()
        return len(self._active_sessions)

    def get_user_credentials(self, username: str) -> Optional[UserCredentials]:
        """Get user credentials (admin function, use carefully)"""
        return self._users.get(username)