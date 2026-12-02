# Marketing Alert Agent

Monitors daily marketing metrics (ad spend, leads, website visits) for a set of
clients, flags days that look off against each client's own recent history,
asks Gemini to explain each flagged day in plain English with suggested
fixes, and posts the result to Slack.

## Overview

- **Data source**: a Google Sheet (via a service account) with one row per
  client per day, columns `date, client, ad_spend, leads, website_visits`.
  If Sheets isn't configured, the project reads `data/clients.csv` instead,
  so it runs without any credentials.
- **Detection**: for each client/day, a trailing-median baseline (7-14 prior
  days) is compared against that day's actual numbers using a small set of
  fixed rules (spend spike, leads drop, visits drop, cost-per-lead spike,
  spend near zero).
- **Explanation**: each flagged day is sent to Gemini along with the
  client's last 7 days of data, and comes back with a 2-sentence,
  jargon-free explanation plus 1-2 suggested fixes.
- **Notification**: every new alert is posted to a Slack channel via an
  incoming webhook. A local `alerts.json` file tracks what's already been
  sent so reruns don't duplicate messages.
- **Dashboard**: a Streamlit app reads the same data and `alerts.json` to
  show per-client charts with alert days marked, and a table of every
  alert with its explanation.

## Architecture

```
                 ┌──────────────────┐
                 │   Google Sheet    │
                 │  (or clients.csv) │
                 └─────────┬─────────┘
                           │
                           ▼
                 ┌──────────────────┐
                 │  data_loader.py   │  loads + normalizes into a DataFrame
                 └─────────┬─────────┘
                           │
                           ▼
                 ┌──────────────────┐
                 │   detector.py     │  trailing-baseline rules -> alert records
                 └─────────┬─────────┘
                           │
                           ▼
                 ┌──────────────────┐
                 │  explainer.py     │  Gemini: alert + last 7 days -> explanation
                 └─────────┬─────────┘
                           │
                           ▼
                 ┌──────────────────┐        ┌──────────────┐
                 │ slack_notifier.py │──────▶│    Slack      │
                 └─────────┬─────────┘        └──────────────┘
                           │
                           ▼
                 ┌──────────────────┐
                 │   alerts.json     │◀── read by ──┐
                 └──────────────────┘              │
                                            ┌───────┴────────┐
                                            │     app.py      │  Streamlit dashboard
                                            └────────────────┘
```

`src/main.py` wires `data_loader` → `detector` → `explainer` →
`slack_notifier` into one pipeline run and saves the result to
`alerts.json`.

## Project layout

```
data/
  generate_data.py   # builds data/clients.csv with planted anomalies, for testing
  clients.csv         # sample/fallback dataset
src/
  data_loader.py       # Sheets-or-CSV -> DataFrame
  detector.py          # baseline + rules -> alert records
  explainer.py         # Gemini plain-English explanations
  slack_notifier.py    # Slack webhook posting + dedupe
  main.py               # runs the full pipeline
app.py                 # Streamlit dashboard
tests/
  test_detector.py     # pytest cases for the detection rules
docs/                   # screenshots referenced below
```

## Setup

### 1. Install dependencies

```
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and fill in what you need:

```
GOOGLE_SERVICE_ACCOUNT_JSON=
GOOGLE_SHEET_ID=
GEMINI_API_KEY=
SLACK_WEBHOOK_URL=
```

**Google Sheets (optional)** — if left blank, the project reads
`data/clients.csv` instead.
1. In Google Cloud Console, create a service account and download its JSON
   key.
2. Share the target Google Sheet with the service account's email address
   (found inside the JSON key) as a Viewer.
3. Set `GOOGLE_SERVICE_ACCOUNT_JSON` to the path of that JSON file, and
   `GOOGLE_SHEET_ID` to the sheet's ID (the long string in its URL between
   `/d/` and `/edit`).

**Gemini**
1. Create an API key at [Google AI Studio](https://aistudio.google.com/).
2. Set `GEMINI_API_KEY`.
3. The model used is set in `src/explainer.py` (`MODEL_NAME`) — check which
   Gemini models your key currently has access to, since availability
   changes over time, and update it there if needed.

**Slack**
1. Create a Slack app (or use an existing one) and enable **Incoming
   Webhooks** for the channel you want alerts posted to.
2. Set `SLACK_WEBHOOK_URL` to the generated webhook URL.

### 3. (Optional) Regenerate the sample dataset

```
python data/generate_data.py
```

This overwrites `data/clients.csv` with a fresh 30-day, 4-client dataset
with the same planted anomalies used by the tests.

## Running

Run the full pipeline (detect, explain, post to Slack, save `alerts.json`):

```
python src/main.py
```

Flags:

- `--dry-run` — detect and explain alerts, but don't post to Slack.
- `--latest-only` — only consider alerts on the most recent day in the data.

Run the dashboard:

```
streamlit run app.py
```

Run the tests:

```
pytest tests/
```

## Limitations

- The detection rules are fixed thresholds (e.g. "+50% vs baseline"), not
  statistically fitted; they were tuned against the planted anomalies in
  `data/generate_data.py` and have not been validated against real client
  data.
- The trailing baseline needs at least 7 days of prior history per client,
  so the first week of any new client's data will never be flagged.
- Gemini's free tier enforces a per-minute request limit; `explainer.py`
  retries transient rate-limit/availability errors with backoff, but under
  heavy alert volume some explanations may still fall back to a generic
  message rather than a Gemini-generated one.
- `alerts.json` is a local file, not a database — it isn't safe for
  concurrent writes from multiple pipeline runs at once.
- There is no authentication on the Streamlit dashboard; anyone with
  network access to it can view all clients' data and alerts.
