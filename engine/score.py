"""Deterministic account rubric. A model never assigns the score."""
from calendar import monthrange
from datetime import date
import re


MAX_TRIGGER_AGE_DAYS = 90
SCORE_VERSION = "outbound-v4"


def _trigger_date_info(value: str | None, today: date) -> dict:
    """Return date precision and an honest age or age range.

    YYYY-MM is kept as a month interval. It is never silently converted to the
    first day of that month. An exact day is required before a trigger is ready.
    """
    if value is None or not str(value).strip():
        return {"precision": "missing", "status": "missing", "age_days": None, "age_range_days": None}

    raw = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        try:
            event_day = date.fromisoformat(raw)
        except ValueError:
            return {"precision": "unknown", "status": "invalid", "age_days": None, "age_range_days": None}
        age = (today - event_day).days
        if age < 0:
            return {"precision": "day", "status": "future", "age_days": None, "age_range_days": None}
        return {"precision": "day", "status": "exact", "age_days": age, "age_range_days": None}

    if re.fullmatch(r"\d{4}-\d{2}", raw):
        year, month = (int(part) for part in raw.split("-"))
        try:
            first_day = date(year, month, 1)
        except ValueError:
            return {"precision": "unknown", "status": "invalid", "age_days": None, "age_range_days": None}
        if first_day > today:
            return {"precision": "month", "status": "future", "age_days": None, "age_range_days": None}
        last_day = min(date(year, month, monthrange(year, month)[1]), today)
        youngest_age = (today - last_day).days
        oldest_age = (today - first_day).days
        return {
            "precision": "month",
            "status": "month_only",
            "age_days": None,
            "age_range_days": [youngest_age, oldest_age],
        }

    return {"precision": "unknown", "status": "invalid", "age_days": None, "age_range_days": None}


def _recency_points(days: int | None) -> int:
    if days is None or days < 0:
        return 0
    if days <= 14:
        return 10
    if days <= 30:
        return 7
    if days <= MAX_TRIGGER_AGE_DAYS:
        return 3
    return 0


