"""Parallel Search (mode=fast): answers the verification questions with excerpts and publish dates."""
from ..config import env, ledger, PRICE, Timer
from ..http import http

URL = "https://api.parallel.ai/v1/search"

def search(objective: str, queries: list[str], *, max_chars_total=6000, max_results=6, after_date=None):
    body = {"objective": objective, "search_queries": queries[:3], "mode": "fast", "max_chars_total": max_chars_total,
            "advanced_settings": {"max_results": max_results}}
    if after_date:
        body["advanced_settings"]["source_policy"] = {"after_date": after_date}
    with Timer() as t:
        r = http("POST", URL, headers={"x-api-key": env("PARALLEL_API_KEY"), "Content-Type": "application/json"}, json_body=body, timeout=90)
    ledger("parallel", "search", objective[:80], r.status_code, t.ms, PRICE["parallel.search"] if r.ok else 0)
    if not r.ok:
        raise RuntimeError(f"Parallel {r.status_code}: {r.text[:200]}")
    out = []
    for x in r.json().get("results", []):
        out.append({"url": x.get("url"), "title": x.get("title"), "published": x.get("publish_date") or "",
                    "text": "\n".join(x.get("excerpts") or [])[:2500], "source": "parallel"})
    return out
