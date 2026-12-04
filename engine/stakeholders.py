"""Stakeholder map: three to five people per account, across HR functions and business units, instead of one buyer.

Why: in an enterprise (Dubai Holding, Emirates Group, Majid Al Futtaim) the Chief People Officer is rarely the person who
runs the well-being programme. The map keeps the primary buyer and adds the most senior contact in each other function
(well-being, culture and engagement, rewards, HR business partnering, learning) and in each business unit named in a
title, so an outreach does not land in one inbox and hope. Reviewer-entered names ("seeds") always make the map.
Pure Python, no network: it ranks what the people search already returned."""
import re

MIN_STAKEHOLDERS = 3
MAX_STAKEHOLDERS = 5

# Ordered by how useful the function is for a well-being programme conversation. First match wins.
FUNCTIONS = [
    ("wellbeing", "Well-being", r"\bwell-?being\b|\bwellness\b|\bemployee health\b|\bhealth\s*&\s*well"),
    ("culture_engagement", "Culture & engagement", r"\bculture\b|\bengagement\b|\binclusion\b|\bdiversity\b|\bemployee experience\b|\bpeople experience\b|\binternal comm"),
    ("rewards_benefits", "Rewards & benefits", r"\brewards?\b|\bbenefits\b|\bcompensation\b|\btotal reward"),
    ("hr_leadership", "HR leadership", r"\bchief people\b|\bchief human\b|\bchro\b|\bcpo\b|\bhead of (people|hr|human)|\b(hr|people|human resources) director\b|"
                                      r"\bdirector[,\s-]+(of\s+)?(people|hr|human)|\bvp[,\s]+(people|hr|human)|\bvice president[,\s]+(of\s+)?(people|hr|human)|\bsvp\b"),
    ("hr_business_partner", "HR business partner", r"\bbusiness partner\b|\bhrbp\b"),
    ("talent_learning", "Talent & learning", r"\blearning\b|\bl&d\b|\btalent\b|\borgani[sz]ational development\b|\bcapability\b|\bdevelopment\b"),
    ("hr_generalist", "HR generalist", r"\bhuman resources?\b|\bhr\b|\bpeople\b"),
]
FUNCTION_LABEL = {k: label for k, label, _ in FUNCTIONS}

# Seniority: lower is more senior. Associates, analysts and plain executives are not programme decision makers.
SENIORITY = [
    (0, r"\bchief\b|\bchro\b|\bcpo\b|\bceo\b|\bcoo\b|\bgroup head\b|\bmanaging director\b"),
    (1, r"\bsvp\b|\bevp\b|\bvice president\b|\bvp\b"),
    (2, r"\bhead\b|\bdirector\b"),
    (3, r"\bsenior manager\b|\bsenior .*business partner\b|\bbusiness partner\b|\bhrbp\b|\blead\b"),
    (4, r"\bmanager\b|\bpartner\b"),
    (6, r"\bsenior\b|\bspecialist\b|\bofficer\b|\badvisor\b|\bgeneralist\b|\bexecutive\b"),
    (8, r"\bassociate\b|\banalyst\b|\bcoordinator\b|\bonboarding\b|\bassistant\b|\bintern\b|\bdeveloper\b"),
]
MAX_ELIGIBLE_SENIORITY = 4   # below manager level only fills gaps when nothing else exists

NOISE_UNIT_WORDS = {"the", "group", "holding", "holdings", "llc", "pjsc", "ltd", "limited", "plc", "inc", "co", "company"}


def seniority_rank(title: str | None) -> int:
    t = (title or "").lower()
    for rank, pattern in SENIORITY:
        if re.search(pattern, t):
            return rank
    return 5


def classify_function(title: str | None) -> tuple[str, str]:
    t = (title or "").lower()
    for key, label, pattern in FUNCTIONS:
        if re.search(pattern, t):
            return key, label
    return "other", "Other"


def _company_words(company: str | None) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9&]+", (company or "").lower()) if w not in NOISE_UNIT_WORDS]


