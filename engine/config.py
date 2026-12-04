"""Env, paths and the spend ledger. Nothing here prints a secret."""
import csv, os, time
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
RUNS = ROOT / "runs"; RUNS.mkdir(exist_ok=True)
DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
FIXTURES = ROOT / "fixtures"
PROMPTS = ROOT / "prompts"
DB_PATH = DATA / "wellbayt.db"
LEDGER = RUNS / "api_ledger.csv"

def env(name: str, default: str = "") -> str:
    value = os.getenv(name, "")
    if value.strip():
        return value.strip()
    try:
        import streamlit as st
        value = st.secrets.get(name, default)
    except Exception:
        value = default
    return str(value or default).strip()

def has(name: str) -> bool:
    return bool(env(name))

def demo_mode() -> bool:
    return env("DEMO_MODE", "true").lower() in ("1", "true", "yes")

def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def paid_reveal_allowed() -> bool:
    return env("ALLOW_PAID_CONTACT_REVEAL", "false").lower() in ("1", "true", "yes")

# Approximate list prices, USD. Used only for the cost display; the ledger stores what was called.
PRICE = {
    "exa.search": 0.007,          # $7 per 1k auto searches (up to 10 results incl. text)
    "parallel.search": 0.001,     # $1 per 1k 'fast' searches
    "apollo.org_enrich": 0.0,     # free
    "prospeo.search": 0.0,        # 1 credit per company search
    "prospeo.enrich": 0.0,        # 1 credit per verified email
    "crawl4ai.md": 0.0,           # self-hosted
    "llm.chat": 0.0,              # set from usage below
}
GLM_IN, GLM_OUT = 0.14 / 1e6, 0.45 / 1e6   # catalog rate for glm-5.3-flash, per token

def ledger(vendor: str, endpoint: str, target: str, status, ms: float, cost_usd: float = 0.0, credits: int = 0, note: str = ""):
    new = not LEDGER.exists()
    with open(LEDGER, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["ts", "vendor", "endpoint", "target", "status", "ms", "cost_usd", "credits", "note"])
        w.writerow([now_iso(), vendor, endpoint, target, status, int(ms), f"{cost_usd:.5f}", credits, note[:200]])

class Timer:
    def __enter__(self): self.t0 = time.time(); return self
    def __exit__(self, *a): self.ms = (time.time() - self.t0) * 1000
