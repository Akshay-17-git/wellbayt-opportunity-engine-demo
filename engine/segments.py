"""Deterministic segmentation for email personalisation: industry, role, location, size and the
terminology each segment uses. No claims, no numbers; only framing hints the drafting model may use."""
from __future__ import annotations

import re

INDUSTRY_RULES = [
    ("hospitality", r"hotel|hospitality|resort|restaurant|f&b|catering|leisure", "colleagues, properties, front-of-house and back-of-house teams, shift rosters",
     "shift-based teams across several properties; activities need to fit around rosters and peak periods"),
    ("aviation", r"airline|aviation|airport|aircraft|cargo|dnata|flight", "crew, ground staff, operations teams, rosters",
     "large shift-based and dispersed workforce; crew and ground teams rarely sit at a desk"),
    ("financial_services", r"bank|asset manag|investment|wealth|fintech|capital|fund|financial", "associates, front office, business units",
     "desk-based, high-pressure teams; reporting and discretion matter to leadership"),
    ("insurance", r"insur|takaful|reinsur|underwrit", "colleagues, business units, regional teams",
     "desk-based regional teams; employee programmes are often run centrally and need local uptake"),
    ("real_estate", r"real estate|property|realty|valuation|developer|construction|contracting", "teams, site staff, advisory teams",
     "a mix of office and site-based staff; programmes need to reach people who are not always in the office"),
    ("professional_services", r"consult|advisory|law firm|legal|audit|accounting|tax|agency|recruit", "fee earners, teams, practice groups",
     "billable-hour pressure; activities need to be short and easy to join"),
    ("retail", r"retail|mall|e-?commerce|store|supermarket|fashion|consumer", "store teams, frontline colleagues, head office",
     "frontline store teams plus a head office; participation visibility across sites is the usual gap"),
    ("healthcare", r"health|hospital|clinic|pharma|medical|care", "clinical and non-clinical staff, departments",
     "shift-based clinical staff; programmes must respect clinical schedules"),
    ("technology", r"software|saas|tech|digital|telecom|connectivity|network|data|ai\b|platform", "engineers, product teams, squads",
     "desk-based, remote-friendly teams; app-based formats fit well"),
    ("logistics", r"logistic|shipping|freight|port|transport|supply chain|parking|mobility", "drivers, operations staff, depot teams",
     "field and operations staff; mobile-first formats reach them better than office sessions"),
    ("energy_industrial", r"energy|oil|gas|utility|manufactur|industrial|engineering|chemical", "plant staff, engineers, site teams",
     "site-based workforce with safety culture; wellbeing often sits with HSE as well as HR"),
    ("public_sector", r"government|ministry|authority|municipal|public sector|semi-government|p\.j\.s\.c", "employees, departments, directorates",
     "structured approvals; pilots with one department are the usual route"),
    ("education", r"school|university|college|education|academy", "faculty, staff, academic year",
     "term-time calendar; programmes need to fit the academic year"),
]

ROLE_BANDS = [
    ("c_suite", r"\bchief\b|\bchro\b|\bcpo\b|\bcoo\b|\bceo\b|\bgroup head\b|\bgeneral manager\b|\bmanaging director\b",
     "wants outcomes and visibility; talk participation reporting, pilot scope and low admin for their team"),
    ("head_director", r"\bhead of\b|\bdirector\b|\bvp\b|\bvice president\b|\bsvp\b",
     "owns programme design; talk formats, pilot with one team and what HR sees afterwards"),
    ("manager", r"\bmanager\b|\blead\b|\bpartner\b|\bhrbp\b|\bbusiness partner\b",
     "runs it day to day; talk ease of running, employee self-service and no extra admin"),
    ("specialist", r"\bexecutive\b|\bspecialist\b|\bofficer\b|\bcoordinator\b|\badvisor\b|\bgeneralist\b",
     "may not be the decision maker; keep it light, ask who owns it, offer something easy to forward"),
]

SIZE_BANDS = [(0, 50, "very_small"), (50, 250, "small"), (250, 1000, "mid"), (1000, 5000, "large"), (5000, 10**9, "enterprise")]


def _industry(text: str) -> tuple[str, str, str]:
    t = (text or "").lower()
    for key, pattern, terms, note in INDUSTRY_RULES:
        if re.search(pattern, t):
            return key, terms, note
    return "other", "teams, employees", "treat as a general office workforce unless the evidence says otherwise"


def _role(title: str) -> tuple[str, str]:
    t = (title or "").lower()
    for key, pattern, note in ROLE_BANDS:
        if re.search(pattern, t):
            return key, note
    return "unknown", "role unknown; keep the ask light and confirm ownership"


def _size_band(n: int | None) -> str:
    if n is None:
        return "unknown"
    for lo, hi, label in SIZE_BANDS:
        if lo <= n < hi:
            return label
    return "unknown"


def segment(rec: dict) -> dict:
    facts = rec.get("facts") or {}
    org = rec.get("org") or {}
    buyer = rec.get("buyer") or {}
    industry_text = " ".join(str(x or "") for x in (org.get("industry"), org.get("short_description"), facts.get("what_they_do"), rec.get("company")))
    industry, terminology, industry_note = _industry(industry_text)
    role, role_note = _role(buyer.get("title") or facts.get("hr_leader_title") or "")
    city = buyer.get("city") or org.get("city") or ""
    country = buyer.get("country") or ("United Arab Emirates" if facts.get("uae_presence") == "confirmed" else org.get("country") or "")
    uae = facts.get("employees_uae")
    size_n = uae or facts.get("employees_global") or org.get("estimated_num_employees")
    return {
        "industry": industry,
        "industry_terminology": terminology,
        "industry_note": industry_note,
        "role_band": role,
        "role_note": role_note,
        "location": ", ".join(x for x in (city, country) if x),
        "size_band": _size_band(size_n),
        "size_basis": "uae_headcount" if uae else ("global_headcount" if size_n else "unknown"),
        "trigger_type": facts.get("trigger_type"),
        "insight": facts.get("hook") or facts.get("trigger_summary"),
        "program_signal": facts.get("program_signal_evidence"),
    }
