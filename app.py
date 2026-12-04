"""Public, offline-safe sandbox for the Wellbayt Opportunity Engine.

No external research, LLM, enrichment, Instantly, email or webhook calls are made here.
"""
from __future__ import annotations

import hashlib
from datetime import date, timedelta

import streamlit as st

from engine.outreach_templates import fallback_followup
from engine.score import MAX_TRIGGER_AGE_DAYS, score
from integrations.instantly_preview import make_preview_payload

st.set_page_config(page_title="Wellbayt Opportunity Engine · Sandbox", page_icon="🟢", layout="wide")

TRIGGERS = {
    "award": ("Workplace recognition", "was recognised for workplace culture in the UAE"),
    "new_hr_leader": ("New People leader", "appointed a new People leader"),
    "new_office": ("New UAE office", "announced a new UAE office"),
    "restructuring": ("Restructuring", "announced a restructuring"),
    "growth": ("Growth", "is expanding its team"),
    "calendar": ("Calendar moment", "joined a workplace activity moment"),
    "none": ("No trigger", "has no verified trigger"),
}
OFFERS = [
    "an expert-led session",
    "a team movement challenge",
    "the Wellbayt employee app",
    "wellbeing participation reporting",
    "a small wellbeing pilot",
]

st.title("🟢 Wellbayt Opportunity Engine")
st.caption("Interactive portfolio sandbox · deterministic account score · human-reviewed outreach")
st.warning(
    "**Safe public demo:** all sample people and evidence are fictional. This app makes no external API calls, "
    "does not use API keys, and cannot send or enroll emails. Do not enter real prospect details. "
    "The Instantly panel is a payload simulation only."
)

# ---------------------------------------------------------------------------
# Inputs: generated entirely in this browser session; no records are persisted.
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Try a sample account")
    company = st.text_input("Company name", "Northstar Workplace Group")
    domain = st.text_input("Website domain", "northstar.example")
    trigger_type = st.selectbox(
        "Trigger type", list(TRIGGERS), index=0,
        format_func=lambda key: TRIGGERS[key][0],
    )
    days_ago = st.slider("Trigger date relative to today (days ago)", -30, 180, 21)
    uae_presence = st.selectbox("UAE presence", ["confirmed", "likely", "none", "unknown"], index=0)
    headcount = st.number_input("Approximate headcount (synthetic)", min_value=0, max_value=100_000, value=350, step=50)
    has_buyer = st.checkbox("Include a fictional People/HR contact", value=True)
    verified_demo_email = st.checkbox("Mark the placeholder email as verified for the score demo", value=True, disabled=not has_buyer)
    program_signal = st.checkbox("Include a programme-fit signal", value=True)
    dated_evidence = st.checkbox("Include a dated evidence record", value=True)
    primary_evidence = st.checkbox("Mark the evidence as primary", value=True, disabled=not dated_evidence)
    st.caption("The placeholder email ends in `.example` and cannot receive mail.")

trigger_date = (date.today() - timedelta(days=int(days_ago))).isoformat() if trigger_type != "none" else None
trigger_label, trigger_phrase = TRIGGERS[trigger_type]
event = f"{company} {trigger_phrase}" if trigger_type != "none" else f"No dated trigger is recorded for {company}."

buyer = None
if has_buyer:
    buyer = {
        "name": "Samira Rahman",
        "title": "Head of People",
        "city": "Dubai",
        "country": "United Arab Emirates",
        "email": "samira@northstar.example",
        "email_status": "verified" if verified_demo_email else "not_verified",
    }

sources = []
if dated_evidence and trigger_date:
    sources = [{
        "id": "S1",
        "title": "Synthetic sample evidence — not a real publication",
        "url": "https://example.com/",
        "published": trigger_date,
        "primary": primary_evidence,
        "source": "fictional demo fixture",
    }]

facts = {
    "company_name": company,
    "what_they_do": "Fictional UAE workplace-services company used only to demonstrate the qualification flow.",
    "uae_presence": uae_presence,
    "uae_presence_evidence": "Synthetic demo input supplied by the visitor.",
    "employees_global": int(headcount) or None,
    "employees_uae": int(headcount) or None,
    "trigger_type": trigger_type,
    "trigger_summary": event if trigger_type != "none" else None,
    "trigger_date": trigger_date,
    "trigger_source_ids": ["S1"] if sources else [],
    "program_signal": "initiative" if program_signal else "none",
    "program_signal_evidence": "Synthetic demo input supplied by the visitor." if program_signal else None,
    "hook": event,
    "conflicts": [],
    "missing": [] if sources else ["No dated synthetic source was selected."],
}

result = score(facts, buyer, sources)
can_draft = bool(result["trigger_ready"] and result["tier"] != "reject" and sources)

