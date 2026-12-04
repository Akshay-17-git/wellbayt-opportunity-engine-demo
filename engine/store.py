"""SQLite store + CSV export. One row per (domain, trigger) run."""
import json, sqlite3, csv
from .config import DB_PATH, RUNS, now_iso

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  run_id TEXT PRIMARY KEY, created_at TEXT, mode TEXT, entry TEXT, company TEXT, domain TEXT,
  trigger_type TEXT, trigger_date TEXT, trigger_summary TEXT, score INTEGER, tier TEXT,
  buyer_name TEXT, buyer_title TEXT, buyer_linkedin TEXT, email TEXT, email_status TEXT,
  draft_subject TEXT, draft_body TEXT, review TEXT, payload TEXT)
"""

def conn():
    c = sqlite3.connect(DB_PATH); c.execute(SCHEMA); return c

def save(rec: dict):
    f, s, b, d = rec.get("facts", {}), rec.get("score", {}), rec.get("buyer") or {}, rec.get("draft") or {}
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO accounts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (rec["run_id"], rec.get("created_at") or now_iso(), rec.get("mode"), rec.get("entry"), f.get("company_name") or rec.get("company"),
                   rec.get("domain"), f.get("trigger_type"), f.get("trigger_date"), f.get("trigger_summary"), s.get("total"), s.get("tier"),
                   b.get("name"), b.get("title"), b.get("linkedin"), b.get("email"), b.get("email_status"),
                   d.get("subject"), d.get("body"), rec.get("review") or "pending", json.dumps(rec, ensure_ascii=False)))

def set_review(run_id: str, decision: str):
    with conn() as c:
        row = c.execute("SELECT payload FROM accounts WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            return
        rec = json.loads(row[0])
        rec["review"] = decision
        c.execute("UPDATE accounts SET review=?, payload=? WHERE run_id=?", (decision, json.dumps(rec, ensure_ascii=False), run_id))

def all_rows() -> list[dict]:
    with conn() as c:
        c.row_factory = sqlite3.Row
        return [dict(r) for r in c.execute("SELECT * FROM accounts ORDER BY score DESC, created_at DESC")]

def get(run_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT payload, review FROM accounts WHERE run_id=?", (run_id,)).fetchone()
        if not r:
            return None
        rec = json.loads(r[0])
        # The normalized column is authoritative for older rows saved before review
        # decisions were mirrored into their JSON payload.
        rec["review"] = r[1] or rec.get("review") or "pending"
        return rec

def delete(run_id: str):
    with conn() as c:
        c.execute("DELETE FROM accounts WHERE run_id=?", (run_id,))

def export_csv(path=None) -> str:
    path = path or (RUNS / "review_queue.csv")
    rows = all_rows()
    cols = ["company", "domain", "entry", "trigger_type", "trigger_date", "trigger_summary", "score", "tier", "buyer_name", "buyer_title",
            "buyer_linkedin", "email", "email_status", "draft_subject", "draft_body", "review", "mode", "created_at", "run_id"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    return str(path)
