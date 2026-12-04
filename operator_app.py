"""Wellbayt Opportunity Engine — Streamlit UI. Run: .venv/bin/streamlit run app.py"""
import json, io
import pandas as pd
import altair as alt
import streamlit as st
from engine import store, discover
from engine.config import env, has, LEDGER, paid_reveal_allowed
from engine.clients import crawl
from engine.research import qualify, redraft, draft_followup, refresh_buyer, rescore_saved_account, revalidate_saved_drafts, set_buyer, add_seed_people
from engine.outreach_templates import followup_style_for_step, value_angle_for_step, MAX_FOLLOWUP_STEPS
from engine.score import SCORE_VERSION
from engine.instantly import enroll_record, TERMINAL_OUTREACH_STATES

st.set_page_config(page_title="Wellbayt Opportunity Engine", page_icon="🟢", layout="wide")

# Private operator deployment: require its own strong password even if Streamlit
# visibility is accidentally changed. Secrets are read server-side only.
import hmac

operator_password = env("OPERATOR_ACCESS_PASSWORD")
if not operator_password:
    st.error("Operator access is not configured. Set OPERATOR_ACCESS_PASSWORD in Streamlit Secrets.")
    st.stop()
if not st.session_state.get("operator_authed"):
    st.title("🟢 Wellbayt Opportunity Engine · Operator")
    st.caption("Private live workspace. The public portfolio sandbox is a separate app.")
    entered = st.text_input("Operator password", type="password")
    if st.button("Unlock", type="primary"):
        attempts = int(st.session_state.get("operator_attempts", 0))
        if attempts >= 5:
            st.error("Too many attempts in this session. Refresh the page to retry.")
        elif hmac.compare_digest(entered, operator_password):
            st.session_state["operator_authed"] = True
            st.rerun()
        else:
            st.session_state["operator_attempts"] = attempts + 1
            st.error("Password did not match.")
    st.stop()
if env("DEMO_MODE", "true").lower() in ("1", "true", "yes"):
    st.error("Live providers are disabled. Set DEMO_MODE=false in Streamlit Secrets after adding credentials.")
    st.stop()
TIER_COLOR = {"priority": "#16a34a", "standard": "#2563eb", "nurture": "#d97706", "reject": "#dc2626"}
MAX_SEQUENCE_TOUCHES = MAX_FOLLOWUP_STEPS + 1
ENTRY_LABEL = {"award": "🏆 Award winner", "new_hr_leader": "👤 New HR leader", "new_office": "🏢 New UAE office",
               "restructuring": "🔁 Restructuring", "growth": "📈 Growth", "calendar": "📅 Calendar moment", "auto": "🔎 Auto"}

# ---------- sidebar ----------
with st.sidebar:
    st.title("🟢 Wellbayt")
    st.caption("Opportunity engine · companies at a moment, not lists")
    page = st.radio("Go to", ["Dashboard", "Qualify a company", "Discover", "Account detail", "Costs", "System"], label_visibility="collapsed")
    st.divider()
    h = crawl.health()
    st.markdown(f"**Crawl4AI** {'🟢 up' if h.get('status') == 'ok' else '🔴 ' + str(h.get('status'))}")
    st.markdown(f"**Model** `{env('JARVISLABS_MODEL_ID')}`")
    st.markdown(f"**Paid email reveal** {'🟠 on' if paid_reveal_allowed() else '⚪ off'}")
    st.caption("Research and draft generation do not send. Instantly enrollment is a separate, reviewed action.")

def tier_badge(tier):
    return f"<span style='background:{TIER_COLOR.get(tier,'#64748b')};color:white;padding:2px 10px;border-radius:999px;font-size:12px'>{tier}</span>"

