# Instantly connection: real flow vs public demo

## Current behavior in this repository

The **public Streamlit sandbox is not connected** to Instantly. Its button builds and displays an example payload locally. There is no API key in the code, it makes no HTTP request, and it cannot send email.

The private integration reference is in `engine/clients/instantly.py`, `engine/instantly.py` and `engine/instantly_webhook_server.py`. It uses the Instantly API v2 lead-import route and maps the reviewed first-touch and follow-up copy into custom variables for a campaign configured in Instantly.

## Private end-to-end flow

1. Finish research and preserve source URLs, trigger date, contact provenance and score breakdown.
2. Apply gates in Python: trigger is current, account is not rejected, contact email is verified, draft exists, and no reply/bounce/unsubscribe stop is recorded.
3. A reviewer approves the company, person and copy. The application requires an explicit enrollment action.
4. In a private deployment only, set `DEMO_MODE=false`. `engine.config.env()` reads local `.env` values or Streamlit Secrets. The app sends one lead with its draft variables to `POST https://api.instantly.ai/api/v2/leads/add`. Use an API v2 key scoped only to the permissions needed for lead creation. Keep the key in a private deployment secret store, never Git. **Do not turn demo mode off or add keys to the public app.**
5. Connect and warm sender mailboxes in Instantly, then configure campaign steps to use the matching `wellbayt_*` variables. The Opportunity Engine does not configure mailbox warm-up. Confirm sender mailboxes, schedule, campaign status, sequence copy and company-level stop settings before importing. **Adding to an active campaign can begin sending.**
6. For event sync, deploy the webhook receiver at a public HTTPS endpoint separate from Streamlit. Configure events for sent, reply, bounce and unsubscribe. The receiver maps them to the account and sets the follow-up stop state; it stores event metadata rather than reply-body text. Confirm that the connected Instantly plan includes webhooks; the [current Instantly help page](https://help.instantly.ai/en/articles/6261906-webhooks) lists availability on Hyper Growth or above.
7. Enable Instantly's own stop-on-reply and company-stop-on-reply settings as well. The platform rule stops sending; the webhook keeps the local record and reporting aligned.

## Custom variables

The lead payload carries standard lead fields and custom variables such as:

- `wellbayt_first_touch_subject`
- `wellbayt_first_touch_body`
- `wellbayt_followup_1_subject` / `wellbayt_followup_1_body` (up to the saved follow-up count)
- `wellbayt_trigger_type`, `wellbayt_trigger_date`, `wellbayt_trigger_summary`, `wellbayt_angle`

The Instantly campaign sequence must reference the same variable names. A successful API import is not proof that the campaign rendered the intended copy; verify the campaign template before enabling sending.

## What to say in a demo

> “The public app shows the payload and decision gates but does not touch a live mailbox. In a private deployment, the app can submit a single reviewed lead to Instantly API v2. Instantly owns the configured campaign cadence; webhooks bring send, reply, bounce and opt-out states back so the app can stop future follow-ups. The API key, campaign ID and webhook secret stay in private secrets, and importing into an active campaign may send immediately.”

## References

- [Instantly API v2 quickstart](https://developer.instantly.ai/quickstart.md)
- [Instantly API v2 lead schema](https://developer.instantly.ai/api-reference/schemas/lead)
- [Instantly webhooks guide](https://help.instantly.ai/en/articles/6261906-webhooks)
- [Streamlit secrets management](https://docs.streamlit.io/deploy/concepts/secrets)
