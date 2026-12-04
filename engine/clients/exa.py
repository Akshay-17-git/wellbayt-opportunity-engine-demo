"""Exa: discovery. Finds dated pages (press releases, appointments, office news) and returns text for the extractor."""
import re
from ..config import env, ledger, PRICE, Timer
from ..http import http

URL = "https://api.exa.ai/search"

def search(query: str, *, num_results=5, start_published=None, include_domains=None, max_chars=4000, category=None):
    body = {"query": query, "type": "auto", "numResults": num_results,
            "contents": {"text": {"maxCharacters": max_chars}}}
    if start_published: body["startPublishedDate"] = start_published
    if include_domains: body["includeDomains"] = include_domains
    if category: body["category"] = category
    with Timer() as t:
        r = http("POST", URL, headers={"x-api-key": env("EXA_API_KEY"), "Content-Type": "application/json"}, json_body=body, timeout=90)
    ledger("exa", "search", query[:80], r.status_code, t.ms, PRICE["exa.search"] if r.ok else 0)
    if not r.ok:
        raise RuntimeError(f"Exa {r.status_code}: {r.text[:200]}")
    out = []
    for x in r.json().get("results", []):
        out.append({"url": x.get("url"), "title": x.get("title"), "published": (x.get("publishedDate") or "")[:10],
                    "text": re.sub(r"\s+\n", "\n", x.get("text") or "")[:max_chars], "source": "exa"})
    return out
