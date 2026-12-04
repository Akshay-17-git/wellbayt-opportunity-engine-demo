"""Build a safe preview of the Instantly API v2 lead-import request.

This module deliberately performs no network requests. The connected project code
lives in engine/clients/instantly.py and is not called by the public sandbox.
"""

from engine.score import SCORE_VERSION

API_URL = "https://api.instantly.ai/api/v2/leads/add"


def make_preview_payload(record: dict, campaign_id: str = "DEMO-CAMPAIGN-ID") -> dict:
    score = record.get("score") or {}
    buyer = record.get("buyer") or {}
    facts = record.get("facts") or {}
    draft = record.get("draft") or {}

    if record.get("review") != "approved":
        raise ValueError("Human review is required before campaign enrollment.")
    if score.get("version") != SCORE_VERSION:
        raise ValueError("Refresh the score before campaign enrollment.")
    if not score.get("trigger_ready") or score.get("tier") == "reject":
        raise ValueError("The trigger or reject gate blocks enrollment.")
    if record.get("followup_stop") or record.get("outreach_status") in {
        "replied", "company_reply_stop", "bounced", "unsubscribed"
    }:
        raise ValueError("Outreach is stopped for this contact or company.")
    if not buyer.get("email") or buyer.get("email_status") not in ("verified", "valid"):
        raise ValueError("A verified email is required.")
    if not draft.get("subject") or not draft.get("body"):
        raise ValueError("A reviewed first-touch draft is required.")

    custom_variables = {
        "wellbayt_first_touch_subject": str(draft["subject"]),
        "wellbayt_first_touch_body": str(draft["body"]),
        "wellbayt_angle": str(draft.get("angle") or ""),
        "wellbayt_trigger_type": str(facts.get("trigger_type") or ""),
        "wellbayt_trigger_date": str(facts.get("trigger_date") or ""),
        "wellbayt_trigger_summary": str(facts.get("trigger_summary") or ""),
        "wellbayt_run_id": str(record.get("run_id") or ""),
    }
    for step, followup in (record.get("followups") or {}).items():
        if str(step).isdigit() and isinstance(followup, dict) and followup.get("body"):
            custom_variables[f"wellbayt_followup_{step}_subject"] = str(followup.get("subject") or "")
            custom_variables[f"wellbayt_followup_{step}_body"] = str(followup["body"])

    lead = {
        "email": str(buyer["email"]),
        "first_name": str(buyer.get("name") or "").split(" ")[0],
        "company_name": str(facts.get("company_name") or record.get("company") or ""),
        "job_title": str(buyer.get("title") or ""),
        "website": str(record.get("domain") or ""),
        "personalization": str(facts.get("hook") or ""),
        "custom_variables": custom_variables,
    }
    return {
        "campaign_id": campaign_id,
        "skip_if_in_workspace": True,
        "skip_if_in_campaign": True,
        "leads": [lead],
    }