def render_account(rec: dict):
    rec = revalidate_saved_drafts(rec["run_id"]) or rec
    f, s, b, d = rec.get("facts", {}), rec.get("score", {}), rec.get("buyer") or {}, rec.get("draft") or {}
    top = st.columns([3, 1, 1, 1])
    top[0].markdown(f"## {f.get('company_name') or rec['company']}  <small style='color:#64748b'>{rec['domain']}</small>", unsafe_allow_html=True)
    top[0].markdown(f"{ENTRY_LABEL.get(rec.get('entry'),'')} · {tier_badge(s.get('tier'))} · mode: `{rec.get('mode')}` · run `{rec['run_id']}`", unsafe_allow_html=True)
    top[1].metric("Score", f"{s.get('total', 0)}/100")
    age_days = s.get("trigger_age_days")
    age_range = s.get("trigger_age_range_days")
    if age_days is not None:
        age_label = f"{age_days} d"
    elif age_range:
        age_label = f"{age_range[0]}-{age_range[1]} d"
    else:
        age_label = "—"
    top[2].metric("Trigger age", age_label)
    if s.get("trigger_date_precision") == "month":
        if s.get("trigger_ready"):
            st.info("Month-only source date: every possible date in this month is within 90 days, so drafting is allowed. Keep copy at month/year precision; do not invent a day.")
        elif "trigger_window_boundary_uncertain" in (s.get("holds") or []):
            st.warning("Month-only source date overlaps the 90-day boundary. Verify the event day before drafting.")
        else:
            st.caption("Month-only source date is shown as an age range; the 90-day rule is evaluated against the trigger month, not the research run date.")
    top[3].metric("Email ready", "yes" if s.get("email_ready") else "no")
    st.progress(min(int(s.get("total", 0)), 100))

    c1, c2 = st.columns([1, 1])
    with c1:
        st.subheader("Why this score")
        bd = s.get("breakdown", {})
        maxes = {"geography": 20, "size": 15, "buyer": 15, "program_fit": 10, "trigger": 20, "recency": 10, "evidence": 10}
        df = pd.DataFrame([{"dimension": k, "points": bd.get(k, 0), "max": v} for k, v in maxes.items()])
        base = alt.Chart(df).encode(y=alt.Y("dimension:N", sort=list(maxes), title=None))
        st.altair_chart(base.mark_bar(color="#e2e8f0").encode(x=alt.X("max:Q", title="points")) + base.mark_bar(color="#16a34a").encode(x="points:Q"), width="stretch")
        if s.get("gates"): st.error("Gates: " + ", ".join(s["gates"]))
        if s.get("holds"): st.warning("Holds: " + ", ".join(s["holds"]))
    with c2:
        st.subheader("The moment")
        st.markdown(f"**{(f.get('trigger_type') or 'none').replace('_',' ').title()}** · {f.get('trigger_date') or 'undated'}")
        st.write(f.get("trigger_summary") or "No dated trigger established.")
        if f.get("hook"): st.info("Hook: " + f["hook"])
        st.markdown("**Company**"); st.write(f.get("what_they_do") or "—")
        cols = st.columns(3)
        cols[0].metric("UAE presence", f.get("uae_presence") or "unknown")
        cols[1].metric("Employees (global)", f.get("employees_global") or "—")
        cols[2].metric("Employees (UAE)", f.get("employees_uae") or "—")
        if f.get("uae_presence_evidence"): st.caption("UAE evidence: " + f["uae_presence_evidence"])
        if f.get("program_signal_evidence"): st.caption("Program signal: " + f["program_signal_evidence"])

    c3, c4 = st.columns([1, 1])
    with c3:
        st.subheader("Buyer")
        if b:
            if b.get("named_in_sources"): st.caption("Named in the trigger sources")
            st.markdown(f"**{b.get('name')}** — {b.get('title')}  \n{b.get('city') or ''} {b.get('country') or ''}  \n"
                        f"{'[LinkedIn](' + b['linkedin'] + ')' if b.get('linkedin') else ''}  \nEmail: `{b.get('email') or '—'}` · status: `{b.get('email_status')}` · via {b.get('source')}")
        elif f.get("hr_leader_name"):
            st.markdown(f"Named in sources: **{f['hr_leader_name']}**, {f.get('hr_leader_title')} (not yet matched to a contact record)")
        else:
            st.write("No HR / People leader found yet.")
        if rec.get("people"):
            with st.expander(f"All people found ({len(rec['people'])})"):
                pdf = pd.DataFrame(rec["people"])
                cols = [c for c in ["name", "title", "city", "country", "company_name", "company_website", "has_email", "email_masked", "linkedin", "source", "search_method"] if c in pdf.columns]
                st.dataframe(pdf[cols], hide_index=True, width="stretch", column_config={"linkedin": st.column_config.LinkColumn("linkedin")})
                labels = [f"{i + 1}. {p.get('name')} · {p.get('title')} · {p.get('country') or ''}" for i, p in enumerate(rec["people"])]
                pick_idx = st.selectbox("Choose a different buyer", range(len(labels)), format_func=lambda i: labels[i], key=f"buyer_pick_{rec['run_id']}")
                pc = st.columns([1, 1, 2])
                if pc[0].button("Set as buyer (no credits)", key=f"set_buyer_{rec['run_id']}"):
                    with st.spinner("Re-scoring and redrafting for this buyer…"):
                        set_buyer(rec["run_id"], int(pick_idx))
                    st.rerun()
                if pc[1].button("Set as buyer + reveal email (1 credit)", key=f"set_buyer_reveal_{rec['run_id']}"):
                    with st.spinner("Revealing, re-scoring and redrafting…"):
                        set_buyer(rec["run_id"], int(pick_idx), reveal=True)
                    st.rerun()
                pc[2].caption("Changing the buyer archives the current first touch and clears saved follow-ups, since they were written for the previous person.")
        if rec.get("people_search_log"):
            with st.expander("How people were searched" + ("" if rec.get("people") else " (nobody found)")):
                for line in rec["people_search_log"]:
                    st.markdown(f"- {line}")
                st.caption("Order: Prospeo by website (HR titles, then HR department; UAE first), then Prospeo by company name (the record may sit under a parent domain such as zurich.com), then Apollo by domain at no credit. A Prospeo search costs 1 credit only when it returns someone. Enterprises (1,000+ staff or a full first page) get up to two more searches: well-being / engagement / culture / rewards titles, then page 2.")
    with c4:
        st.subheader("Evidence")
        for src in rec.get("sources", []):
            tag = "🟩 primary" if src.get("primary") else "⬜ secondary"
            st.markdown(f"**{src.get('id','')}** {tag} · {src.get('published') or 'undated'} · via {src.get('read_by') or src.get('source')}  \n[{(src.get('title') or src.get('url'))[:90]}]({src.get('url')})")
        if f.get("conflicts"): st.warning("Conflicts: " + "; ".join(f["conflicts"]))
        if f.get("missing"): st.caption("Missing: " + "; ".join(f["missing"]))

    sm = rec.get("stakeholders") or {}
    if sm.get("stakeholders") or rec.get("people"):
        if sm.get("stakeholders"):
            st.subheader(f"Stakeholder map · {len(sm['stakeholders'])} of {sm.get('people_considered', len(rec.get('people') or []))} people found")
            st.caption("One inbox is not enough in an enterprise. The primary gets the first touch; the secondaries cover the other HR functions "
                       "and business units, so the sequence can be forwarded or re-pointed without new research. "
                       + ("Units covered: " + ", ".join(sm.get("units_covered") or []) if sm.get("units_covered") else "No business unit is named in any title yet."))
            sdf = pd.DataFrame([{
                "role": "⭐ primary" if c.get("role") == "primary" else "secondary",
                "name": c.get("name"), "title": c.get("title"), "function": c.get("function_label"), "unit": c.get("unit") or "",
                "location": " ".join(x for x in (c.get("city"), c.get("country")) if x), "email": c.get("email_status") or "not_revealed",
                "linkedin": c.get("linkedin"), "why": c.get("reason"),
            } for c in sm["stakeholders"]])
            st.dataframe(sdf, hide_index=True, width="stretch", column_config={"linkedin": st.column_config.LinkColumn("linkedin")})
            for g in sm.get("gaps", []):
                st.caption("⚠️ " + g)
        with st.expander("Add known stakeholders from Wellbayt's own lists" + (f" ({len(rec.get('seed_people') or [])} added)" if rec.get("seed_people") else "")):
            seed_text = st.text_area("One per line: Name, Title, Unit (title and unit optional)", key=f"seed_{rec['run_id']}",
                                     placeholder="Nelleh Oraño, Senior Executive - People, Group Services")
            if st.button("Add to map (no credits)", key=f"seed_btn_{rec['run_id']}") and seed_text.strip():
                add_seed_people(rec["run_id"], seed_text)
                st.rerun()
            if rec.get("seed_people"):
                st.caption("Seeded: " + ", ".join(s.get("name") for s in rec["seed_people"]))
            st.caption("Seeded names always make the map. A name the search did not find joins the people list without an email; use 'Set as buyer + reveal' to look it up (1 credit).")

    st.subheader("Draft first touch (review before Instantly enrollment)")
    if s.get("version") != SCORE_VERSION:
        st.warning("This saved account has an older scoring version. The button below recalculates from saved evidence, then drafts a fresh first touch if the current trigger and reject gates allow it. It uses no research or contact-enrichment calls.")
        if st.button("♻️ Refresh score + draft (up to 3 model calls)", key=f"refresh_legacy_score_{rec['run_id']}"):
            with st.spinner("Re-scoring and preparing a fresh draft…"):
                redraft(rec["run_id"])
            st.rerun()
    draft_revision = int(rec.get("draft_revision", 0))
    subject_key = f"subj_{rec['run_id']}_{draft_revision}"
    first_body_key = f"body_{rec['run_id']}_{draft_revision}"
    if d.get("body"):
        subj = st.text_input("Subject", d.get("subject") or "", key=subject_key)
        body = st.text_area("Body", d.get("body") or "", height=220, key=first_body_key)
        if st.button("💾 Save first-touch edits", key=f"save_first_touch_{rec['run_id']}"):
            saved = store.get(rec["run_id"])
            if saved:
                saved_draft = saved.get("draft") or {}
                changed = subj != (saved_draft.get("subject") or "") or body != (saved_draft.get("body") or "")
                saved_draft["subject"] = subj
                saved_draft["body"] = body
                saved["draft"] = saved_draft
                if changed:
                    saved.pop("followups", None)
                store.save(saved)
                st.toast("First-touch draft saved; follow-ups reset if the text changed")
                st.rerun()
        st.caption(f"Angle: {d.get('angle')} · sources used: {', '.join(d.get('sources_used') or [])}")
        if d.get("review_checks"): st.caption("Check before sending: " + " · ".join(d["review_checks"]))
    else:
        st.warning("No usable draft is saved. " + (d.get("angle") or rec.get("draft_blocked_reason") or "The account is not eligible under the current score and trigger rules."))

    draft_action = "🔄 Regenerate first-touch draft (up to 3 model calls)" if d.get("body") else "✉️ Generate first-touch draft (up to 3 model calls)"
    st.caption("This refreshes the saved score first. It uses saved research only; no research or email-enrichment credits are used. A JSON-format repair and one fresh validation retry are allowed. Drafting runs only when the current trigger is within 90 days and no reject gate is active. Nothing is sent.")
    if st.button(draft_action, key=f"generate_or_redraft_{rec['run_id']}"):
        try:
            with st.spinner("Refreshing score and drafting…"):
                updated = redraft(rec["run_id"])
            if (updated.get("draft") or {}).get("body"):
                st.success("Fresh first-touch draft saved for review. Nothing was sent.")
            else:
                st.warning(updated.get("draft_blocked_reason") or "Draft remains blocked by the current score or evidence gates.")
            st.rerun()
        except Exception as e:
            st.error(f"Could not generate the first-touch draft: {e}")

    with st.expander("Instantly campaign enrollment"):
        sync = rec.get("instantly_sync") or {}
        outreach_status = rec.get("outreach_status") or "not enrolled"
        st.caption("The app sends the reviewed lead and its draft variables to Instantly. Adding a lead to an active campaign can start sending immediately; nothing is added until you confirm below. In Instantly, keep both ‘Stop sending emails on reply’ and ‘Stop Campaign for Company on Reply’ enabled.")
        if outreach_status in TERMINAL_OUTREACH_STATES or rec.get("followup_stop"):
            st.error(f"Outreach stopped: {outreach_status}. Do not re-enroll this contact.")
        elif sync.get("status") in ("submitted", "already_present"):
            st.success(f"Instantly status: {sync['status']} · campaign `{sync.get('campaign_id')}`")
            last_event = sync.get("last_event") or {}
            if last_event:
                st.caption(f"Latest event: {last_event.get('event_type')} · {last_event.get('timestamp')}")
        else:
            missing_settings = []
            if not has("INSTANTLY_API_KEY"):
                missing_settings.append("INSTANTLY_API_KEY")
            if not env("INSTANTLY_CAMPAIGN_ID"):
                missing_settings.append("INSTANTLY_CAMPAIGN_ID")
            if missing_settings:
                st.info("Set these settings in the project's .env to connect Instantly: " + ", ".join(missing_settings))
            eligible = (
                rec.get("review") == "approved"
                and s.get("version") == SCORE_VERSION
                and s.get("trigger_ready")
                and s.get("tier") != "reject"
                and s.get("email_ready")
                and bool(d.get("subject") and d.get("body"))
                and outreach_status not in TERMINAL_OUTREACH_STATES
            )
            if not eligible:
                st.caption("To enable enrollment: refresh the score, verify the trigger and email, save a first-touch draft, and approve this account after review.")
            st.warning("Before proceeding, confirm the campaign is paused or that its schedule and copy are ready. Enrollment into an active campaign may send the first email and start its sequence.")
            confirmed = st.checkbox(
                "I reviewed this recipient and draft, have founder approval, and intend to add this lead to the configured campaign.",
                key=f"instantly_confirm_{rec['run_id']}",
                disabled=not eligible or bool(missing_settings),
            )
            if st.button(
                "Add approved lead to Instantly",
                key=f"instantly_add_{rec['run_id']}",
                disabled=not eligible or bool(missing_settings) or not confirmed,
            ):
                try:
                    with st.spinner("Adding one approved lead to Instantly…"):
                        updated = enroll_record(rec["run_id"])
                    st.success("Lead submitted to Instantly. No batch was added.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not add this lead to Instantly: {e}")

    st.subheader("Follow-up drafts (editable; not sent from this page)")
    if rec.get("outreach_safety_warning"):
        st.warning(rec["outreach_safety_warning"])
    st.caption("Prepare 3–5 follow-ups after the first email. The three supplied styles rotate: Right contact → Yes or no / call → Timing → Right contact → Yes or no / call. Each step adds one new value angle (participation visibility, team movement challenge, expert-led session, employee app, small pilot) in an order chosen by the trigger, so no angle repeats and no new company research is needed. The model personalises only the value line; if it fails, the same message is built from approved wording and flagged. Drafts are editable and nothing is sent here. Stop if the prospect replies, opts out, or the address bounces.")
    st.caption("The rotating subject lines may start separate email threads. If you need each message to stay in the original thread, edit the subject to use Re: followed by the first-touch subject.")
    step_options = list(range(1, MAX_FOLLOWUP_STEPS + 1))
    step_key = f"followup_step_{rec['run_id']}"
    if step_key in st.session_state and st.session_state[step_key] not in step_options:
        del st.session_state[step_key]
    step = st.selectbox(
        "Follow-up step",
        options=step_options,
        format_func=lambda n: f"Follow-up {n} · touch {n + 1} of {MAX_SEQUENCE_TOUCHES}",
        key=step_key,
    )
    rotation_template = followup_style_for_step(step)
    step_angle = value_angle_for_step(step, f.get("trigger_type"))
    st.caption(f"Round-robin style for this step: **{rotation_template['label']}** · value angle: **{step_angle['label']}** ({step_angle['offer']})")
    current_subject = st.session_state.get(subject_key, d.get("subject") or "")
    current_body = st.session_state.get(first_body_key, d.get("body") or "")
    first_touch_unsaved = current_subject != (d.get("subject") or "") or current_body != (d.get("body") or "")
    saved_followups = rec.get("followups") or {}
    missing_prior = [n for n in range(1, step) if not (saved_followups.get(str(n)) or {}).get("body")]
    if first_touch_unsaved:
        st.info("Save first-touch edits before generating a follow-up. Changing the first touch resets the saved follow-up sequence.")
    elif missing_prior:
        st.info(f"Draft and save Follow-up {missing_prior[0]} first. Each later message uses the earlier drafts to avoid repeating their value or wording.")
    if rec.get("followup_stop") or outreach_status in TERMINAL_OUTREACH_STATES:
        st.error("Follow-up drafting is stopped because this contact replied, bounced, or unsubscribed.")
    elif not d.get("body"):
        st.info("Generate the first-touch draft above before creating a follow-up.")
    elif st.button(f"✉️ Generate follow-up {step} (touch {step + 1} of {MAX_SEQUENCE_TOUCHES})", key=f"followup_generate_{rec['run_id']}_{step}", disabled=first_touch_unsaved or bool(missing_prior) or bool(rec.get("followup_stop"))):
        try:
            with st.spinner("Drafting follow-up…"):
                rec = draft_followup(rec["run_id"], int(step))
            st.success("Follow-up draft saved for review. Nothing was sent.")
        except Exception as e:
            st.error(f"Could not generate the follow-up: {e}")

    followup = (rec.get("followups") or {}).get(str(step))
    if followup:
        if not followup.get("body"):
            st.warning("The saved research and prior messages did not support another distinct angle. Review the account for a different relevant offer, or stop the sequence; do not invent new company information.")
        else:
            rev = followup.get("revision", 1)
            subject_key = f"followup_subject_{rec['run_id']}_{step}_{rev}"
            body_key = f"followup_body_{rec['run_id']}_{step}_{rev}"
            subject_label = "Follow-up subject (new subject; may start a separate thread)" if followup.get("template_id") else "Follow-up subject (reply in the same thread)"
            st.caption(f"Template: {rotation_template['label']} · angle: {followup.get('angle') or '—'} · revision {rev}")
            if followup.get("fallback"):
                st.warning("The model did not return a usable value line, so this draft uses the approved fallback wording for this angle. Personalise the middle line before sending, or regenerate.")
            st.text_input(subject_label, followup.get("subject") or "", key=subject_key)
            st.text_area("Follow-up body", followup.get("body") or "", height=180, key=body_key)
            if followup.get("review_checks"):
                st.caption("Check before sending: " + " · ".join(followup["review_checks"]))
            if st.button("💾 Save follow-up edits", key=f"save_followup_{rec['run_id']}_{step}_{rev}"):
                saved = store.get(rec["run_id"])
                if saved:
                    item = (saved.get("followups") or {}).get(str(step), {})
                    new_subject = st.session_state.get(subject_key, item.get("subject") or "")
                    new_body = st.session_state.get(body_key, item.get("body") or "")
                    changed = new_subject != (item.get("subject") or "") or new_body != (item.get("body") or "")
                    item["subject"] = new_subject
                    item["body"] = new_body
                    saved.setdefault("followups", {})[str(step)] = item
                    if changed:
                        for later in list(saved["followups"]):
                            if later.isdigit() and int(later) > int(step):
                                saved["followups"].pop(later, None)
                    store.save(saved)
                    st.toast("Follow-up edits saved")
                    st.rerun()

    rb = st.columns([1, 1, 2])
    if rb[0].button("♻️ Re-score + refresh draft", key=f"rescore_{rec['run_id']}"):
        with st.spinner("Re-scoring saved evidence and preparing a fresh draft…"):
            updated = redraft(rec["run_id"])
        if (updated.get("draft") or {}).get("body"):
            st.toast("Score and first-touch draft refreshed. Nothing was sent.")
        else:
            st.warning(updated.get("draft_blocked_reason") or "No draft generated; check the trigger and review holds.")
        st.rerun()
    if rb[1].button("👤 Re-pick buyer + reveal email (1 Prospeo credit)", key=f"rebuyer_{rec['run_id']}"):
        with st.spinner("Matching…"): refresh_buyer(rec["run_id"], reveal=True)
        st.rerun()
    if rb[2].button("🔍 Re-search Prospeo (1 search credit if results) + reveal (1 credit if verified)", key=f"research_{rec['run_id']}"):
        with st.spinner("Searching…"): refresh_buyer(rec["run_id"], reveal=True, research_people=True)
        st.rerun()
    r = st.columns(4)
    if r[0].button("✅ Approve", key=f"ok_{rec['run_id']}"): store.set_review(rec["run_id"], "approved"); st.toast("Approved"); st.rerun()
    if r[1].button("⏸ Hold", key=f"hold_{rec['run_id']}"): store.set_review(rec["run_id"], "hold"); st.toast("On hold"); st.rerun()
    if r[2].button("❌ Reject", key=f"rej_{rec['run_id']}"): store.set_review(rec["run_id"], "rejected"); st.toast("Rejected"); st.rerun()
    if r[3].button("🗑 Delete row", key=f"del_{rec['run_id']}"): store.delete(rec["run_id"]); st.rerun()
    if rec.get("errors"):
        with st.expander(f"Errors ({len(rec['errors'])})"): st.write(rec["errors"])
    with st.expander("Raw record (JSON)"): st.json(rec, expanded=False)

