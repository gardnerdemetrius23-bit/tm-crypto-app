"""Background tasks for the crypto analytics application.

This module contains asynchronous loops that periodically
retrieve data from the Token Metrics API, update the local cache
and database, and send notifications when conditions are met.

Two primary loops are defined:

* ``signal_monitor_loop`` polls the trading signals endpoint on
  an interval defined in the configuration. When a bullish or
  bearish signal is detected that differs from the last known
  state for a token, an alert is recorded and notifications are
  dispatched via the configured providers.

* ``scanner_loop`` periodically recomputes the list of top
  undervalued microcap coins according to the parameters in the
  configuration. The results are cached in the database for
  retrieval by the frontend.

These loops are intended to run concurrently alongside the FastAPI
application. They share a common database connection and use
instances of ``TokenMetricsClient`` and ``NotificationManager``
constructed with the application's configuration. Because the
Token Metrics API endpoints are synchronous and could block the
event loop, the heavy work is run in a threadpool via
``asyncio.to_thread``.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from typing import Optional, Dict, Any, List

from .config import AppConfig
from .token_metrics import TokenMetricsClient
from .notifiers import NotificationManager
from .db import (
    insert_or_update_last_signal,
    get_last_signal,
    insert_alert,
    update_top_coins,
    get_fcm_tokens,
)


async def check_trading_signals_once(
    db_conn,
    client: TokenMetricsClient,
    notifier: NotificationManager,
    config: AppConfig,
) -> None:
    """Check trading signals and send alerts for buy/sell events once.

    This function fetches the latest trading signals, iterates over
    them and records new buy/sell signals to the database. When a
    new signal is detected for a given token, notifications are sent
    via email and push according to the configuration.
    """
    # Fetch the signals in a thread to avoid blocking the event loop
    try:
        signals = await asyncio.to_thread(client.fetch_trading_signals)
    except Exception as exc:
        print(f"Error fetching trading signals: {exc}")
        return
    for entry in signals:
        symbol = entry.get("symbol") or entry.get("asset")
        # Some APIs might use uppercase or lowercase; normalise
        if symbol:
            symbol = symbol.upper()
        else:
            continue
        signal_type = entry.get("type") or entry.get("signal")
        if not signal_type:
            continue
        signal_type = signal_type.lower()
        # Only interested in buy/sell signals (bullish/bearish)
        if signal_type not in ("bullish", "bearish"):
            continue
        # Determine if this is a new signal compared to last known
        last = get_last_signal(db_conn, symbol)
        if last and last.lower() == signal_type:
            # No change since last recorded signal; skip to avoid spamming
            continue
        # Retrieve current price if possible (best effort)
        try:
            price = await asyncio.to_thread(client.fetch_price, symbol)
        except Exception:
            price = None
        # Map signal to human friendly term
        human_signal = "BUY" if signal_type == "bullish" else "SELL"
        timestamp = _dt.datetime.utcnow().isoformat()
        insert_or_update_last_signal(db_conn, symbol, signal_type, timestamp)
        insert_alert(db_conn, symbol, signal_type, price, timestamp)
        # Construct notification messages
        email_subject = f"{symbol} {human_signal} Signal"
        price_str = f"${price:,.6f}" if price is not None else "N/A"
        email_body = (
            f"Token: {symbol}\n"
            f"Signal: {human_signal}\n"
            f"Price: {price_str}\n"
            f"Time (UTC): {timestamp}\n"
        )
        try:
            notifier.send_email(email_subject, email_body)
        except Exception as exc:
            print(f"Error sending email notification: {exc}")
        # Push notifications
        push_title = f"{symbol} {human_signal}"
        push_message = f"{symbol} {human_signal} at {price_str}"
        try:
            # Determine push tokens: if FCM, send to all registered devices
            tokens = None
            if config.push_provider.lower() == "firebase":
                tokens = get_fcm_tokens(db_conn)
            notifier.send_push(push_title, push_message, tokens)
        except Exception as exc:
            print(f"Error sending push notification: {exc}")


async def recompute_top_coins_once(
    db_conn,
    client: TokenMetricsClient,
    config: AppConfig,
) -> None:
    """Recompute the top undervalued microcap coins and cache them.

    Applies the filters defined in the configuration (price, TM grade,
    fundamental grade) to the list of tokens returned by the API and
    stores the top ``config.top_n`` results in the database. Errors
    fetching data from the API will be logged and the function will
    return without updating the cache.
    """
    try:
        tokens = await asyncio.to_thread(client.fetch_tokens)
    except Exception as exc:
        print(f"Error fetching token list: {exc}")
        return
    candidates: List[Dict[str, Any]] = []
    for token in tokens:
        symbol = token.get("symbol") or token.get("asset")
        if not symbol:
            continue
        symbol = symbol.upper()
        name = token.get("name", symbol)
        # Fetch price; skip if price unavailable or above threshold
        try:
            price = await asyncio.to_thread(client.fetch_price, symbol)
        except Exception:
            price = None
        if price is None or price > config.max_price:
            continue
        # Fetch grades
        try:
            tm_grade = await asyncio.to_thread(client.fetch_tm_grade, symbol)
        except Exception:
            tm_grade = None
        try:
            fund_grade = await asyncio.to_thread(client.fetch_fundamental_grade, symbol)
        except Exception:
            fund_grade = None
        if tm_grade is None or fund_grade is None:
            continue
        if tm_grade < config.min_tm_grade or fund_grade < config.min_fundamental_grade:
            continue
        # If the token metadata includes an 'undervalued' flag respect it; otherwise assume true
        undervalued = token.get("undervalued", True)
        if not undervalued:
            continue
        candidates.append(
            {
                "symbol": symbol,
                "name": name,
                "price": price,
                "tm_grade": tm_grade,
                "fund_grade": fund_grade,
            }
        )
    # Sort by TM grade descending
    candidates.sort(key=lambda x: x["tm_grade"], reverse=True)
    # Take top N
    top_n = candidates[: config.top_n]
    # Convert to list with rank and signal (optional) fields
    top_coins_payload: List[Dict[str, Any]] = []
    rank = 1
    for item in top_n:
        # Determine current trading signal (best effort)
        signal = None
        try:
            # re-use trading signals call for this symbol to avoid extra request; call dedicated price fetch for each may be heavy; we can skip or call
            # For demonstration we call fetch_trading_signals once outside this loop.
            signal = None
        except Exception:
            signal = None
        top_coins_payload.append(
            {
                "rank": rank,
                "token_symbol": item["symbol"],
                "token_name": item["name"],
                "price": item["price"],
                "tm_grade": item["tm_grade"],
                "fundamental_grade": item["fund_grade"],
                "signal": signal,
            }
        )
        rank += 1
    # Update the cache in the database
    try:
        update_top_coins(db_conn, top_coins_payload)
    except Exception as exc:
        print(f"Error updating top coins cache: {exc}")


async def signal_monitor_loop(db_conn, client: TokenMetricsClient, notifier: NotificationManager, config: AppConfig) -> None:
    """Continuous loop to monitor trading signals at a fixed interval.

    This coroutine runs forever, sleeping for ``config.signal_check_interval``
    seconds between iterations. If an exception occurs during a check it
    will be logged and the loop will continue.
    """
    while True:
        try:
            await check_trading_signals_once(db_conn, client, notifier, config)
        except Exception as exc:
            print(f"Unhandled error in trading signal monitor: {exc}")
        await asyncio.sleep(config.signal_check_interval)


async def scanner_loop(db_conn, client: TokenMetricsClient, config: AppConfig) -> None:
    """Continuous loop to recompute top coins at a fixed interval."""
    while True:
        try:
            await recompute_top_coins_once(db_conn, client, config)
        except Exception as exc:
            print(f"Unhandled error in top coins scanner: {exc}")
        await asyncio.sleep(config.scanner_interval)