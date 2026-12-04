# Private live operator app

This repository has two different Streamlit entrypoints:

- `app.py` is the public, synthetic-data sandbox. It does not call APIs or send emails.
- `operator_app.py` is the original live operator workflow: Exa discovery, Crawl4AI reading, Parallel checks, Apollo firmographics, Prospeo people search, LLM extraction/drafting, saved-account review, and a separately gated Instantly enrollment step.

## Deploy the operator app privately

1. In Streamlit Community Cloud, create a second app from this repository and select `operator_app.py` as the main file.
2. Set app visibility to **Only specific people can view this app** and invite only the operator(s). Keep the existing public sandbox public.
3. In the new app's Secrets settings, configure `LIVE_OPERATOR_ENABLED = "true"`, `DEMO_MODE = "false"`, provider keys, and `PARALLEL_ENABLED = "false"` initially. Do not place secrets in GitHub, code, logs, or screenshots.
4. Leave `ALLOW_PAID_CONTACT_REVEAL = "false"` until you intentionally want Prospeo paid reveal. Add Instantly credentials and campaign ID only after the campaign is reviewed and paused/test-safe. Enrollment into an active campaign can start sending immediately.
5. The operator app starts with an empty SQLite database. It does not copy the local `wellbayt.db`, account data, run logs, or `.env` to the cloud.

Suggested secrets template (replace values in Streamlit's Secrets UI, not here):

```toml
LIVE_OPERATOR_ENABLED = "true"
DEMO_MODE = "false"
EXA_API_KEY = ""
PARALLEL_API_KEY = ""
PARALLEL_ENABLED = "false"
APOLLO_API_KEY = ""
PROSPEO_API_KEY = ""
JARVISLABS_API_KEY = ""
JARVISLABS_BASE_URL = ""
JARVISLABS_MODEL_ID = ""
ANTHROPIC_API_KEY = ""
CRAWL4AI_URL = ""
CRAWL4AI_API_TOKEN = ""
ALLOW_PAID_CONTACT_REVEAL = "false"
MAX_EMAIL_REVEALS_PER_ACCOUNT = "3"
INSTANTLY_API_KEY = ""
INSTANTLY_CAMPAIGN_ID = ""
INSTANTLY_WEBHOOK_SECRET = ""
```

## Storage and operational limits

The live app uses the project's SQLite store and spend ledger. Streamlit Community Cloud's local filesystem is not durable storage, so this is suitable for a private interview/demo workspace, not a team CRM or production system. Do not rely on saved accounts surviving app rebuilds or restarts; before production, move account and event storage to a managed PostgreSQL database with backups and access controls. The webhook receiver is a separate process and is not started by this Streamlit entrypoint.

Streamlit's invite-only viewer access is the access boundary. The app must stay private; only people explicitly invited in Streamlit should be able to use the provider keys or access prospect records.