def score(facts: dict, buyer: dict | None, sources: list[dict], today: date | None = None) -> dict:
    """Score fit and evidence out of 100, then apply explicit qualification holds."""
    today = today or date.today()
    b = {}

    # Geography /20
    pres = facts.get("uae_presence")
    b["geography"] = 20 if pres == "confirmed" else 12 if pres == "likely" else 0

    # Size /15. Prefer the UAE count, otherwise use the global count.
    n = facts.get("employees_uae") or facts.get("employees_global")
    if n is None:
        b["size"] = 0
    elif 100 <= n <= 1000:
        b["size"] = 15
    elif 50 <= n < 100 or 1000 < n <= 5000:
        b["size"] = 10
    elif n > 5000:
        b["size"] = 5
    else:
        b["size"] = 0

    # Buyer /15
    if buyer and buyer.get("name"):
        in_uae = (buyer.get("country") or "").lower() in ("united arab emirates", "uae", "ae") or (buyer.get("city") or "").lower() in ("dubai", "abu dhabi", "sharjah")
        b["buyer"] = 15 if in_uae else 8
    elif facts.get("hr_leader_name"):
        b["buyer"] = 8
    else:
        b["buyer"] = 0

    # Program fit /10
    ps = facts.get("program_signal")
    b["program_fit"] = 10 if ps == "initiative" else 5 if ps == "multi_office_or_onboarding" else 0

    # Trigger strength /20
    tt = facts.get("trigger_type")
    b["trigger"] = {"award": 20, "new_hr_leader": 20, "new_office": 20, "restructuring": 15, "growth": 10, "calendar": 5}.get(tt, 0)

    # Recency /10. Every trigger type has the same 90-day maximum.
    trigger_date = _trigger_date_info(facts.get("trigger_date"), today)
    if trigger_date["precision"] == "day":
        b["recency"] = _recency_points(trigger_date["age_days"])
    elif trigger_date["precision"] == "month":
        # Use the oldest possible day in the month for conservative scoring.
        age_range = trigger_date["age_range_days"]
        b["recency"] = _recency_points(age_range[1]) if age_range else 0
    else:
        b["recency"] = 0

    # Evidence /10
    dated_primary = any(s.get("published") and s.get("primary") for s in sources)
    dated_any = any(s.get("published") for s in sources)
    b["evidence"] = 10 if dated_primary and facts.get("trigger_source_ids") else 5 if dated_any else 0

    total = sum(b.values())
    gates, holds, review_notes = [], [], []
    if pres == "none":
        gates.append("no_uae_presence")
    if pres == "unknown":
        holds.append("uae_presence_unknown")
    if n is not None and n < 50:
        gates.append("too_small")

    trigger_exists = bool(tt and tt != "none")
    trigger_conflict = any(
        re.search(r"(?i)\b(trigger|event)\b.*\b(date|timing|source)\b|\b(date|timing)\b.*\b(trigger|event|source)\b", str(conflict))
        for conflict in (facts.get("conflicts") or [])
    )
    if trigger_conflict:
        holds.append("trigger_source_conflict_review")
    if not trigger_exists:
        holds.append("no_trigger")
    elif trigger_date["status"] == "missing":
        holds.append("trigger_date_missing")
    elif trigger_date["status"] == "invalid":
        holds.append("trigger_date_invalid")
    elif trigger_date["status"] == "future":
        holds.append("trigger_date_in_future")
    elif trigger_date["precision"] == "month":
        age_range = trigger_date["age_range_days"]
        if age_range and age_range[1] <= MAX_TRIGGER_AGE_DAYS:
            # Every possible day in this month is within the freshness window.
            # Keep the precision honest; do not invent an exact day.
            review_notes.append("trigger_date_month_only_within_90d")
        elif age_range and age_range[0] > MAX_TRIGGER_AGE_DAYS:
            holds.append(f"trigger_older_than_{MAX_TRIGGER_AGE_DAYS}d")
        else:
            # The month overlaps the 90-day boundary, so an exact day is needed.
            holds.append("trigger_date_precision_month")
            holds.append("trigger_window_boundary_uncertain")
    elif trigger_date["age_days"] > MAX_TRIGGER_AGE_DAYS:
        holds.append(f"trigger_older_than_{MAX_TRIGGER_AGE_DAYS}d")

    exact_date_fresh = trigger_date["status"] == "exact" and trigger_date["age_days"] <= MAX_TRIGGER_AGE_DAYS
    whole_month_fresh = (
        trigger_date["status"] == "month_only"
        and trigger_date["age_range_days"] is not None
        and trigger_date["age_range_days"][1] <= MAX_TRIGGER_AGE_DAYS
    )
    trigger_ready = trigger_exists and (exact_date_fresh or whole_month_fresh) and not trigger_conflict
    if not (buyer and buyer.get("name")) and not facts.get("hr_leader_name"):
        holds.append("no_buyer_found")
    email_ready = bool(buyer and buyer.get("email") and (buyer.get("email_status") or "").lower() in ("verified", "valid"))
    if not email_ready:
        holds.append("no_verified_email")

    trigger_blocked = any(
        hold == "no_trigger" or hold.startswith("trigger_date_") or hold.startswith("trigger_older_than_") or hold == "trigger_source_conflict_review"
        for hold in holds
    )
    if gates:
        tier = "reject"
    elif trigger_blocked:
        tier = "nurture"
    elif total >= 75:
        tier = "priority"
    elif total >= 55:
        tier = "standard"
    else:
        tier = "nurture"

    return {
        "total": total,
        "breakdown": b,
        "tier": tier,
        "gates": gates,
        "holds": holds,
        "email_ready": email_ready,
        "trigger_ready": trigger_ready,
        "trigger_age_days": trigger_date["age_days"],
        "trigger_age_range_days": trigger_date["age_range_days"],
        "trigger_date_precision": trigger_date["precision"],
        "trigger_date_status": trigger_date["status"],
        "trigger_window_days": MAX_TRIGGER_AGE_DAYS,
        "review_notes": review_notes,
        "version": SCORE_VERSION,
    }
