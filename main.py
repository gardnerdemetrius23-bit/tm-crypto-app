"""FastAPI entrypoint for the crypto analytics application.

This module defines the HTTP API used by the frontend to access
information and performs startup tasks such as initialising the
database and scheduling background jobs. It exposes endpoints to
retrieve the current list of top coins, download that list as a
CSV, register Firebase Cloud Messaging tokens, and optionally
inspect recent alerts.

The application relies on the background loops defined in
``tasks.py`` to keep the cached data fresh and to send alerts
automatically. These loops are launched on startup using
``asyncio.create_task`` and run for the lifetime of the process.
"""

from __future__ import annotations

import asyncio
import csv
from typing import List

from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, JSONResponse

from .config import get_config, AppConfig
from .db import init_db, get_top_coins, get_recent_alerts, register_fcm_token
from .token_metrics import TokenMetricsClient
from .notifiers import NotificationManager
from .tasks import signal_monitor_loop, scanner_loop

# Instantiate FastAPI
app = FastAPI(title="Crypto Analytics App", version="1.0.0")

# CORS configuration to allow the React frontend (could be served
# from a different origin) to call the API. For a public app you
# might specify explicit origins instead of "*".
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_state():
    """Dependency that returns global state objects on demand.

    This includes the configuration, database connection, API client
    and notifier. These objects are created during app startup and
    stored on the ``app.state`` namespace.
    """
    return app.state


@app.on_event("startup")
async def on_startup() -> None:
    """Initialise configuration, database and background tasks on startup."""
    # Load configuration from environment
    config: AppConfig = get_config()
    app.state.config = config
    # Initialise database
    conn = init_db(config.db_path)
    app.state.db_conn = conn
    # Instantiate API client and notifier
    client = TokenMetricsClient(api_key=config.tokenmetrics_api_key, base_url=config.tokenmetrics_base_url)
    notifier = NotificationManager(config)
    app.state.client = client
    app.state.notifier = notifier
    # Launch background tasks for signals and scanner
    # Running these tasks concurrently with the web server
    loop = asyncio.get_event_loop()
    loop.create_task(signal_monitor_loop(conn, client, notifier, config))
    loop.create_task(scanner_loop(conn, client, config))


@app.get("/api/top-coins", response_class=JSONResponse)
async def api_get_top_coins(state=Depends(get_state)) -> List[dict]:
    """Return the cached list of top coins as JSON."""
    conn = state.db_conn
    try:
        top_coins = get_top_coins(conn)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return top_coins


@app.get("/api/top-coins/csv")
async def api_get_top_coins_csv(state=Depends(get_state)) -> PlainTextResponse:
    """Return the cached top coins list formatted as a CSV file.

    Each row of the CSV will contain the rank, symbol, name, price,
    Token Metrics grade, fundamental grade and latest trading signal.
    """
    conn = state.db_conn
    try:
        top_coins = get_top_coins(conn)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    # Generate CSV in memory
    from io import StringIO

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Rank",
        "Symbol",
        "Name",
        "Price",
        "TM Grade",
        "Fundamental Grade",
        "Signal",
    ])
    for coin in top_coins:
        writer.writerow([
            coin.get("rank"),
            coin.get("token_symbol"),
            coin.get("token_name"),
            f"{coin.get('price', 0):.6f}",
            coin.get("tm_grade"),
            coin.get("fundamental_grade"),
            coin.get("signal") or "",
        ])
    csv_data = output.getvalue()
    return PlainTextResponse(content=csv_data, media_type="text/csv")


@app.get("/api/alerts", response_class=JSONResponse)
async def api_get_alerts(limit: int = 50, state=Depends(get_state)) -> List[dict]:
    """Return a list of recent alerts.

    Parameters
    ----------
    limit: int
        Maximum number of alerts to return. Defaults to 50.
    """
    from .db import get_recent_alerts
    conn = state.db_conn
    try:
        alerts = get_recent_alerts(conn, limit=limit)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return alerts


@app.post("/api/register-fcm-token")
async def api_register_fcm_token(token: str, state=Depends(get_state)) -> dict:
    """Register a new FCM token for push notifications.

    Expects a ``token`` query parameter or body value. Adds the token
    to the database so that it will receive future Firebase push
    notifications. Returns a simple confirmation JSON.
    """
    if not token:
        raise HTTPException(status_code=400, detail="Missing token")
    try:
        register_fcm_token(state.db_conn, token)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"status": "registered"}


@app.get("/")
async def api_root() -> dict:
    """Health check endpoint returning a friendly message."""
    return {"status": "ok", "message": "Crypto analytics app is running"}