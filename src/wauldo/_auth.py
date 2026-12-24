"""Authentication helpers shared by the Python SDK clients."""

from __future__ import annotations

CLIENT_KEY_PREFIX = "wld_live_"


def is_client_key(api_key: str | None) -> bool:
    """Whether this is a Wauldo-managed account-bound client key."""
    return bool(api_key and api_key.startswith(CLIENT_KEY_PREFIX))


def may_forward_tenant(api_key: str | None, tenant: str | None) -> bool:
    """Legacy tenant overrides are for `tig_live_` credentials, never client keys."""
    return bool(tenant) and not is_client_key(api_key)
