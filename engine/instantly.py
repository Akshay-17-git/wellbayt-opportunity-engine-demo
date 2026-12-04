"""Explicit Instantly enrollment and webhook-to-account status sync."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from .clients import instantly as instantly_client
from .config import env, now_iso, demo_mode
from .score import SCORE_VERSION
from . import store

STOP_EVENTS = {
    "reply_received": "replied",
    "email_bounced": "bounced",
    "lead_unsubscribed": "unsubscribed",
}
TERMINAL_OUTREACH_STATES = {"replied", "company_reply_stop", "bounced", "unsubscribed"}


def build_lead_payload(rec: dict) -> dict:
    """Create one Instantly lead payload from an approved, currently eligible record."""
    score = rec.get("score") or {}
    buyer = rec.get("buyer") or {}
    facts = rec.get("facts") or {}
    draft = rec.get("draft") or {}

    if rec.get("review") != "approved":
        raise ValueError("Approve this account after founder review before adding it to Instantly.")
    if score.get("version") != SCORE_VERSION:
        raise ValueError("Refresh the saved score before adding this account to Instantly.")
    if not score.get("trigger_ready") or score.get("tier") == "reject":
        raise ValueError("The account's trigger or reject gate blocks Instantly enrollment.")
    if rec.get("followup_stop") or rec.get("outreach_status") in TERMINAL_OUTREACH_STATES:
        raise ValueError("Outreach is stopped for this account; do not re-enroll it.")
    email = (buyer.get("email") or "").strip().lower()
    if not email or (buyer.get("email_status") or "").lower() not in ("verified", "valid"):
        raise ValueError("A verified email is required before adding this lead to Instantly.")
    if not draft.get("subject") or not draft.get("body"):
        raise ValueError("Generate and review the first-touch draft before adding this lead.")

    name = (buyer.get("name") or "").strip()
    name_parts = name.split()
    if any("hidden" in part.lower() or part.startswith("[") for part in name_parts):
        name_parts = []
    custom = {
        "wellbayt_first_touch_subject": str(draft["subject"]),
        "wellbayt_first_touch_body": str(draft["body"]),
        "wellbayt_angle": str(draft.get("angle") or ""),
        "wellbayt_trigger_type": str(facts.get("trigger_type") or ""),
        "wellbayt_trigger_date": str(facts.get("trigger_date") or ""),
        "wellbayt_trigger_summary": str(facts.get("trigger_summary") or ""),
        "wellbayt_run_id": str(rec.get("run_id") or ""),
    }
    for key, followup in (rec.get("followups") or {}).items():
        if not str(key).isdigit() or not isinstance(followup, dict):
            continue
        step = int(key)
        if step not in range(1, 6):
            continue
        if not followup.get("body"):
            continue
        custom[f"wellbayt_followup_{step}_subject"] = str(followup.get("subject") or "")
        custom[f"wellbayt_followup_{step}_body"] = str(followup["body"])

    lead = {
        "email": email,
        "first_name": name_parts[0] if name_parts else "",
        "company_name": str(facts.get("company_name") or rec.get("company") or ""),
        "job_title": str(buyer.get("title") or ""),
        "website": str(rec.get("domain") or ""),
        "personalization": str(facts.get("hook") or ""),
        "custom_variables": custom,
    }
    if len(name_parts) > 1:
        lead["last_name"] = " ".join(name_parts[1:])
    return lead


def enroll_record(run_id: str, campaign_id: str | None = None) -> dict:
    """Explicitly enroll one approved lead in the configured Instantly campaign."""
    if demo_mode():
        raise RuntimeError("Instantly enrollment is disabled while DEMO_MODE=true.")
    rec = store.get(run_id)
    if not rec:
        raise KeyError(run_id)
    previous = rec.get("instantly_sync") or {}
    if previous.get("status") in ("submitted", "already_present"):
        raise ValueError("This account has already been submitted to Instantly; duplicate enrollment is blocked.")
    campaign_id = (campaign_id or env("INSTANTLY_CAMPAIGN_ID")).strip()
    if not campaign_id:
        raise ValueError("Set INSTANTLY_CAMPAIGN_ID in .env first.")
    lead = build_lead_payload(rec)
    result = instantly_client.add_lead_to_campaign(campaign_id, lead)
    uploaded = result.get("leads_uploaded")
    duplicates = result.get("duplicate_email_count") or result.get("already_in_campaign") or 0
    status = "already_present" if uploaded == 0 and duplicates else "submitted"
    summary = {
        key: result[key]
        for key in ("status", "total_sent", "leads_uploaded", "duplicate_email_count", "already_in_campaign", "invalid_email_count")
        if key in result
    }
    rec["instantly_sync"] = {
        "provider": "instantly",
        "status": status,
        "campaign_id": campaign_id,
        "email": lead["email"],
        "submitted_at": now_iso(),
        "response_summary": summary,
        "custom_variable_names": sorted((lead.get("custom_variables") or {}).keys()),
        "events": previous.get("events", [])[-50:],
    }
    rec["outreach_status"] = "enrolled"
    store.save(rec)
    return rec


def _event_fingerprint(event: dict) -> str:
    relevant = {
        key: event.get(key)
        for key in ("id", "event_id", "timestamp", "event_type", "campaign_id", "lead_email", "step", "message_id")
        if event.get(key) is not None
    }
    encoded = json.dumps(relevant, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def handle_webhook_event(event: dict) -> dict:
    """Apply one Instantly event to its matching account, without storing email body text."""
    if not isinstance(event, dict):
        raise ValueError("Webhook body must be a JSON object")
    event_type = str(event.get("event_type") or "").strip().lower()
    email = str(event.get("lead_email") or "").strip().lower()
    campaign_id = str(event.get("campaign_id") or "").strip()
    if not event_type:
        raise ValueError("Webhook event_type is missing")
    if not email or not campaign_id:
        return {"matched": 0, "duplicate": False, "reason": "lead_email or campaign_id is missing"}

    fingerprint = _event_fingerprint(event)
    matched_records = []
    for row in store.all_rows():
        if (row.get("email") or "").strip().lower() != email:
            continue
        rec = store.get(row["run_id"])
        sync = (rec or {}).get("instantly_sync") or {}
        if not rec or sync.get("campaign_id") != campaign_id:
            continue
        matched_records.append((row, rec))
    if not matched_records:
        return {"matched": 0, "duplicate": False, "reason": "no matching lead in this campaign"}

    # If the campaign contains multiple reviewed contacts at the same company,
    # a reply suppresses all of them locally as well as relying on Instantly's
    # campaign-level "Stop Campaign for Company on Reply" setting.
    targets = list(matched_records)
    company_domains = {
        str(rec.get("domain") or "").strip().lower().removeprefix("www.")
        for _, rec in matched_records
        if rec.get("domain")
    }
    if event_type == "reply_received" and company_domains:
        known = {rec.get("run_id") for _, rec in targets}
        for row in store.all_rows():
            row_domain = str(row.get("domain") or "").strip().lower().removeprefix("www.")
            if row_domain not in company_domains or row.get("run_id") in known:
                continue
            rec = store.get(row["run_id"])
            sync = (rec or {}).get("instantly_sync") or {}
            if rec and sync.get("campaign_id") == campaign_id:
                targets.append((row, rec))
                known.add(rec.get("run_id"))

    matched = 0
    company_suppressed = 0
    duplicate = False
    for row, rec in targets:
        sync = rec.get("instantly_sync") or {}
        event_ids = rec.setdefault("instantly_event_ids", [])
        if fingerprint in event_ids:
            duplicate = True
            continue
        event_ids.append(fingerprint)
        rec["instantly_event_ids"] = event_ids[-100:]
        event_record = {
            "id": fingerprint,
            "event_type": event_type,
            "timestamp": str(event.get("timestamp") or datetime.now(timezone.utc).isoformat()),
            "campaign_id": campaign_id,
            "step": event.get("step"),
            "email_account": event.get("email_account"),
        }
        sync.setdefault("events", []).append(event_record)
        sync["events"] = sync["events"][-50:]
        sync["last_event"] = event_record
        state = STOP_EVENTS.get(event_type)
        if state:
            is_replying_contact = (row.get("email") or "").strip().lower() == email
            rec["outreach_status"] = state if is_replying_contact else "company_reply_stop"
            rec["followup_stop"] = True
            rec["outreach_stopped_at"] = event_record["timestamp"]
            if state == "replied" and not is_replying_contact:
                company_suppressed += 1
        elif event_type == "email_sent" and rec.get("outreach_status") not in TERMINAL_OUTREACH_STATES:
            rec["outreach_status"] = "active"
            rec.setdefault("first_sent_at", event_record["timestamp"])
        rec["instantly_sync"] = sync
        store.save(rec)
        matched += 1
    return {
        "matched": matched,
        "company_suppressed": company_suppressed,
        "duplicate": duplicate,
        "event_type": event_type,
    }
