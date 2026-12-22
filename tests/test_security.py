"""Token validation, masking, and encryption at rest."""

from __future__ import annotations

import pytest

from github_manager.core.security import (
    SecurityError,
    SecurityService,
    mask_token,
    validate_token_format,
)
from tests.conftest import BrokenKeyring, FakeKeyring

TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"


def test_validate_token_format_accepts_clean_pat():
    assert validate_token_format(f"  {TOKEN}\n") == TOKEN


@pytest.mark.parametrize(
    "bad", ["", "   ", "short", "ghp_has space_inside_token", "ghp_abc\ndefghijklmnopqrstuv"]
)
def test_validate_token_format_rejects_bad_input(bad):
    with pytest.raises(SecurityError):
        validate_token_format(bad)


def test_mask_token_hides_middle():
    masked = mask_token(TOKEN)
    assert masked.startswith("ghp_") and masked.endswith("6789")
    assert TOKEN not in masked
    assert "•" * 3 == mask_token("abc")


def test_encrypt_decrypt_roundtrip_and_no_plaintext():
    keyring = FakeKeyring()
    security = SecurityService(keyring)
    blob = security.encrypt(TOKEN)
    assert TOKEN not in blob
    assert blob != TOKEN
    assert security.decrypt(blob) == TOKEN
    # The encryption key is stored in the keyring, not the token.
    stored = list(keyring.store.values())
    assert len(stored) == 1 and TOKEN not in stored[0]


def test_two_instances_share_the_keyring_key():
    keyring = FakeKeyring()
    blob = SecurityService(keyring).encrypt(TOKEN)
    assert SecurityService(keyring).decrypt(blob) == TOKEN


def test_wrong_key_cannot_decrypt():
    blob = SecurityService(FakeKeyring()).encrypt(TOKEN)
    with pytest.raises(SecurityError):
        SecurityService(FakeKeyring()).decrypt(blob)


def test_missing_keyring_backend_raises_instead_of_storing_plaintext():
    security = SecurityService(BrokenKeyring())
    with pytest.raises(SecurityError):
        security.encrypt(TOKEN)
