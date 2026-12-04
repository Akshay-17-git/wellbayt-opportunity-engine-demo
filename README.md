# Wellbayt Opportunity Engine — Public Sandbox

A safe, interactive portfolio demo of an evidence-led company qualification and outreach workflow.

**The hosted sandbox is intentionally offline:** it uses fictional input, makes no provider calls, has no API keys, does not retain shared records, and cannot send emails. Do not enter real prospect details. The Instantly screen previews the request shape only.

## What visitors can try

- Change the trigger, event age, UAE presence, headcount, buyer and evidence quality.
- See the real deterministic Python rubric produce a score, tier and holds.
- Explore first-touch and 3–5 follow-up drafts using the three round-robin styles and distinct value angles.
- Preview a one-lead Instantly API v2 payload and see how reply, bounce and unsubscribe events affect status.

Everything in the sample record is synthetic. The `.example` website and email are placeholders and cannot receive email. This is a workflow demonstration, not a claim about a real company or a production-ready shared CRM.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Create a **new public GitHub repository** for this folder and push the files.
2. Sign in at [Streamlit Community Cloud](https://share.streamlit.io/) with GitHub and select **Create app**.
3. Choose the repository, branch `main`, and entry point `app.py`; deploy.
4. Share the resulting `*.streamlit.app` URL.

No secrets are required for the public sandbox. Do not paste live provider keys into this public app. Streamlit reads dependencies from `requirements.txt`; keep that file in the repository.

## Architecture and boundaries

The repository includes the original API clients for Exa, Crawl4AI, Parallel, Apollo, Prospeo and a language model, along with the Instantly API v2 importer and a separate webhook receiver. Those external services are **not invoked by this public sandbox**. Their outbound-call entry points are blocked while `DEMO_MODE=true`, which is the default. `engine/score.py` and `engine/outreach_templates.py` are the Python decision/drafting logic shown in the demo. `integrations/instantly_preview.py` only builds a preview payload and contains no HTTP client.

The public app keeps state in the browser session. Streamlit Community Cloud storage is not a production database. A private multi-user rollout needs an approved persistent database, access control, monitoring and backups before storing prospect or customer records. The provider modules are included for code review but should only be activated in a private deployment with your own secrets. Locally, set `DEMO_MODE=false` in a private `.env`; in a private Streamlit deployment, store keys in Streamlit Secrets and set `DEMO_MODE=false` there. **Never turn demo mode off or add live keys to this public app.**

## Instantly: what is connected and what is simulated

The portfolio app displays the integration boundary and request shape. It does **not** connect to your Instantly workspace. The private project contains opt-in API v2 lead-import and webhook modules; that workflow requires a private deployment, a scoped API key and campaign configuration. Importing a lead into an active campaign may start the sequence, so human review and campaign checks remain mandatory. See [INSTANTLY_CONNECTION.md](INSTANTLY_CONNECTION.md).

## Files

- `app.py` — offline interactive Streamlit sandbox
- `engine/score.py` — deterministic score, gates and 90-day trigger rule
- `engine/outreach_templates.py` — follow-up rotation and fallback copy
- `engine/instantly.py`, `engine/clients/instantly.py` — private integration reference code; never called by the public sandbox
- `engine/instantly_webhook_server.py` — private webhook receiver reference
- `engine/research.py`, `engine/discover.py`, `engine/clients/` — original research and enrichment pipeline source, not invoked by the public app
- `integrations/instantly_preview.py` — safe preview payload builder; no network call
- `prompts/` — approved offer and drafting rules used by the original project

## Security

`.env`, Streamlit secrets, local databases and run logs are excluded by `.gitignore`. Keep public deployments on synthetic data and do not add real API keys or personal prospect records to a public repository. The offer prompts include Wellbayt-specific copy; review them before redistributing this repo.
