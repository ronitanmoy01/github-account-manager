"""Single source of truth for application and GitHub OAuth App metadata."""

from __future__ import annotations

import os

__version__ = "0.0.1"
APP_NAME = "GitHub Account Manager"

# Shipped Client ID of the GAM GitHub OAuth App (Device Flow enabled). A Client ID
# identifies the app and is not a secret. No Client Secret is ever bundled or read:
# the device flow is a public-client flow.
GITHUB_CLIENT_ID = "Ov23liIfpxvsNXpTf7cb"
CLIENT_ID_ENV = "GAM_GITHUB_CLIENT_ID"


def default_client_id() -> str:
    """OAuth App Client ID bundled with the app, overridable with GAM_GITHUB_CLIENT_ID."""
    return (os.environ.get(CLIENT_ID_ENV) or GITHUB_CLIENT_ID).strip()