# ---------- pages ----------
if page == "Dashboard":
    st.title("Review queue")
    rows = store.all_rows()
    if not rows:
        st.info("No accounts yet. Go to **Qualify a company** and run the Expereo fixture, or **Discover** to pull candidates.")
    else:
        df = pd.DataFrame(rows)
        m = st.columns(5)
        m[0].metric("Accounts", len(df)); m[1].metric("Priority", int((df.tier == "priority").sum())); m[2].metric("Standard", int((df.tier == "standard").sum()))
        m[3].metric("Nurture / reject", int(df.tier.isin(["nurture", "reject"]).sum())); m[4].metric("Approved", int((df.review == "approved").sum()))
        ch = st.columns(2)
        ch[0].altair_chart(alt.Chart(df).mark_bar().encode(x=alt.X("tier:N", sort=["priority", "standard", "nurture", "reject"], title=None), y="count()",
                           color=alt.Color("tier:N", scale=alt.Scale(domain=list(TIER_COLOR), range=list(TIER_COLOR.values())), legend=None)).properties(height=200, title="By tier"), width="stretch")
        ch[1].altair_chart(alt.Chart(df).mark_bar().encode(x=alt.X("entry:N", title=None), y="count()", color=alt.value("#2563eb")).properties(height=200, title="By entry point"), width="stretch")
        f1, f2 = st.columns([1, 3])
        tiers = f1.multiselect("Tier", list(TIER_COLOR), default=list(TIER_COLOR))
        q = f2.text_input("Search company / trigger")
        v = df[df.tier.isin(tiers)]
        if q: v = v[v.apply(lambda r: q.lower() in str(r.to_dict()).lower(), axis=1)]
        show = v[["company", "entry", "trigger_type", "trigger_date", "score", "tier", "buyer_name", "buyer_title", "email_status", "review", "mode"]]
        st.dataframe(show, hide_index=True, width="stretch",
                     column_config={"score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%d")})
        path = store.export_csv()
        st.download_button("⬇ Download review_queue.csv", open(path, "rb").read(), "review_queue.csv", "text/csv")

