"""Crawl4AI (self-hosted, Docker on this Mac). POST /md returns markdown for a URL. Free."""
from ..config import env, ledger, Timer
from ..http import http

LAST_STATUS = None   # last HTTP status from /md; research surfaces a 401 as a configuration error


def _base() -> str:
    return env("CRAWL4AI_URL", "http://127.0.0.1:11235").rstrip("/")


def _headers() -> dict:
    return {"Authorization": f"Bearer {env('CRAWL4AI_API_TOKEN')}", "Content-Type": "application/json",
            "ngrok-skip-browser-warning": "1"}


def fetch_markdown(url: str, max_chars: int = 8000) -> str:
    global LAST_STATUS
    with Timer() as t:
        try:
            r = http("POST", f"{_base()}/md", headers=_headers(), json_body={"url": url, "f": "fit"}, timeout=90, retries=1)
        except Exception as e:
            LAST_STATUS = "ERR"
            ledger("crawl4ai", "md", url, "ERR", t.ms, note=str(e)); return ""
    LAST_STATUS = r.status_code
    ledger("crawl4ai", "md", url, r.status_code, t.ms)
    if not r.ok:
        return ""
    md = (r.json().get("markdown") or "")
    return md[:max_chars]


def health() -> dict:
    try:
        r = http("GET", f"{_base()}/health", headers={"ngrok-skip-browser-warning": "1"}, timeout=8, retries=0)
        return r.json() if r.ok else {"status": f"http {r.status_code}"}
    except Exception as e:
        return {"status": f"down: {e}"}


def probe() -> dict:
    """One cheap /md call to prove the token works. /health needs no auth, so it cannot detect a bad token."""
    try:
        r = http("POST", f"{_base()}/md", headers=_headers(), json_body={"url": "https://example.com", "f": "fit"}, timeout=30, retries=0)
    except Exception as e:
        return {"ok": False, "status": "down", "detail": str(e)[:200]}
    if r.status_code == 401:
        return {"ok": False, "status": 401, "detail": "Authentication required: CRAWL4AI_API_TOKEN in .env does not match the running container."}
    if not r.ok:
        return {"ok": False, "status": r.status_code, "detail": r.text[:200]}
    return {"ok": True, "status": 200, "detail": f"{len((r.json().get('markdown') or ''))} chars of markdown returned"}
