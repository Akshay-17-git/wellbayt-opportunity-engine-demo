"""CLI: python -m engine doctor | qualify --company X --domain d [--entry award] [--live] [--seed URL] | discover award|new_hr_leader|new_office|restructuring"""
import argparse, json, sys
from .config import env, has
from .clients import crawl

def doctor():
    print("Keys present:", {k: has(k) for k in ("EXA_API_KEY", "PARALLEL_API_KEY", "APOLLO_API_KEY", "PROSPEO_API_KEY", "JARVISLABS_API_KEY", "ANTHROPIC_API_KEY", "CRAWL4AI_API_TOKEN")})
    print("Model:", env("JARVISLABS_MODEL_ID"), "@", env("JARVISLABS_BASE_URL"))
    print("Crawl4AI:", crawl.health())
    print("Paid contact reveal:", env("ALLOW_PAID_CONTACT_REVEAL"))

def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("doctor")
    q = sub.add_parser("qualify"); q.add_argument("--company", required=True); q.add_argument("--domain", required=True)
    q.add_argument("--entry", default="auto"); q.add_argument("--live", action="store_true"); q.add_argument("--seed"); q.add_argument("--reveal-email", action="store_true")
    d = sub.add_parser("discover"); d.add_argument("kind")
    qc = sub.add_parser("qualify-csv"); qc.add_argument("path"); qc.add_argument("--live", action="store_true"); qc.add_argument("--reveal-email", action="store_true")
    rd = sub.add_parser("redraft"); rd.add_argument("run_id")
    rb = sub.add_parser("rebuyer"); rb.add_argument("run_id"); rb.add_argument("--reveal-email", action="store_true"); rb.add_argument("--research", action="store_true", help="re-search people (Prospeo, 1 credit)")
    a = ap.parse_args()
    if a.cmd == "doctor": doctor()
    elif a.cmd == "qualify":
        from .research import qualify
        rec = qualify(a.company, a.domain, a.entry, a.seed, "live" if a.live else "fixture", progress=lambda s, m: print(f"[{s}] {m}", file=sys.stderr), reveal_email=a.reveal_email or None)
        print(json.dumps({k: rec[k] for k in ("run_id", "facts", "buyer", "score", "draft", "errors")}, indent=1, ensure_ascii=False))
    elif a.cmd == "qualify-csv":
        import csv
        from .research import qualify
        with open(a.path, newline="") as f:
            rows = [{k.strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
        for i, r in enumerate(rows[:25], 1):
            print(f"--- {i}/{min(len(rows),25)} {r.get('company')} ({r.get('domain')})", file=sys.stderr)
            rec = qualify(r.get("company") or r.get("domain"), r["domain"], r.get("entry") or "auto", r.get("seed_url") or None, "live" if a.live else "fixture",
                          progress=lambda s, m: print(f"  [{s}] {m}", file=sys.stderr), reveal_email=a.reveal_email or None)
            b = rec.get("buyer") or {}
            print(json.dumps({"company": rec["facts"].get("company_name"), "tier": rec["score"]["tier"], "score": rec["score"]["total"], "buyer": b.get("name"), "email_status": b.get("email_status"), "errors": rec["errors"]}, ensure_ascii=False))
    elif a.cmd == "redraft":
        from .research import redraft
        rec = redraft(a.run_id); print(json.dumps({"draft": rec["draft"], "errors": rec["errors"]}, indent=1, ensure_ascii=False))
    elif a.cmd == "rebuyer":
        from .research import refresh_buyer
        rec = refresh_buyer(a.run_id, a.reveal_email, a.research); print(json.dumps({"buyer": rec["buyer"], "people": rec.get("people", [])[:12], "score": rec["score"], "draft": rec["draft"], "errors": rec["errors"]}, indent=1, ensure_ascii=False))
    elif a.cmd == "discover":
        from .discover import run
        print(json.dumps(run(a.kind), indent=1, ensure_ascii=False))
    else: ap.print_help()

if __name__ == "__main__": main()
