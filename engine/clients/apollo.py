"""Apollo: company facts (free), people search by title within a domain (0 credits), optional email match (1 credit)."""
from ..config import env, ledger, Timer
from ..http import http

H = lambda: {"x-api-key": env("APOLLO_API_KEY"), "Content-Type": "application/json", "Cache-Control": "no-cache"}
TITLES = ["Chief People Officer", "Chief Human Resources Officer", "Head of People", "Head of People and Culture",
          "HR Director", "Human Resources Director", "Head of Human Resources", "People Director",
          "Head of Employee Experience", "Employee Engagement", "Head of Wellbeing", "Total Rewards", "HR Manager", "People Manager"]
KEEP = ["name", "primary_domain", "linkedin_url", "city", "country", "estimated_num_employees", "founded_year", "industry",
        "latest_funding_stage", "latest_funding_round_date", "short_description"]

def org_enrich(domain: str) -> dict:
    with Timer() as t:
        r = http("GET", "https://api.apollo.io/api/v1/organizations/enrich", headers=H(), params={"domain": domain}, timeout=30)
    ledger("apollo", "organizations/enrich", domain, r.status_code, t.ms)
    if not r.ok:
        return {}
    org = r.json().get("organization") or {}
    return {k: org.get(k) for k in KEEP}

def people_search(domain: str, *, uae_only=True, per_page=8) -> list[dict]:
    body = {"q_organization_domains_list": [domain], "person_titles": TITLES, "include_similar_titles": True,
            "page": 1, "per_page": per_page}
    if uae_only:
        body["person_locations"] = ["United Arab Emirates"]
    with Timer() as t:
        r = http("POST", "https://api.apollo.io/api/v1/mixed_people/api_search", headers=H(), json_body=body, timeout=45)
    ledger("apollo", "mixed_people/api_search", domain, r.status_code, t.ms, note=f"uae_only={uae_only}")
    if not r.ok:
        return []
    out = []
    for p in r.json().get("people", []):
        # Apollo's search API returns first name + title only; last name, LinkedIn and location stay hidden until a 1-credit people/match.
        first, last = p.get("first_name"), p.get("last_name")
        name = f"{first} {last}".strip() if last else (f"{first} [surname hidden until reveal]" if first else p.get("name"))
        out.append({"id": p.get("id"), "name": name, "first_name": first, "title": p.get("title"), "linkedin": p.get("linkedin_url"),
                    "city": p.get("city"), "country": p.get("country") or ("United Arab Emirates" if uae_only else None),
                    "has_email": p.get("has_email"), "email": None, "email_status": "not_revealed", "source": "apollo"})
    return out

def people_match(person_id: str) -> dict:
    """PAID: 1 credit when an email comes back. Only called when ALLOW_PAID_CONTACT_REVEAL=true."""
    with Timer() as t:
        r = http("POST", "https://api.apollo.io/api/v1/people/match", headers=H(),
                 params={"id": person_id, "reveal_personal_emails": "false", "reveal_phone_number": "false"}, timeout=45)
    p = (r.json().get("person") or {}) if r.ok else {}
    ledger("apollo", "people/match", person_id, r.status_code, t.ms, credits=1 if p.get("email") else 0)
    return {"email": p.get("email"), "email_status": p.get("email_status") or "unknown", "match_confidence": p.get("match_confidence"),
            "name": p.get("name"), "linkedin": p.get("linkedin_url"), "city": p.get("city"), "country": p.get("country")}


def people_match_by_name(first_name: str, last_name: str, domain: str) -> dict:
    """PAID (1 credit when an email returns): match a person the sources named, by name + employer domain."""
    with Timer() as t:
        r = http("POST", "https://api.apollo.io/api/v1/people/match", headers=H(),
                 params={"first_name": first_name, "last_name": last_name, "domain": domain,
                         "reveal_personal_emails": "false", "reveal_phone_number": "false"}, timeout=45)
    p = (r.json().get("person") or {}) if r.ok else {}
    ledger("apollo", "people/match(name)", f"{first_name} {last_name}@{domain}", r.status_code, t.ms, credits=1 if p.get("email") else 0)
    if not p: return {}
    return {"id": p.get("id"), "name": p.get("name"), "title": p.get("title"), "linkedin": p.get("linkedin_url"), "city": p.get("city"), "country": p.get("country"),
            "email": p.get("email"), "email_status": p.get("email_status") or "unknown", "match_confidence": p.get("match_confidence"), "source": "apollo"}