elif page == "Qualify a company":
    st.title("Qualify a company")
    st.caption("One company in, one scored and drafted row out. Fixture mode replays saved evidence with no network. Live mode calls Exa, Crawl4AI, Parallel, Apollo for company facts, Prospeo for people and verified email, and the model.")
    with st.form("q"):
        c = st.columns([2, 2, 2])
        company = c[0].text_input("Company", "Expereo"); domain = c[1].text_input("Domain", "expereo.com")
        entry = c[2].selectbox("Entry point", list(ENTRY_LABEL), format_func=lambda k: ENTRY_LABEL[k])
        seed = st.text_input("Seed URL (optional: the press release or article that surfaced this company)")
        c2 = st.columns([1, 1, 2])
        live = c2[0].checkbox("Live run (spends a few cents of Exa/Parallel)", value=False)
        reveal = c2[1].checkbox("Reveal verified email (1 Prospeo credit)", value=paid_reveal_allowed(), disabled=not live)
        go = st.form_submit_button("▶ Run", type="primary")
    if go:
        steps = {}
        with st.status("Running the engine…", expanded=True) as status:
            def prog(stage, msg):
                st.write(f"**{stage}** — {msg}")
            try:
                rec = qualify(company, domain, entry, seed or None, "live" if live else "fixture", progress=prog, reveal_email=reveal if live else False)
                status.update(label=f"Done · {rec['score']['tier']} · {rec['score']['total']}/100", state="complete", expanded=False)
                st.session_state["last_run"] = rec["run_id"]
            except Exception as e:
                status.update(label="Failed", state="error"); st.exception(e); rec = None
        if rec: render_account(rec)

    st.divider()
    st.subheader("Or upload a CSV of companies")
    st.caption("Columns: company, domain. Optional: entry (award | new_hr_leader | new_office | restructuring | growth | calendar | auto), seed_url. Up to 25 rows per batch.")
    tmpl = "company,domain,entry,seed_url\nExpereo,expereo.com,award,\nMajid Al Futtaim,majidalfuttaim.com,new_hr_leader,\n"
    st.download_button("⬇ Download a template CSV", tmpl, "wellbayt_batch_template.csv", "text/csv")
    up = st.file_uploader("Upload CSV", type=["csv"])
    if up is not None:
        try:
            bdf = pd.read_csv(up).fillna("")
            bdf.columns = [c.strip().lower() for c in bdf.columns]
            missing = [c for c in ("company", "domain") if c not in bdf.columns]
            if missing:
                st.error(f"CSV is missing columns: {missing}")
            else:
                if "entry" not in bdf.columns: bdf["entry"] = "auto"
                if "seed_url" not in bdf.columns: bdf["seed_url"] = ""
                bdf["entry"] = bdf["entry"].replace("", "auto")
                bdf = bdf[bdf["domain"].astype(str).str.strip() != ""].head(25)
                st.dataframe(bdf[["company", "domain", "entry", "seed_url"]], hide_index=True, width="stretch")
                bc = st.columns([1, 1, 2])
                blive = bc[0].checkbox("Live batch (≈2 cents + up to 1 Prospeo search credit per company)", value=True, key="batch_live")
                breveal = bc[1].checkbox("Reveal verified emails (1 Prospeo credit each)", value=paid_reveal_allowed(), key="batch_reveal", disabled=not blive)
                if bc[2].button(f"▶ Run batch of {len(bdf)}", type="primary"):
                    results = []
                    prog = st.progress(0, text="Starting…")
                    for i, row in enumerate(bdf.itertuples(index=False), 1):
                        prog.progress(i / len(bdf), text=f"{i}/{len(bdf)} · {row.company}")
                        with st.status(f"{row.company} ({row.domain})", expanded=False) as stt:
                            try:
                                r = qualify(str(row.company), str(row.domain), str(row.entry) or "auto", str(row.seed_url) or None,
                                            "live" if blive else "fixture", progress=lambda s, m: st.write(f"**{s}** — {m}"), reveal_email=breveal if blive else False)
                                stt.update(label=f"{row.company} · {r['score']['tier']} · {r['score']['total']}/100", state="complete")
                                b = r.get("buyer") or {}
                                results.append({"company": r["facts"].get("company_name") or row.company, "tier": r["score"]["tier"], "score": r["score"]["total"],
                                                "trigger": r["facts"].get("trigger_type"), "date": r["facts"].get("trigger_date"), "buyer": b.get("name"), "title": b.get("title"),
                                                "email_status": b.get("email_status"), "holds": ", ".join(r["score"]["holds"]), "errors": len(r["errors"])})
                            except Exception as e:
                                stt.update(label=f"{row.company} · failed", state="error"); st.write(str(e)[:300])
                                results.append({"company": row.company, "tier": "error", "score": 0, "errors": 1})
                    prog.progress(1.0, text="Batch done")
                    st.success(f"{len(results)} companies processed. Open Dashboard or Account detail to review drafts.")
                    st.dataframe(pd.DataFrame(results), hide_index=True, width="stretch",
                                 column_config={"score": st.column_config.ProgressColumn("score", min_value=0, max_value=100, format="%d")})
        except Exception as e:
            st.exception(e)

