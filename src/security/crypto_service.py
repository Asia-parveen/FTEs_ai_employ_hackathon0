"""Gold Tier Security - Crypto Service
Cryptographic services implementation for Gold Tier v2.0.0
"""

import hashlib
import hmac
import secrets
import base64
import json
from typing import List, Union, Optional, Tuple, Dict, Any
from datetime import datetime, timedelta
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend
import logging


logger = logging.getLogger(__name__)


class CryptoService:
    """Core cryptographic service for security"""

    def __init__(self, master_key: Optional[bytes] = None):
        self._master_key = master_key or Fernet.generate_key()
        self._fernet = Fernet(self._master_key)
        self._rsa_private_key = None
        self._rsa_public_key = None
        self._key_store = {}
        self._init_rsa_keys()

    def _init_rsa_keys(self):
        """Initialize RSA key pair for asymmetric encryption"""
        self._rsa_private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        self._rsa_public_key = self._rsa_private_key.public_key()

    def encrypt_symmetric(self, data: Union[str, bytes]) -> str:
        """Encrypt data using symmetric encryption (Fernet)"""
        if isinstance(data, str):
            data = data.encode('utf-8')

        encrypted_data = self._fernet.encrypt(data)
        return base64.urlsafe_b64encode(encrypted_data).decode('utf-8')

    def decrypt_symmetric(self, encrypted_data: str) -> Optional[bytes]:
        """Decrypt data using symmetric encryption (Fernet)"""
        try:
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_data.encode('utf-8'))
            decrypted_data = self._fernet.decrypt(encrypted_bytes)
            return decrypted_data
        except Exception as e:
            logger.error(f"Decryption failed: {str(e)}")
            return None

    def encrypt_asymmetric(self, data: Union[str, bytes], public_key_pem: Optional[str] = None) -> Optional[str]:
        """Encrypt data using asymmetric encryption (RSA)"""
        try:
            if isinstance(data, str):
                data = data.encode('utf-8')

            # Use provided public key or our own
            public_key = self._rsa_public_key
            if public_key_pem:
                public_key = serialization.load_pem_public_key(
                    public_key_pem.encode('utf-8'),
                    backend=default_backend()
                )

            encrypted_data = public_key.encrypt(
                data,
                padding.OAEP(
                    mgf=padding.MGF1(algorithm=hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=None
                )
            )

            return base64.urlsafe_b64encode(encrypted_data).decode('utf-8')
        except Exception as e:
            logger.error(f"Asymmetric encryption failed: {str(e)}")
            return None

    def decrypt_asymmetric(self, encrypted_data: str, private_key_pem: Optional[str] = None) -> Optional[bytes]:
        """Decrypt data using asymmetric encryption (RSA)"""
        try:
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_data.encode('utf-8'))

            # Use provided private key or our own
            private_key = self._rsa_private_key
            if private_key_pem:
                private_key = serialization.load_pem_private_key(
                    private_key_pem.encode('utf-8'),
                    password=None,
                    backend=default_backend()
                )

            decrypted_data = private_key.decrypt(
                encrypted_bytes,
                padding.OAEP(
                    mgf=padding.MGF1(algorithm=hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=None
                )
            )

            return decrypted_data
        except Exception as e:
            logger.error(f"Asymmetric decryption failed: {str(e)}")
            return None

    def hash_data(self, data: Union[str, bytes], algorithm: str = 'sha256') -> str:
        """Hash data using the specified algorithm"""
        if isinstance(data, str):
            data = data.encode('utf-8')

        if algorithm.lower() == 'sha256':
            hasher = hashlib.sha256()
        elif algorithm.lower() == 'sha512':
            hasher = hashlib.sha512()
        elif algorithm.lower() == 'md5':
            hasher = hashlib.md5()
        else:
            raise ValueError(f"Unsupported hash algorithm: {algorithm}")

        hasher.update(data)
        return hasher.hexdigest()

    def generate_hmac(self, data: Union[str, bytes], key: Optional[Union[str, bytes]] = None) -> str:
        """Generate HMAC for data authentication"""
        if isinstance(data, str):
            data = data.encode('utf-8')

        if key is None:
            key = self._master_key

        if isinstance(key, str):
            key = key.encode('utf-8')

        h = hmac.new(key, data, hashlib.sha256)
        return h.hexdigest()

    def verify_hmac(self, data: Union[str, bytes], signature: str, key: Optional[Union[str, bytes]] = None) -> bool:
        """Verify HMAC signature"""
        expected_signature = self.generate_hmac(data, key)
        return hmac.compare_digest(expected_signature, signature)

    def generate_key(self, length: int = 32) -> str:
        """Generate a cryptographically secure random key"""
        return secrets.token_urlsafe(length)

    def generate_aes_key(self) -> bytes:
        """Generate an AES key for AES-GCM encryption"""
        return AESGCM.generate_key(bit_length=256)

    def encrypt_aes_gcm(self, data: Union[str, bytes], key: Optional[bytes] = None) -> Optional[Dict[str, str]]:
        """Encrypt data using AES-GCM (authenticated encryption)"""
        try:
            if isinstance(data, str):
                data = data.encode('utf-8')

            if key is None:
                key = self.generate_aes_key()

            aesgcm = AESGCM(key)
            nonce = AESGCM.generate_nonce()
            ciphertext = aesgcm.encrypt(nonce, data, associated_data=None)

            return {
                'ciphertext': base64.urlsafe_b64encode(ciphertext).decode('utf-8'),
                'nonce': base64.urlsafe_b64encode(nonce).decode('utf-8'),
                'key': base64.urlsafe_b64encode(key).decode('utf-8')
            }
        except Exception as e:
            logger.error(f"AES-GCM encryption failed: {str(e)}")
            return None

    def decrypt_aes_gcm(self, encrypted_package: Dict[str, str]) -> Optional[bytes]:
        """Decrypt data using AES-GCM (authenticated encryption)"""
        try:
            ciphertext = base64.urlsafe_b64decode(encrypted_package['ciphertext'].encode('utf-8'))
            nonce = base64.urlsafe_b64decode(encrypted_package['nonce'].encode('utf-8'))
            key = base64.urlsafe_b64decode(encrypted_package['key'].encode('utf-8'))

            aesgcm = AESGCM(key)
            plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data=None)

            return plaintext
        except Exception as e:
            logger.error(f"AES-GCM decryption failed: {str(e)}")
            return None

    def sign_data(self, data: Union[str, bytes]) -> Optional[str]:
        """Sign data using RSA private key"""
        try:
            if isinstance(data, str):
                data = data.encode('utf-8')

            signature = self._rsa_private_key.sign(
                data,
                padding.PSS(
                    mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.MAX_LENGTH
                ),
                hashes.SHA256()
            )

            return base64.urlsafe_b64encode(signature).decode('utf-8')
        except Exception as e:
            logger.error(f"Data signing failed: {str(e)}")
            return None

    def verify_signature(self, data: Union[str, bytes], signature: str) -> bool:
        """Verify RSA signature"""
        try:
            if isinstance(data, str):
                data = data.encode('utf-8')

            signature_bytes = base64.urlsafe_b64decode(signature.encode('utf-8'))

            self._rsa_public_key.verify(
                signature_bytes,
                data,
                padding.PSS(
                    mgf=padding.MGF1(hashes.SHA256()),
                    salt_length=padding.PSS.MAX_LENGTH
                ),
                hashes.SHA256()
            )

            return True
        except Exception as e:
            logger.error(f"Signature verification failed: {str(e)}")
            return False

    def derive_key(self, password: str, salt: Optional[bytes] = None, iterations: int = 100000) -> Tuple[bytes, bytes]:
        """Derive a key from a password using PBKDF2"""
        if salt is None:
            salt = secrets.token_bytes(16)

        kdf = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
        return kdf, salt

    def generate_salt(self, length: int = 16) -> bytes:
        """Generate a random salt"""
        return secrets.token_bytes(length)

    def get_rsa_public_key_pem(self) -> str:
        """Get the RSA public key in PEM format"""
        pem = self._rsa_public_key.serialize(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return pem.decode('utf-8')

    def get_rsa_private_key_pem(self) -> str:
        """Get the RSA private key in PEM format"""
        pem = self._rsa_private_key.serialize(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )
        return pem.decode('utf-8')

    def generate_jwt_like_token(self, payload: Dict[str, Any], expires_in_minutes: int = 60) -> str:
        """Generate a JWT-like token (for demonstration, not production JWT)"""
        header = {"alg": "HS256", "typ": "JWT"}

        # Add expiration
        payload["exp"] = (datetime.now() + timedelta(minutes=expires_in_minutes)).timestamp()
        payload["iat"] = datetime.now().timestamp()

        # Encode header and payload
        header_encoded = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().rstrip('=')
        payload_encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')

        # Create signature
        signature_input = f"{header_encoded}.{payload_encoded}".encode()
        signature = self.generate_hmac(signature_input, self._master_key)

        return f"{header_encoded}.{payload_encoded}.{signature}"

    def verify_jwt_like_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Verify and decode a JWT-like token"""
        try:
            parts = token.split('.')
            if len(parts) != 3:
                return None

            header_encoded, payload_encoded, signature = parts

            # Reconstruct the signature input
            signature_input = f"{header_encoded}.{payload_encoded}".encode()

            # Verify signature
            expected_signature = self.generate_hmac(signature_input, self._master_key)
            if not hmac.compare_digest(signature, expected_signature):
                return None

            # Decode payload
            payload_padded = payload_encoded + '=' * (4 - len(payload_encoded) % 4)
            payload_json = base64.urlsafe_b64decode(payload_padded.encode()).decode()
            payload = json.loads(payload_json)

            # Check expiration
            exp = payload.get("exp")
            if exp and datetime.fromtimestamp(exp) < datetime.now():
                return None

            return payload
        except Exception:
            return None

    def store_key(self, key_id: str, key: bytes) -> None:
        """Store a key in the internal key store"""
        self._key_store[key_id] = key
        logger.info(f"Stored key with ID: {key_id}")

    def retrieve_key(self, key_id: str) -> Optional[bytes]:
        """Retrieve a key from the internal key store"""
        return self._key_store.get(key_id)

    def rotate_master_key(self) -> bytes:
        """Rotate the master key and return the new key"""
        self._master_key = Fernet.generate_key()
        self._fernet = Fernet(self._master_key)
        logger.info("Master key rotated successfully")
        return self._master_key

    def get_encryption_algorithms(self) -> List[str]:
        """Get list of supported encryption algorithms"""
        return [
            "AES-GCM",
            "Fernet (Symmetric)",
            "RSA (Asymmetric)",
            "PBKDF2 (Key Derivation)"
        ]

    def get_hash_algorithms(self) -> List[str]:
        """Get list of supported hash algorithms"""
        return ["SHA-256", "SHA-512", "MD5"]