def extract_unit(title: str | None, company: str | None) -> str | None:
    """Business unit or vertical named inside a title.
    "Chief Human Resources Officer Dubai Holding Hospitality & Land Estates" -> "Hospitality & Land Estates"
    "Human Resources - DHGS" -> "DHGS"; "Senior Executive - People Department" -> None (that is a function, not a unit)."""
    raw = (title or "").strip()
    if not raw:
        return None
    text = raw
    words = _company_words(company)
    if words:
        m = re.search(r"(?i)\b" + r"\s+(?:group\s+|holding\s+|holdings\s+)?".join(re.escape(w) for w in words) + r"\b(.*)$", text)
        if m:
            tail = m.group(1).strip(" -–|,:()")
            tail = re.sub(r"(?i)^(group|holding|holdings|llc|pjsc)\b\s*", "", tail).strip(" -–|,:()")
            if tail and not _is_function_phrase(tail):
                before = text[: m.start()].rstrip()
                if before.endswith((",", "-", "–", "|", "(")):      # "HR Director, Emirates Flight Catering": keep the brand in the unit
                    return _clean_unit(text[m.start():].strip(" ()"))
                return _clean_unit(tail)
            text = text[: m.start()].strip(" -–|,:()")
            text = re.sub(r"(?i)\s+(at|for|of)$", "", text)
    # "Function - Unit", "Function, Unit", "Function | Unit", "Function (Unit)", "Function at Unit"
    for sep in (" - ", " – ", " | ", ", ", " at ", " for "):
        if sep in text:
            head, tail = text.rsplit(sep, 1)
            tail = tail.strip(" ()")
            if tail and not _is_function_phrase(tail) and not re.fullmatch(r"(?i)(uae|dubai|abu dhabi|mena|middle east|gcc)", tail):
                return _clean_unit(tail)
    m = re.search(r"\(([^)]+)\)", text)
    if m and not _is_function_phrase(m.group(1)):
        return _clean_unit(m.group(1))
    m = re.search(r"\b([A-Z]{3,6})\b", text)   # DHGS, DHRE, MAF
    if m and m.group(1) not in ("HR", "HRBP", "CHRO", "CPO", "CEO", "COO", "SVP", "EVP", "UAE", "MENA", "GCC", "CIPD", "SHRM", "MBA"):
        return m.group(1)
    return None


def _is_function_phrase(s: str) -> bool:
    key, _ = classify_function(s)
    s_l = s.lower()
    return key != "other" or bool(re.search(r"\b(department|officer|manager|executive|lead|head|director|chief|partner|associate|specialist|analyst)\b", s_l))