elif page == "Discover":
    st.title("Discover candidates")
    st.caption("Two entry points. Awards: 2026 Best Workplaces UAE winners. Triggers: new HR leaders, new UAE offices, restructuring. Exa finds the pages, the model lists the companies, you choose what to qualify.")
    c = st.columns([2, 1, 1])
    kind = c[0].selectbox("Entry point", list(discover.QUERIES), format_func=lambda k: ENTRY_LABEL.get(k, k))
    n = c[1].number_input("Results", 5, 25, 10)
    if c[2].button("🔎 Search (1 Exa call + 1 model call)", type="primary"):
        with st.spinner("Searching…"):
            try:
                found = discover.run(kind, int(n)); st.success(f"{len(found)} candidates added")
            except Exception as e: st.exception(e)
    cands = discover.load()
    if cands:
        df = pd.DataFrame(cands)
        st.dataframe(df[["company", "entry", "event", "event_date", "domain_guess", "uae_link", "source_url"]], hide_index=True, width="stretch",
                     column_config={"source_url": st.column_config.LinkColumn("source")})
        st.subheader("Qualify one")
        pick = st.selectbox("Candidate", [f"{c['company']} · {c['entry']}" for c in cands])
        cand = cands[[f"{c['company']} · {c['entry']}" for c in cands].index(pick)]
        d = st.text_input("Confirm domain", cand.get("domain_guess") or "")
        live = st.checkbox("Live run", value=True, key="disc_live")
        if st.button("▶ Qualify this company"):
            with st.status("Running…", expanded=True) as status:
                try:
                    rec = qualify(cand["company"], d, cand["entry"], cand.get("source_url"), "live" if live else "fixture", progress=lambda s, m: st.write(f"**{s}** — {m}"))
                    status.update(label=f"Done · {rec['score']['tier']} · {rec['score']['total']}/100", state="complete", expanded=False)
                    render_account(rec)
                except Exception as e:
                    status.update(label="Failed", state="error"); st.exception(e)
    else:
        st.info("No candidates yet. Run a search.")

