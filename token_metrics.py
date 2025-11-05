"""Client for interacting with the Token Metrics API.

This module provides a simple, synchronous client for the Token
Metrics API. It encapsulates common operations such as fetching the
list of supported tokens, retrieving trading signals, obtaining
current prices and obtaining the Token Metrics and fundamental
grades for individual tokens.

The client expects a valid API key to be provided. Without a key
most endpoints will return an HTTP 401/403 error. See the Token
Metrics developer portal for details on obtaining a free API key.

Note: Network access is not available in the execution environment
this code was developed in, so these functions could not be
executed during testing. They are provided here for completeness
and should work in an environment with outbound internet access.
"""

from __future__ import annotations

import json
from typing import List, Dict, Optional, Any

import requests


class TokenMetricsClient:
    """Lightweight client for interacting with the Token Metrics API."""

    def __init__(self, api_key: str, base_url: str = "https://api.tokenmetrics.com") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        # Prepare a requests session for connection reuse
        self.session = requests.Session()
        # Include the API key as a Bearer token if provided
        if self.api_key:
            self.session.headers.update({"Authorization": f"Bearer {self.api_key}"})

    def _get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Internal helper to perform GET requests.

        Raises RuntimeError on non-success HTTP responses.
        """
        url = f"{self.base_url}{endpoint}"
        try:
            resp = self.session.get(url, params=params, timeout=30)
        except Exception as exc:
            raise RuntimeError(f"HTTP request to {url} failed: {exc}") from exc
        if resp.status_code >= 400:
            raise RuntimeError(f"API request to {url} failed with status {resp.status_code}: {resp.text}")
        # Attempt to parse JSON; fallback to raw text
        try:
            return resp.json()
        except json.JSONDecodeError:
            return resp.text

    def fetch_tokens(self) -> List[Dict[str, Any]]:
        """Retrieve the list of all available tokens.

        Returns
        -------
        List[Dict[str, Any]]
            A list of token metadata objects. Each object typically
            contains keys such as ``symbol``, ``name`` and a unique
            identifier. See the Token Metrics API documentation for
            the exact schema.
        """
        data = self._get("/v2/tokens")
        # Many Token Metrics endpoints wrap the payload in a top-level
        # ``data`` field. Handle both possibilities.
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data if isinstance(data, list) else []

    def fetch_trading_signals(self) -> List[Dict[str, Any]]:
        """Fetch the latest trading signals for all tokens.

        Returns
        -------
        List[Dict[str, Any]]
            A list of trading signal objects. Each object contains at
            least ``symbol`` and ``type`` keys where ``type`` may be
            'bullish', 'bearish' or 'neutral'. Additional keys such as
            confidence score or timestamp may also be present.
        """
        data = self._get("/v2/trading-signals")
        if isinstance(data, dict) and "data" in data:
            return data["data"]
        return data if isinstance(data, list) else []

    def fetch_price(self, symbol: str) -> Optional[float]:
        """Fetch the current price for a given token symbol.

        Parameters
        ----------
        symbol: str
            The token symbol (e.g. 'BTC').

        Returns
        -------
        Optional[float]
            The price of the token in USD if available, otherwise None.
        """
        data = self._get("/v2/price", params={"symbol": symbol})
        # Some responses wrap price under ``price`` or ``data.price``
        if isinstance(data, dict):
            # Handle { "symbol": { "price": 123.45 } } or { "price": 123.45 }
            if "price" in data:
                return float(data["price"]) if data["price"] is not None else None
            if symbol in data and isinstance(data[symbol], dict) and "price" in data[symbol]:
                return float(data[symbol]["price"]) if data[symbol]["price"] is not None else None
            if "data" in data and isinstance(data["data"], dict) and "price" in data["data"]:
                return float(data["data"]["price"])
        return None

    def fetch_tm_grade(self, symbol: str) -> Optional[float]:
        """Retrieve the Token Metrics (trader) grade for a given symbol.

        Parameters
        ----------
        symbol: str
            The token symbol.

        Returns
        -------
        Optional[float]
            The grade as a float (0-100) if available, otherwise None.
        """
        data = self._get("/v2/tm-grade", params={"symbol": symbol})
        if isinstance(data, dict):
            # Some responses embed the grade directly in top-level
            # { "grade": 75.1 }
            if "grade" in data:
                return float(data["grade"])
            # Or under data.grade
            if "data" in data and isinstance(data["data"], dict) and "grade" in data["data"]:
                return float(data["data"]["grade"])
        return None

    def fetch_fundamental_grade(self, symbol: str) -> Optional[float]:
        """Retrieve the fundamental grade for a given symbol.

        Parameters
        ----------
        symbol: str
            The token symbol.

        Returns
        -------
        Optional[float]
            The fundamental grade (0-100) if available, otherwise None.
        """
        data = self._get("/v2/fundamental-grade", params={"symbol": symbol})
        if isinstance(data, dict):
            if "grade" in data:
                return float(data["grade"])
            if "data" in data and isinstance(data["data"], dict) and "grade" in data["data"]:
                return float(data["data"]["grade"])
        return None