research_tab, drafts_tab, instantly_tab, architecture_tab = st.tabs(
    ["Research & score", "Drafts", "Instantly simulation", "How the system works"]
)

with research_tab:
    left, right = st.columns([1.25, 1])
    with left:
        st.subheader("Qualification result")
        a, b, c = st.columns(3)
        a.metric("Score", f"{result['total']}/100")
        b.metric("Tier", result["tier"].title())
        c.metric("Trigger", f"{days_ago} days" if result["trigger_age_days"] is not None else result["trigger_date_status"])
        st.progress(min(result["total"], 100) / 100)
        if result["gates"]:
            st.error("Reject gate: " + ", ".join(result["gates"]))
        if result["holds"]:
            st.warning("Review holds: " + ", ".join(result["holds"]))
        if can_draft:
            st.success("Trigger passes the 90-day rule. This is a qualification result, not approval to contact.")
        else:
            st.info("A missing, future, conflicting or stale trigger stays on hold. The app does not infer a replacement date.")

    with right:
        st.subheader("Score breakdown")
        labels = {
            "geography": ("UAE presence", 20),
            "size": ("Company size", 15),
            "buyer": ("Buyer identified", 15),
            "program_fit": ("Programme fit", 10),
            "trigger": ("Trigger strength", 20),
            "recency": ("Trigger recency", 10),
            "evidence": ("Evidence quality", 10),
        }
        for key, (label, maximum) in labels.items():
            value = result["breakdown"][key]
            st.write(f"**{label}** · {value}/{maximum}")
            st.progress(value / maximum if maximum else 0)

    st.subheader("Evidence card")
    st.write(f"**Synthetic event:** {event}")
    st.write(f"**Trigger date:** {trigger_date or 'not supplied'} · **Freshness limit:** {MAX_TRIGGER_AGE_DAYS} days")
    st.caption("S1 is a fictional placeholder, not an external source. A real record would show the source URL, publication date, retrieval date and the exact fact it supports.")
    with st.expander("What the score does and does not mean"):
        st.markdown(
            "The score is calculated by Python rules from the visible inputs. It does not prove budget, buying intent, "
            "a wellbeing need, or permission to contact. Missing information stays a hold; human review is still required."
        )

with drafts_tab:
    st.subheader("First-touch draft")
    st.caption("Editable preview from synthetic facts. The live project uses its research evidence and approved offer wording; this sandbox does not call an LLM.")
    if can_draft:
        first_name = buyer["name"].split()[0] if buyer else ""
        greeting = f"Hi {first_name}," if first_name else "Hello,"
        offer = st.selectbox("Offer angle", OFFERS, index=0, key="offer_angle")
        draft_signature = "|".join([company, trigger_type, str(trigger_date), offer, first_name])
        draft_key = "demo_first_touch_" + hashlib.sha1(draft_signature.encode()).hexdigest()[:12]
        subject_key = "demo_subject_" + hashlib.sha1(draft_signature.encode()).hexdigest()[:12]
        followup_key_prefix = "demo_followup_" + hashlib.sha1(draft_signature.encode()).hexdigest()[:12]
        subject = st.text_input("Subject", f"After the {trigger_label.lower()}", key=subject_key)
        initial_body = (
            f"{greeting}\n\n"
            f"{event}. Would a practical way to support your People team be relevant at this point?\n\n"
            f"Wellbayt offers {offer}, alongside an employee app and participation reporting. "
            "You could start with one team and review participation before deciding whether to expand.\n\n"
            "Would a short outline be useful?\n\nBest,\nAkshay\n[opt-out footer]"
        )
        body = st.text_area("Body", initial_body, height=220, key=draft_key)
        word_count = len(body.replace("[opt-out footer]", "").split())
        st.caption(f"{word_count} words · target: 50–125 words · evidence and copy must be checked before real use")
        if not 50 <= word_count <= 125:
            st.warning("This draft is outside the 50–125 word target.")
        st.markdown("#### Follow-up sequence preview")
        followup_count = st.select_slider("Number of follow-ups", options=[3, 4, 5], value=3, key="followup_count")
        for step in range(1, followup_count + 1):
            draft = fallback_followup(
                step,
                first_name=first_name,
                company_name=company,
                trigger_type=trigger_type,
            )
            with st.expander(f"Follow-up {step} · {draft['template_id'].replace('_', ' ').title()} · {draft['angle']}"):
                st.text_input("Subject", draft["subject"], key=f"{followup_key_prefix}_subject_{step}")
                st.text_area("Body", draft["body"], height=190, key=f"{followup_key_prefix}_body_{step}")
        st.caption("The three subject/opening styles rotate; each step uses a different value angle. Drafts are not sent here.")
    else:
        st.info("Drafting stays on hold until the trigger is valid and reject gates are clear. Adjust the synthetic inputs in the sidebar to explore the rules.")

