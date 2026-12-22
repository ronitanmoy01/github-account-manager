"""Token encryption backed by the OS keyring.

The Fernet key lives in the OS credential store (Windows Credential Manager via
keyring); only ciphertext is written to SQLite. Plaintext tokens never touch disk.
"""

from __future__ import annotations

import keyring
from cryptography.fernet import Fernet, InvalidToken

KEYRING_SERVICE = "github-account-manager"
KEYRING_USERNAME = "token-encryption-key"
MIN_TOKEN_LENGTH = 20


class SecurityError(Exception):
    """Raised when a token cannot be validated, encrypted or decrypted."""


def validate_token_format(token: str) -> str:
    """Normalise and sanity-check a pasted PAT before it is sent anywhere."""
    cleaned = (token or "").strip()
    if not cleaned:
        raise SecurityError("Token is empty.")
    if any(ch.isspace() for ch in cleaned):
        raise SecurityError("Token must not contain whitespace.")
    if not cleaned.isascii() or not cleaned.isprintable():
        raise SecurityError("Token contains invalid characters.")
    if len(cleaned) < MIN_TOKEN_LENGTH:
        raise SecurityError(
            f"Token is too short (expected at least {MIN_TOKEN_LENGTH} characters)."
        )
    return cleaned


def mask_token(token: str) -> str:
    """Return a display-safe representation of a token."""
    if not token:
        return ""
    if len(token) <= 8:
        return "•" * len(token)
    return f"{token[:4]}…{token[-4:]}"


_TOKEN_KINDS = {
    "ghu_": "GitHub App user token",
    "ghs_": "GitHub App installation token",
    "gho_": "OAuth App token",
    "ghp_": "personal access token",
    "github_pat_": "fine-grained PAT",
}


def token_kind(token: str) -> str:
    """Describe a token's type for diagnostics — never returns the token itself."""
    for prefix, label in _TOKEN_KINDS.items():
        if token.startswith(prefix):
            return label
    return "unknown token"


class SecurityService:
    """Encrypts/decrypts account tokens; the key is held in the OS keyring."""

    def __init__(self, keyring_backend=None, service: str = KEYRING_SERVICE) -> None:
        self._keyring = keyring_backend if keyring_backend is not None else keyring
        self._service = service
        self._fernet: Fernet | None = None

    def _get_or_create_key(self) -> bytes:
        try:
            stored = self._keyring.get_password(self._service, KEYRING_USERNAME)
        except Exception as exc:  # keyring backends raise many backend-specific errors
            raise SecurityError(
                "No usable OS keyring backend. Install/enable Windows Credential Manager, "
                "macOS Keychain or a Secret Service provider (e.g. gnome-keyring)."
            ) from exc
        if stored:
            return stored.encode("utf-8")
        key = Fernet.generate_key()
        try:
            self._keyring.set_password(self._service, KEYRING_USERNAME, key.decode("utf-8"))
        except Exception as exc:
            raise SecurityError("Unable to store the encryption key in the OS keyring.") from exc
        return key

    def _cipher(self) -> Fernet:
        if self._fernet is None:
            self._fernet = Fernet(self._get_or_create_key())
        return self._fernet

    def encrypt(self, token: str) -> str:
        return self._cipher().encrypt(token.encode("utf-8")).decode("ascii")

    def decrypt(self, blob: str) -> str:
        try:
            return self._cipher().decrypt(blob.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise SecurityError(
                "Stored token cannot be decrypted (keyring key changed or data corrupted)."
            ) from exc