elif page == "Account detail":
    st.title("Account detail")
    rows = store.all_rows()
    if not rows: st.info("Nothing in the queue yet.")
    else:
        labels = [f"{r['company']} · {r['tier']} · {r['score']} · {r['run_id']}" for r in rows]
        default = next((i for i, r in enumerate(rows) if r["run_id"] == st.session_state.get("last_run")), 0)
        pick = st.selectbox("Account", labels, index=default)
        render_account(store.get(rows[labels.index(pick)]["run_id"]))

elif page == "Costs":
    st.title("What it costs")
    if not LEDGER.exists(): st.info("No API calls logged yet.")
    else:
        df = pd.read_csv(LEDGER)
        df["cost_usd"] = pd.to_numeric(df.cost_usd, errors="coerce").fillna(0); df["credits"] = pd.to_numeric(df.credits, errors="coerce").fillna(0)
        m = st.columns(4)
        m[0].metric("API calls", len(df)); m[1].metric("Spend (USD, list price)", f"${df.cost_usd.sum():.3f}")
        m[2].metric("Contact credits", int(df.credits.sum())); m[3].metric("Accounts in queue", len(store.all_rows()))
        n = max(len(store.all_rows()), 1)
        st.caption(f"≈ ${df.cost_usd.sum()/n:.3f} and {df.credits.sum()/n:.1f} credits per account so far. At 400 accounts/month that is about ${df.cost_usd.sum()/n*400:.0f} plus credits. Crawl4AI and the Jarvis gateway are self-hosted / existing accounts.")
        by = df.groupby("vendor").agg(calls=("endpoint", "count"), usd=("cost_usd", "sum"), credits=("credits", "sum"), avg_ms=("ms", "mean")).reset_index()
        st.dataframe(by, hide_index=True, width="stretch")
        st.altair_chart(alt.Chart(by).mark_bar().encode(x="vendor:N", y="calls:Q", color=alt.value("#2563eb")).properties(height=200), width="stretch")
        with st.expander("Every call"): st.dataframe(df.sort_values("ts", ascending=False), hide_index=True, width="stretch")