with instantly_tab:
    st.subheader("What would be sent to Instantly")
    st.info("Simulation only: no API key is loaded and the button below makes no HTTP request.")
    st.markdown(
        "The private integration requires a current qualifying score, founder/reviewer approval, a verified contact, "
        "a saved draft, a campaign ID and an explicit confirmation. Adding a lead to an active campaign can start its sequence."
    )
    offer_value = st.session_state.get("offer_angle", "")
    if offer_value and can_draft:
        first_name = buyer["name"].split()[0] if buyer else ""
        draft_signature = "|".join([company, trigger_type, str(trigger_date), offer_value, first_name])
        draft_key = "demo_first_touch_" + hashlib.sha1(draft_signature.encode()).hexdigest()[:12]
        subject_key = "demo_subject_" + hashlib.sha1(draft_signature.encode()).hexdigest()[:12]
        followup_key_prefix = "demo_followup_" + hashlib.sha1(draft_signature.encode()).hexdigest()[:12]
        draft = {
            "subject": st.session_state.get(subject_key, f"After the {trigger_label.lower()}"),
            "body": st.session_state.get(draft_key, ""),
            "angle": offer_value,
        }
        followups = {}
        for step in range(1, int(st.session_state.get("followup_count", 3)) + 1):
            step_body = st.session_state.get(f"{followup_key_prefix}_body_{step}", "")
            if step_body:
                followups[str(step)] = {
                    "subject": st.session_state.get(f"{followup_key_prefix}_subject_{step}", ""),
                    "body": step_body,
                }
        record = {
            "review": "approved",  # simulated preview gate only; not a real approval
            "score": result,
            "facts": facts,
            "buyer": buyer,
            "draft": draft,
            "followups": followups,
            "domain": domain,
            "run_id": "demo-run",
        }
        if buyer and buyer.get("email_status") == "verified" and draft.get("body"):
            payload = make_preview_payload(record, campaign_id="DEMO-CAMPAIGN-ID")
            st.code("POST https://api.instantly.ai/api/v2/leads/add", language="text")
            st.caption("The sample approval state is mocked for this payload preview; no real account is approved.")
            st.json(payload)
            if st.button("Preview the simulated request", type="primary"):
                st.success("Simulation complete. No request was sent and no lead was added.")
        else:
            st.warning("The demo import preview requires a buyer, a verified placeholder email and a first-touch draft.")
    else:
        st.warning("Clear the trigger/reject hold and generate the draft preview first.")

    st.markdown("#### Example events flowing back")
    event_type = st.selectbox("Webhook event", ["email_sent", "reply_received", "email_bounced", "lead_unsubscribed"])
    outcomes = {
        "email_sent": "Mark the lead active; record the event time.",
        "reply_received": "Stop follow-ups for this contact and suppress other leads at the same company.",
        "email_bounced": "Stop follow-ups and flag the email as bounced.",
        "lead_unsubscribed": "Stop follow-ups and preserve the opt-out state.",
    }
    st.write(outcomes[event_type])
    st.caption("The real webhook receiver stores event metadata, not reply body text. This demo only illustrates the state change.")

with architecture_tab:
    st.subheader("Outbound flow")
    st.markdown(
        "**Find a trigger** → **read and verify evidence** → **score with Python** → **find the People contact** → "
        "**draft and review** → **explicit approval** → **Instantly campaign** → **reply/bounce/opt-out event** → **stop or update status**"
    )
    st.subheader("What runs here vs. in the live setup")
    st.table([
        {"Part": "Research providers / enrichment", "Public sandbox": "Off", "Private setup": "Exa, Crawl4AI, Parallel, Apollo and Prospeo, with secrets"},
        {"Part": "Score and trigger hold", "Public sandbox": "Live Python rules on synthetic inputs", "Private setup": "Same versioned deterministic rubric on saved research"},
        {"Part": "Email drafting", "Public sandbox": "Local preview only", "Private setup": "Evidence-grounded LLM draft and editable follow-ups"},
        {"Part": "Instantly", "Public sandbox": "Payload simulation; no connection", "Private setup": "API v2 lead import after review; campaign handles cadence"},
        {"Part": "Replies and bounces", "Public sandbox": "Example state mapping", "Private setup": "Webhook receiver plus Instantly stop-on-reply settings"},
        {"Part": "Storage", "Public sandbox": "Browser session only", "Private setup": "SQLite locally; shared deployment needs an approved persistent database"},
    ])
    st.subheader("Human checkpoints")
    st.markdown("1. Confirm company/domain and source evidence.\n2. Confirm the 90-day trigger and contact.\n3. Review and approve each message.\n4. Check campaign status, mailbox, schedule and same-company stop rules before enrollment.")
    st.caption("The public app intentionally cannot demonstrate live research or email delivery. It demonstrates the decision logic and data handoff without using a real prospect or mailbox.")