def _clean_unit(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip(" -–|,:.")
    return s[:60]


def annotate(person: dict, company: str | None) -> dict:
    """Return a copy with function, unit, seniority and location flags filled in."""
    p = dict(person)
    key, label = classify_function(p.get("title"))
    p["function"] = key
    p["function_label"] = label
    p["unit"] = p.get("unit") or extract_unit(p.get("title"), company)
    p["seniority_rank"] = seniority_rank(p.get("title"))
    return p


def _in_uae(p: dict) -> bool:
    return (p.get("country") or "").lower() in ("united arab emirates", "uae", "ae") or \
        (p.get("city") or "").lower() in ("dubai", "abu dhabi", "sharjah", "ajman", "ras al khaimah", "fujairah")


def _same_person(a: dict, b: dict) -> bool:
    if a.get("id") and a.get("id") == b.get("id"):
        return True
    if a.get("linkedin") and a.get("linkedin") == b.get("linkedin"):
        return True
    return _norm_name(a.get("name")) == _norm_name(b.get("name")) and bool(_norm_name(a.get("name")))


def _norm_name(name: str | None) -> str:
    n = re.sub(r"[^a-z ]", "", (name or "").lower().replace("[surname hidden]", ""))
    n = re.sub(r"^(dr|mr|mrs|ms|eng)\s+", "", n.strip())
    return re.sub(r"\s+", " ", n).strip()


def parse_seed_lines(text: str) -> list[dict]:
    """Reviewer input, one person per line: "Name, Title, Unit" (title and unit optional)."""
    out = []
    for line in (text or "").splitlines():
        parts = [x.strip() for x in line.split(",")]
        if not parts or not parts[0]:
            continue
        out.append({"name": parts[0], "title": parts[1] if len(parts) > 1 and parts[1] else None,
                    "unit": parts[2] if len(parts) > 2 and parts[2] else None})
    return out


def merge_seeds(people: list[dict], seeds: list[dict]) -> list[dict]:
    """Seeds matched by name mark the found person as seeded (and may set the unit); unmatched seeds join the list as
    source="seed" with no email, so they appear in the map and can be revealed by name later."""
    out = [dict(p) for p in people]
    for s in seeds or []:
        hit = next((p for p in out if _norm_name(p.get("name")) == _norm_name(s.get("name"))), None)
        if hit:
            hit["seeded"] = True
            if s.get("unit"):
                hit["unit"] = s["unit"]
            if s.get("title") and not hit.get("title"):
                hit["title"] = s["title"]
        else:
            out.append({"id": None, "name": s["name"], "title": s.get("title"), "unit": s.get("unit"), "linkedin": None, "city": None,
                        "country": "United Arab Emirates", "has_email": None, "email": None, "email_status": "not_revealed",
                        "source": "seed", "seeded": True, "search_method": "entered by reviewer"})
    return out


def build_map(people: list[dict], buyer: dict | None, company: str | None, *, max_n: int = MAX_STAKEHOLDERS, min_n: int = MIN_STAKEHOLDERS) -> dict:
    """Pick the stakeholders. Order of preference:
    1. the buyer (primary, the one the first touch is written for);
    2. every reviewer-seeded person;
    3. the most senior UAE contact in each function not yet covered (well-being first);
    4. the most senior contact in each business unit not yet covered;
    5. if still under min_n, the next most senior eligible contacts.
    Returns {"stakeholders": [...], "functions_covered": [...], "units_covered": [...], "gaps": [...]}."""
    annotated = [annotate(p, company) for p in people]
    chosen: list[dict] = []

    def add(p: dict, role: str, reason: str) -> None:
        if len(chosen) >= max_n or any(_same_person(p, c) for c in chosen):
            return
        chosen.append(dict(p, role=role, reason=reason))

    if buyer:
        b = annotate(buyer, company)
        match = next((p for p in annotated if _same_person(p, b)), None)
        if match:
            for k in ("email", "email_status", "linkedin", "city", "country", "match_confidence"):
                if b.get(k) and not match.get(k):
                    match[k] = b[k]
            if b.get("email"):
                match["email_status"] = b.get("email_status")
        add(match or b, "primary", "First touch is written for this person")
    for p in sorted(annotated, key=lambda x: x["seniority_rank"]):
        if p.get("seeded"):
            add(p, "secondary", "Named by the Wellbayt team" + (f" · {p['unit']}" if p.get("unit") else ""))

    eligible = sorted([p for p in annotated if p["seniority_rank"] <= MAX_ELIGIBLE_SENIORITY], key=lambda x: (0 if _in_uae(x) else 1, x["seniority_rank"]))

    def cover_function(key: str, label: str) -> None:
        if key in {c["function"] for c in chosen}:
            return
        cand = next((p for p in eligible if p["function"] == key), None)
        if cand:
            add(cand, "secondary", f"Most senior {label} contact" + (f" · {cand['unit']}" if cand.get("unit") else ""))

    # programme-owning functions first, then one contact per business unit, then the generalist functions
    for key, label, _ in FUNCTIONS[:3]:
        cover_function(key, label)
    unit_candidates = sorted([p for p in annotated if p.get("unit") and p["seniority_rank"] <= MAX_ELIGIBLE_SENIORITY + 1],
                             key=lambda x: (0 if _in_uae(x) else 1, x["seniority_rank"]))
    for p in unit_candidates:
        unit = p["unit"]
        if unit.lower() not in {(c.get("unit") or "").lower() for c in chosen}:
            add(p, "secondary", f"Covers the {unit} unit")
    for key, label, _ in FUNCTIONS[3:]:
        cover_function(key, label)
    if len(chosen) < min_n:
        for p in eligible:
            add(p, "secondary", "Next most senior People contact")
    if len(chosen) < min_n:
        for p in sorted(annotated, key=lambda x: (0 if _in_uae(x) else 1, x["seniority_rank"])):
            add(p, "secondary", "Only remaining People contact (junior; use to find the owner)")

    functions_covered = list(dict.fromkeys(c["function"] for c in chosen))
    units_covered = list(dict.fromkeys(c["unit"] for c in chosen if c.get("unit")))
    gaps = []
    for key in ("wellbeing", "culture_engagement", "rewards_benefits"):
        if key not in functions_covered and not any(p["function"] == key for p in annotated):
            gaps.append(f"No {FUNCTION_LABEL[key].lower()} title found; ask the primary contact who owns it or add a name below")
    without_email = [c["name"] for c in chosen if not c.get("email")]
    if without_email:
        gaps.append(f"Email not yet revealed for: {', '.join(without_email)} (1 credit each via 'Set as buyer + reveal')")
    return {"stakeholders": chosen, "functions_covered": functions_covered, "units_covered": units_covered, "gaps": gaps,
            "people_considered": len(annotated)}