elif page == "System":
    st.title("System")
    if st.button("Check Crawl4AI token (one free /md call)"):
        probe = crawl.probe()
        (st.success if probe.get("ok") else st.error)(f"Crawl4AI /md: {probe.get('status')} · {probe.get('detail')}")
        if not probe.get("ok"):
            st.caption("/health answers without a token, so a green sidebar does not prove pages are being read. If this says 401, make CRAWL4AI_API_TOKEN in .env match the token the container was started with, then restart Streamlit.")
    st.json({"crawl4ai": crawl.health(), "model": env("JARVISLABS_MODEL_ID"), "gateway": env("JARVISLABS_BASE_URL"),
             "keys_present": {k: has(k) for k in ("EXA_API_KEY", "PARALLEL_API_KEY", "APOLLO_API_KEY", "PROSPEO_API_KEY", "JARVISLABS_API_KEY", "ANTHROPIC_API_KEY", "CRAWL4AI_API_TOKEN", "INSTANTLY_API_KEY", "INSTANTLY_WEBHOOK_SECRET")},
             "instantly_campaign_configured": has("INSTANTLY_CAMPAIGN_ID"),
             "paid_contact_reveal_default": paid_reveal_allowed(), "fixtures": ["expereo.com"]})
    st.markdown("""
**How one account flows**

1. **Exa** finds dated pages about the company for the chosen entry point (award press release, HR appointment, new office, restructuring).
2. **Crawl4AI** (Docker on this Mac) reads the strongest pages in full, plus the company site. Free.
3. **Parallel** answers the verification questions: UAE presence, headcount, HR leader, the event date.
4. **Apollo** adds no-cost company facts only. **Prospeo** is the only people-search and email provider. A search costs 1 credit when it returns results; a verified email reveal costs 1 credit.
5. **GLM 5.3 Flash** on the Jarvis gateway extracts cited facts as JSON. It never scores.
6. **Python** scores 7 dimensions out of 100 and applies gates and holds.
7. **GLM** drafts a 60–90 word first touch. It stays in the queue until you approve the account.
8. **Instantly API v2** receives one approved, verified contact and its draft variables after a deliberate click. Adding a lead to an active campaign may start sending immediately.
9. **Instantly webhooks** can update sent, reply, bounce, and unsubscribe status. The webhook receiver needs a separate public HTTPS endpoint and a webhook-enabled Instantly plan.
""")
