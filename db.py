"""Database utilities for the crypto analytics application.

This module encapsulates all interactions with the SQLite database
used by the application. It defines functions to initialise the
database schema and perform CRUD operations on the various tables
used to persist state, including signal history, last known
signals, cached top coin lists and device tokens for push
notifications.

The SQLite connection returned from :func:`init_db` has a row
factory configured so that results can be accessed by column name.
All functions accept this connection object and perform their
queries accordingly. Because FastAPI may execute tasks on
different threads, the connection is created with
``check_same_thread=False``.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
from typing import Iterable, List, Optional, Dict, Any


def init_db(db_path: str) -> sqlite3.Connection:
    """Initialise the SQLite database and return a connection.

    If the database file does not exist this function will create it
    and set up the necessary tables. If the tables already exist they
    will not be modified. The connection returned is configured
    without thread checking so it may be safely shared across threads
    (FastAPI tasks may run concurrently).

    Parameters
    ----------
    db_path: str
        Path to the SQLite database file.

    Returns
    -------
    sqlite3.Connection
        A connection object to the SQLite database.
    """
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    # Table for storing the last known signal per token
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS last_signals (
            token_symbol TEXT PRIMARY KEY,
            last_signal TEXT,
            last_timestamp TEXT
        )
        """
    )
    # Table for storing alert history
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_symbol TEXT NOT NULL,
            signal TEXT NOT NULL,
            price REAL,
            timestamp TEXT NOT NULL
        )
        """
    )
    # Table for storing cached top coins list
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS top_coins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rank INTEGER NOT NULL,
            token_symbol TEXT NOT NULL,
            token_name TEXT,
            price REAL,
            tm_grade REAL,
            fundamental_grade REAL,
            signal TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )
    # Table for storing FCM device tokens
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS fcm_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token TEXT NOT NULL UNIQUE,
            registered_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def insert_or_update_last_signal(conn: sqlite3.Connection, token_symbol: str, signal: str, timestamp: str) -> None:
    """Insert or update the last signal for a given token.

    Parameters
    ----------
    conn: sqlite3.Connection
        The SQLite connection to use.
    token_symbol: str
        The symbol of the token.
    signal: str
        The new signal type (e.g., 'bullish' or 'bearish').
    timestamp: str
        The ISO formatted timestamp of the signal.
    """
    conn.execute(
        """
        INSERT INTO last_signals (token_symbol, last_signal, last_timestamp)
        VALUES (?, ?, ?)
        ON CONFLICT(token_symbol) DO UPDATE SET
            last_signal = excluded.last_signal,
            last_timestamp = excluded.last_timestamp
        """,
        (token_symbol, signal, timestamp),
    )
    conn.commit()


def get_last_signal(conn: sqlite3.Connection, token_symbol: str) -> Optional[str]:
    """Retrieve the last known signal for a token.

    Parameters
    ----------
    conn: sqlite3.Connection
        The database connection to use.
    token_symbol: str
        The token symbol to look up.

    Returns
    -------
    Optional[str]
        The last signal string if present, otherwise None.
    """
    row = conn.execute(
        "SELECT last_signal FROM last_signals WHERE token_symbol = ?", (token_symbol,)
    ).fetchone()
    return row[0] if row else None


def insert_alert(conn: sqlite3.Connection, token_symbol: str, signal: str, price: Optional[float], timestamp: str) -> None:
    """Insert a new alert record into the alerts table.

    Parameters
    ----------
    conn: sqlite3.Connection
        The database connection to use.
    token_symbol: str
        The symbol of the token the alert relates to.
    signal: str
        The signal type (e.g., 'bullish' or 'bearish').
    price: Optional[float]
        The price of the token at the time of the alert. May be None if
        unknown.
    timestamp: str
        ISO formatted timestamp of when the alert was generated.
    """
    conn.execute(
        "INSERT INTO alerts (token_symbol, signal, price, timestamp) VALUES (?, ?, ?, ?)",
        (token_symbol, signal, price, timestamp),
    )
    conn.commit()


def get_recent_alerts(conn: sqlite3.Connection, limit: int = 50) -> List[Dict[str, Any]]:
    """Retrieve a list of recent alerts ordered by most recent first.

    Parameters
    ----------
    conn: sqlite3.Connection
        The database connection to use.
    limit: int, optional
        The maximum number of alerts to return. Defaults to 50.

    Returns
    -------
    List[Dict[str, Any]]
        A list of dictionaries representing alert records.
    """
    rows = conn.execute(
        "SELECT token_symbol, signal, price, timestamp FROM alerts ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(row) for row in rows]


def update_top_coins(conn: sqlite3.Connection, coins: Iterable[Dict[str, Any]]) -> None:
    """Replace the cached top coins list with the given data.

    All existing rows in ``top_coins`` will be deleted and replaced
    with the supplied records. Each record is expected to contain
    keys: ``rank``, ``token_symbol``, ``token_name``, ``price``,
    ``tm_grade``, ``fundamental_grade`` and ``signal``.

    Parameters
    ----------
    conn: sqlite3.Connection
        The database connection to use.
    coins: Iterable[Dict[str, Any]]
        An iterable of dictionaries representing the coins to store.
    """
    # Clear existing entries
    conn.execute("DELETE FROM top_coins")
    # Insert new entries
    now = _dt.datetime.utcnow().isoformat()
    for coin in coins:
        conn.execute(
            """
            INSERT INTO top_coins (
                rank, token_symbol, token_name, price,
                tm_grade, fundamental_grade, signal, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                coin.get("rank"),
                coin.get("token_symbol"),
                coin.get("token_name"),
                coin.get("price"),
                coin.get("tm_grade"),
                coin.get("fundamental_grade"),
                coin.get("signal"),
                now,
            ),
        )
    conn.commit()


def get_top_coins(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Retrieve the current list of top coins from the cache.

    Returns
    -------
    List[Dict[str, Any]]
        A list of dictionaries representing the top coins, ordered by rank.
    """
    rows = conn.execute(
        "SELECT rank, token_symbol, token_name, price, tm_grade, fundamental_grade, signal FROM top_coins ORDER BY rank ASC"
    ).fetchall()
    return [dict(row) for row in rows]


def register_fcm_token(conn: sqlite3.Connection, token: str) -> None:
    """Register a new Firebase Cloud Messaging device token.

    If the token already exists in the table it will not be inserted again.

    Parameters
    ----------
    conn: sqlite3.Connection
        The database connection to use.
    token: str
        The FCM device token to register.
    """
    conn.execute(
        """
        INSERT OR IGNORE INTO fcm_tokens (token, registered_at)
        VALUES (?, ?)
        """,
        (token, _dt.datetime.utcnow().isoformat()),
    )
    conn.commit()


def get_fcm_tokens(conn: sqlite3.Connection) -> List[str]:
    """Retrieve all registered Firebase Cloud Messaging tokens.

    Parameters
    ----------
    conn: sqlite3.Connection
        The database connection to use.

    Returns
    -------
    List[str]
        A list of device tokens.
    """
    rows = conn.execute("SELECT token FROM fcm_tokens").fetchall()
    return [row[0] for row in rows]