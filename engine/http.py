"""requests with backoff on 429/5xx. Returns the Response, or raises after the last retry."""
import time, requests
from .config import demo_mode

def http(method, url, *, headers=None, json_body=None, params=None, timeout=60, retries=2):
    if demo_mode():
        raise RuntimeError("External provider calls are disabled while DEMO_MODE=true.")
    last = None
    for attempt in range(retries + 1):
        try:
            r = requests.request(method, url, headers=headers, json=json_body, params=params, timeout=timeout)
        except requests.RequestException as e:
            last = e; time.sleep(1.5 ** attempt); continue
        if r.status_code == 429 or r.status_code >= 500:
            wait = float(r.headers.get("Retry-After") or 1.5 ** attempt)
            time.sleep(min(wait, 15)); last = r; continue
        return r
    if isinstance(last, requests.Response):
        return last
    raise last
