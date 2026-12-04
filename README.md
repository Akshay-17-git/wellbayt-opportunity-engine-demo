# Wellbayt Opportunity Engine — Public Sandbox + Private Operator App

A portfolio demo and private live workflow for evidence-led company qualification and outreach.

The public sandbox at `app.py` is intentionally offline: it uses fictional inputs, makes no provider calls, has no API keys, does not retain shared records, and cannot send emails. Do not enter real prospect details. Its Instantly panel previews the request shape only.

This repository also contains `operator_app.py`, a separate entrypoint for the original live workflow. Deploy it as a **private** Streamlit app with server-side Secrets and invite-only viewer access. It has an additional operator-password gate. Keep the public sandbox and private operator app as separate Streamlit deployments.

## What visitors can try in the public sandbox

- Change the trigger, event age, UAE presence, headcount, buyer and evidence quality.
- See the deterministic Python rubric produce a score, tier and holds.
- Explore first-touch and 3–5 follow-up drafts using the three round-robin styles and distinct value angles.
- Preview a one-lead Instantly API v2 payload and see how reply, bounce and unsubscribe events affect status.

Everything in the sample record is synthetic. The `.example` website and email are placeholders and cannot receive mail. This is a workflow demonstration, not a production shared CRM.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

## Deploy the public sandbox

Deploy this repository on Streamlit Community Cloud with `app.py` as the entrypoint. No secrets are required. Keep this app public and on synthetic data.

## Deploy the private live operator app

1. Create a second Streamlit app from this repository and select `operator_app.py` as the entrypoint.
2. Set app visibility to **Only specific people can view this app**. Invite only the people who should access real prospect data.
3. Add provider credentials and a long, unique `OPERATOR_ACCESS_PASSWORD` in that app's Streamlit Secrets. Set `DEMO_MODE = "false"`. Do not commit secrets or local customer data.
4. Start with paid contact reveal and Parallel calls off. Add Instantly credentials only after checking the campaign state; enrollment into an active campaign may send.

See [PRIVATE_OPERATOR_DEPLOYMENT.md](PRIVATE_OPERATOR_DEPLOYMENT.md) for exact secret names, storage limits and integration boundaries.

## Live workflow and human gates

The private operator app uses the original research modules: Exa discovery, Crawl4AI reading, Parallel checks (configurable), Apollo firmographics, Prospeo people search, language-model extraction/drafting, deterministic Python scoring, saved-account review, and the separately gated Instantly enrollment step. Instantly enrollment requires reviewer approval, current qualification, a verified contact, a saved draft and separate confirmation. Enrollment into an active campaign can start sending immediately.

The webhook receiver is a separate process and is not started by the Streamlit entrypoint. Do not rely on webhook behavior until it is deployed and configured separately.

## Storage and security

`.env`, Streamlit secrets, local databases and run logs are excluded by `.gitignore`. Never add API keys, live prospect data, local database files or run logs to GitHub. The public app must remain synthetic-only. Community Cloud's local filesystem is not durable storage, so the operator app is a private interview/demo workspace, not a production CRM. Before relying on persistent account records, migrate storage to managed PostgreSQL with backups and access controls.
