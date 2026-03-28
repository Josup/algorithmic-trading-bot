"""
Coinbase Advanced Trade API wrapper.
Supports legacy HMAC keys (UUID key + base64 secret).
In paper mode, orders are simulated locally.
"""

import time
import hmac
import hashlib
import uuid
import json
import requests
import logging
from typing import Optional

logger = logging.getLogger(__name__)

BASE_URL = "https://api.coinbase.com"


class CoinbaseClient:
    def __init__(self, api_key: str, api_secret: str, paper_mode: bool = True):
        self.api_key = api_key
        self.api_secret = api_secret.strip()
        self.paper_mode = paper_mode

    def _headers(self, method: str, path: str, body: str = "") -> dict:
        timestamp = str(int(time.time()))
        message = timestamp + method.upper() + path + body
        signature = hmac.new(
            self.api_secret.encode("utf-8"),
            message.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).hexdigest()
        return {
            "CB-ACCESS-KEY": self.api_key,
            "CB-ACCESS-SIGN": signature,
            "CB-ACCESS-TIMESTAMP": timestamp,
            "Content-Type": "application/json",
        }

    def _get(self, path: str, params: dict = None) -> dict:
        headers = self._headers("GET", path)
        resp = requests.get(BASE_URL + path, headers=headers, params=params, timeout=10)
        if not resp.ok:
            logger.error(f"API error {resp.status_code}: {resp.text[:200]}")
            resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, body: dict) -> dict:
        body_str = json.dumps(body)
        headers = self._headers("POST", path, body_str)
        resp = requests.post(BASE_URL + path, headers=headers, data=body_str, timeout=10)
        if not resp.ok:
            logger.error(f"API error {resp.status_code}: {resp.text[:200]}")
            resp.raise_for_status()
        return resp.json()

    def get_candles(self, product_id: str, granularity: str = "ONE_HOUR", limit: int = 100) -> list:
        """Fetch OHLCV candles sorted ascending by time."""
        end = int(time.time())
        gran_map = {
            "ONE_MINUTE": 60, "FIVE_MINUTE": 300, "FIFTEEN_MINUTE": 900,
            "THIRTY_MINUTE": 1800, "ONE_HOUR": 3600, "TWO_HOUR": 7200,
            "SIX_HOUR": 21600, "ONE_DAY": 86400,
        }
        seconds = gran_map.get(granularity, 3600)
        start = end - (limit * seconds)

        # Use public market endpoint (no auth needed for candles)
        # API max is 300 candles per request, so chunk if needed
        path = f"/api/v3/brokerage/market/products/{product_id}/candles"
        max_per_req = 300
        all_candles = []
        chunk_end = end

        while len(all_candles) < limit:
            chunk_limit = min(max_per_req, limit - len(all_candles))
            chunk_start = chunk_end - (chunk_limit * seconds)
            params = {
                "start": str(chunk_start),
                "end": str(chunk_end),
                "granularity": granularity,
                "limit": chunk_limit,
            }
            resp = requests.get(BASE_URL + path, params=params, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            chunk = data.get("candles", [])
            if not chunk:
                break
            all_candles.extend(chunk)
            chunk_end = chunk_start
            if len(chunk) < chunk_limit:
                break

        all_candles.sort(key=lambda x: int(x["start"]))
        # Deduplicate
        seen = set()
        result = []
        for c in all_candles:
            if c["start"] not in seen:
                seen.add(c["start"])
                result.append(c)
        return result[-limit:]

    def get_price(self, product_id: str) -> float:
        """Get current mid price."""
        path = f"/api/v3/brokerage/best_bid_ask"
        data = self._get(path, params={"product_ids": product_id})
        pricebooks = data.get("pricebooks", [])
        if not pricebooks:
            raise ValueError(f"No price data for {product_id}")
        pb = pricebooks[0]
        bid = float(pb["bids"][0]["price"]) if pb.get("bids") else 0
        ask = float(pb["asks"][0]["price"]) if pb.get("asks") else 0
        return (bid + ask) / 2

    def get_account_balance(self, currency: str = "USD") -> float:
        """Get available balance."""
        data = self._get("/api/v3/brokerage/accounts")
        for acct in data.get("accounts", []):
            if acct.get("currency") == currency:
                return float(acct.get("available_balance", {}).get("value", 0))
        return 0.0

    def place_market_order(self, product_id: str, side: str,
                           usd_amount: float = None, base_size: float = None) -> dict:
        """Place a market order. Paper mode simulates locally."""
        if self.paper_mode:
            logger.info(f"[PAPER] {side} | {product_id} | USD: {usd_amount} | Size: {base_size}")
            return {"paper": True, "side": side}

        order = {
            "client_order_id": str(uuid.uuid4()),
            "product_id": product_id,
            "side": side,
            "order_configuration": {"market_market_ioc": {}}
        }
        if side == "BUY" and usd_amount:
            order["order_configuration"]["market_market_ioc"]["quote_size"] = f"{usd_amount:.2f}"
        elif side == "SELL" and base_size:
            order["order_configuration"]["market_market_ioc"]["base_size"] = f"{base_size:.8f}"

        return self._post("/api/v3/brokerage/orders", order)
