# Crypto Analytics App (Token Metrics)

This repository contains a zero‑cost crypto analytics application built
with **FastAPI** (Python) for the backend and a simple **React**
frontend. It integrates with the Token Metrics API to provide
real‑time trading signal alerts and a scanner for undervalued
microcap coins. All components are designed to run on free tiers of
cloud hosting and API services.

## Features

* **Real‑Time Alerts** – Polls the Token Metrics trading signals
  endpoint every 15 minutes and sends email/push notifications when
  bullish or bearish signals occur for any token.
* **100× Scanner** – Identifies undervalued microcap coins priced
  below $0.02 with strong Token Metrics and fundamental grades and
  caches the top 20 for display in the dashboard.
* **Dashboard** – A public web UI (served separately) that displays
  the current top coins and allows downloading the list as CSV. The
  dashboard automatically refreshes every five minutes.
* **Configurable Notifications** – Supports Gmail SMTP or SendGrid for
  email, and Pushover or Firebase Cloud Messaging for push
  notifications. Configuration is driven by environment variables.

## Repository Structure

```
crypto_app/
├── backend/
│   ├── config.py        # App configuration loaded from environment
│   ├── db.py            # SQLite database helpers
│   ├── main.py          # FastAPI application entrypoint
│   ├── notifiers.py     # Email and push notification logic
│   ├── tasks.py         # Background tasks for signals and scanner
│   └── token_metrics.py # Client for Token Metrics API
├── frontend/
│   ├── index.html       # Simple React dashboard using CDNs
│   └── app.js           # React components for the dashboard
├── requirements.txt     # Python dependencies
└── README.md            # This file
```

## Running the Backend

1. Install Python dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Set the required environment variables. At minimum you need a
   valid **Token Metrics API key**:

   ```bash
   export TOKENMETRICS_API_KEY="your_token_metrics_api_key"
   # Optional: customise other variables such as email/push settings
   ```

3. Start the FastAPI server:

   ```bash
   uvicorn crypto_app.backend.main:app --host 0.0.0.0 --port 8000
   ```

   The backend exposes endpoints under `/api`, e.g. `/api/top-coins`
   and `/api/top-coins/csv`. Background tasks will begin running on
   startup to monitor signals and recompute the scanner.

## Running the Frontend

The frontend is a minimal React application served as static files.
You can host it on any static web server (GitHub Pages, Netlify,
etc.) or serve it locally. To quickly test locally, open
`frontend/index.html` in your browser. Ensure the backend API is
reachable at the same host/port or adjust the fetch URL in
`app.js` accordingly.

## Configuration

The application is configured entirely through environment variables.
Refer to `backend/config.py` for a full list of options and defaults.
Important variables include:

* `TOKENMETRICS_API_KEY` – Your Token Metrics API key (required).
* `EMAIL_PROVIDER` – `gmail` or `sendgrid` to enable email alerts.
* `GMAIL_EMAIL` and `GMAIL_APP_PASSWORD` – Credentials for Gmail SMTP.
* `SENDGRID_API_KEY` and `SENDGRID_FROM_EMAIL` – Credentials for SendGrid.
* `PUSH_PROVIDER` – `pushover` or `firebase` to enable push alerts.
* `PUSHOVER_USER_KEY`, `PUSHOVER_API_TOKEN` – Credentials for Pushover.
* `FCM_SERVER_KEY` – Server key for Firebase Cloud Messaging.

The scan and alert intervals as well as grade thresholds can be
adjusted via `SIGNAL_CHECK_INTERVAL`, `SCANNER_INTERVAL`, `MIN_TM_GRADE`,
`MIN_FUND_GRADE`, `MAX_PRICE` and `TOP_N`.

## Notes

This implementation was developed in an environment without outbound
network access, so API calls to Token Metrics and external
notification providers could not be tested. The code reflects the
expected request formats based on publicly available documentation,
but you may need to adjust endpoints, headers or payloads when
deploying in a networked environment.

For push notifications via Firebase, an endpoint is exposed at
`POST /api/register-fcm-token` to register device tokens. All
registered tokens will receive future FCM notifications.