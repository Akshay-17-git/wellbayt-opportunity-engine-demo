"""Prospeo: search shows name/title/LinkedIn before any reveal; bulk-enrich reveals verified emails (1 credit each).

A search costs 1 credit only when it returns at least one person (an identical page within 30 days is free).
HTTP 400 with error_code NO_RESULTS is a normal "nobody matched" answer, not a failure."""
from ..config import env, ledger, Timer
from ..http import http

TITLES = ["People", "Human Resources", "HR", "Culture", "Employee Experience", "Wellbeing", "Rewards"]
HR_DEPARTMENT = "Human Resources"
SENIOR = ["C-Suite", "Vice President", "Head", "Director", "Manager"]
UAE = "United Arab Emirates"


def _headers() -> dict:
    return {"X-KEY": env("PROSPEO_API_KEY"), "Content-Type": "application/json"}


def _person_row(x: dict) -> dict:
    p = x.get("person") or x          # results are {"company": {...}, "person": {...}}
    c = x.get("company") or {}
    loc = p.get("location") or {}
    em = p.get("email") or {}
    return {"id": p.get("person_id"), "name": p.get("full_name"), "first_name": p.get("first_name"),
            "title": p.get("current_job_title") or p.get("headline"), "linkedin": p.get("linkedin_url"),
            "city": loc.get("city") if isinstance(loc, dict) else None, "country": loc.get("country") if isinstance(loc, dict) else None,
            "has_email": (em.get("status") == "VERIFIED") if isinstance(em, dict) else bool(em),
            "email_masked": em.get("email") if isinstance(em, dict) else None,
            "company_name": c.get("name") if isinstance(c, dict) else None,
            "company_website": (c.get("website") or c.get("domain")) if isinstance(c, dict) else None,
            "email": None, "email_status": "not_revealed", "source": "prospeo"}


def parse_results(j: dict) -> list[dict]:
    return [_person_row(x) for x in (j.get("results") or [])]


def build_filters(*, websites=None, names=None, titles=None, department=None, uae_only=False, seniorities=None) -> dict:
    filters: dict = {}
    company: dict = {}
    if websites:
        company["websites"] = {"include": list(websites)}
    if names:
        company["names"] = {"include": list(names)}
    if company:
        filters["company"] = company
    if titles:
        filters["person_job_title"] = {"include": list(titles), "match_mode": "CONTAINS"}
    if department:
        filters["person_department"] = {"include": [department]}
    if uae_only:
        filters["person_location_search"] = {"include": [UAE]}
    if seniorities:
        filters["person_seniority"] = {"include": list(seniorities)}
    return filters


def search_people(*, websites=None, names=None, titles=None, department=None, uae_only=False, seniorities=None, page=1) -> tuple[list[dict], str]:
    """Return (people, status). status is 'ok', 'no_results' or 'error:<code>'. Never raises on a 400."""
    filters = build_filters(websites=websites, names=names, titles=titles, department=department, uae_only=uae_only, seniorities=seniorities)
    target = ",".join(websites or []) or ",".join(names or [])
    with Timer() as t:
        r = http("POST", "https://api.prospeo.io/search-person", headers=_headers(), json_body={"page": page, "filters": filters}, timeout=45)
    try:
        j = r.json()
    except Exception:
        j = {}
    code = j.get("error_code")
    people = parse_results(j) if r.ok else []
    credits = 1 if (r.ok and people and not j.get("free")) else 0
    ledger("prospeo", "search-person", target, r.status_code, t.ms, credits=credits,
           note=(code or "") + (" " + str(j.get("filter_error")) if j.get("filter_error") else ""))
    if r.ok:
        return people, ("ok" if people else "no_results")
    if code == "NO_RESULTS":
        return [], "no_results"
    return [], f"error:{code or r.status_code}"


def search_person(domain: str) -> list[dict]:
    """Backward-compatible single search: domain + HR title keywords, any location."""
    people, _ = search_people(websites=[domain], titles=TITLES)
    return people


def enrich(person_id: str) -> dict:
    """PAID: 1 credit per verified email. Only when ALLOW_PAID_CONTACT_REVEAL=true."""
    with Timer() as t:
        r = http("POST", "https://api.prospeo.io/bulk-enrich-person", headers=_headers(),
                 json_body={"only_verified_email": True, "enrich_mobile": False, "data": [{"identifier": person_id, "person_id": person_id}]}, timeout=60)
    m = ((r.json().get("matched") or [{}])[0].get("person") or {}) if r.ok else {}
    em = m.get("email") or {}
    ledger("prospeo", "bulk-enrich-person", person_id, r.status_code, t.ms, credits=1 if em.get("email") else 0)
    return {"email": em.get("email"), "email_status": em.get("status") or ("verified" if em.get("email") else "not_found")}


def enrich_by_name(full_name: str, domain: str) -> dict:
    """PAID: match a source-named buyer and return only a verified email when available."""
    body = {"only_verified_email": True, "enrich_mobile": False,
            "data": {"full_name": full_name, "company_website": domain}}
    with Timer() as t:
        r = http("POST", "https://api.prospeo.io/enrich-person", headers=_headers(), json_body=body, timeout=60)
    person = (r.json().get("person") or {}) if r.ok else {}
    email_obj = person.get("email") or {}
    email = email_obj.get("email") if isinstance(email_obj, dict) else email_obj
    status = email_obj.get("status") if isinstance(email_obj, dict) else None
    ledger("prospeo", "enrich-person(name)", domain, r.status_code, t.ms, credits=1 if email else 0)
    return {"id": person.get("person_id"), "name": person.get("full_name") or full_name,
            "title": person.get("current_job_title") or person.get("headline"), "linkedin": person.get("linkedin_url"),
            "email": email, "email_status": status or ("verified" if email else "not_found"),
            "source": "prospeo" if person else None}
