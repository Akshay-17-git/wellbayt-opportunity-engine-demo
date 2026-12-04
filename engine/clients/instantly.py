"""Small, opt-in client for the Instantly API v2 lead-import endpoint."""
from __future__ import annotations

import requests

from ..config import env, demo_mode

API_BASE = "https://api.instantly.ai/api/v2"


class InstantlyAPIError(RuntimeError):
    pass


def add_lead_to_campaign(campaign_id: str, lead: dict) -> dict:
    """Add one reviewed lead to one campaign. This may start sending if it is active."""
    if demo_mode():
        raise InstantlyAPIError("Instantly enrollment is disabled while DEMO_MODE=true")
    api_key = env("INSTANTLY_API_KEY")
    if not api_key:
        raise InstantlyAPIError("INSTANTLY_API_KEY is not configured in .env")
    if not campaign_id:
        raise InstantlyAPIError("INSTANTLY_CAMPAIGN_ID is not configured in .env")
    if not lead.get("email"):
        raise InstantlyAPIError("A verified lead email is required")

    payload = {
        "campaign_id": campaign_id,
        "skip_if_in_workspace": True,
        "skip_if_in_campaign": True,
        "leads": [lead],
    }
    try:
        response = requests.post(
            f"{API_BASE}/leads/add",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=25,
        )
    except requests.RequestException as exc:
        raise InstantlyAPIError(f"Could not reach Instantly: {exc.__class__.__name__}") from exc

    try:
        result = response.json()
    except ValueError:
        result = {}
    if not response.ok:
        # Do not echo request headers or the API key into the UI/logs.
        message = result.get("message") or result.get("error") or "request rejected"
        raise InstantlyAPIError(f"Instantly returned HTTP {response.status_code}: {str(message)[:300]}")
    return result
