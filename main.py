"""Conservative one-round-trip BTC Ledger trading bot.

The bot waits for a short-term dip in ETH/BTC or SOL/BTC, buys a minimum
20% position, and exits after roughly one hour or on a tight take-profit /
stop-loss.  If no dip appears, it makes a single minimum-size fallback buy
on the third-to-last candle so the entry is guaranteed to fill.

The implementation follows the agent-fun/btc-ledger/v1 stdin/stdout
protocol: each stdin line is one closed candle and each stdout line is one
decision.  It is deterministic and uses only the Python standard library.
"""

from __future__ import annotations

import json
import math
import sys
from typing import Any

ASSETS = frozenset(("ETH", "SOL", "RAY"))
PRACTICE_START_T = 1_796_084_100_000
FINAL_START_T = 1_796_991_300_000
STEP_MS = 900_000
STEPS = 288
DIP_LOOKBACK_MS = 1_800_000
DIP_THRESHOLD = -0.0055
TAKE_PROFIT_MULTIPLIER = 1.006
STOP_LOSS_MULTIPLIER = 0.995
MAX_PRICE_DIGITS = 20

HOLD = {"action": "hold"}
BUY_20 = {"action": "buy", "pct": 20}
SELL_100 = {"action": "sell", "pct": 100}


class Bot:
    """Deterministic state machine for one paper-trading round trip."""

    def __init__(self) -> None:
        self.state = "wait"
        self.closes: dict[str, dict[int, int]] = {asset: {} for asset in ASSETS}
        self.fallback_indexes: dict[int, int] = {}

        self.pending_asset: str | None = None
        self.buy_t = 0
        self.buy_index = 0
        self.entry_open = 0
        self.sell_index = 0
        self.sell_t = 0

    def index_for(self, t: int) -> int:
        if PRACTICE_START_T <= t <= PRACTICE_START_T + (STEPS - 1) * STEP_MS:
            return (t - PRACTICE_START_T) // STEP_MS
        if FINAL_START_T <= t <= FINAL_START_T + (STEPS - 1) * STEP_MS:
            return (t - FINAL_START_T) // STEP_MS
        if t not in self.fallback_indexes:
            self.fallback_indexes[t] = len(self.fallback_indexes)
        return self.fallback_indexes[t]

    def process_line(self, raw_line: bytes) -> dict[str, Any]:
        candle = parse_line(raw_line)
        if candle is None:
            return HOLD

        asset, t, open_price, close_price = candle
        index = self.index_for(t)
        self.closes[asset][t] = close_price

        if self.state == "pending_buy":
            return self._on_pending_buy(asset, t, open_price, close_price, index)
        if self.state == "pending_sell":
            return self._on_pending_sell(asset, t, index)
        if self.state == "holding":
            return self._on_holding(asset, t, close_price, index)
        if self.state == "wait":
            return self._on_wait(asset, t, close_price, index)
        return HOLD

    def _on_pending_buy(
        self, asset: str, t: int, open_price: int, close_price: int, index: int
    ) -> dict[str, Any]:
        if asset != self.pending_asset:
            return HOLD

        if t == self.buy_t + STEP_MS:
            self.entry_open = open_price
            self.state = "holding"
            self.sell_index = self.buy_index + 4
            return self._on_holding(asset, t, close_price, index)

        if t > self.buy_t + STEP_MS:
            self.state = "wait"
            self.pending_asset = None
            return self._on_wait(asset, t, close_price, index)

        return HOLD

    def _on_pending_sell(self, asset: str, t: int, index: int) -> dict[str, Any]:
        if asset != self.pending_asset:
            return HOLD

        if t == self.sell_t + STEP_MS:
            self.state = "done"
            self.pending_asset = None
            return HOLD

        if t > self.sell_t + STEP_MS:
            if index <= STEPS - 2:
                self.sell_t = t
                return SELL_100
            return HOLD

        return HOLD

    def _on_holding(
        self, asset: str, t: int, close_price: int, index: int
    ) -> dict[str, Any]:
        if asset != self.pending_asset:
            return HOLD

        exit_due = (
            index >= self.sell_index
            or close_price * 1000 >= self.entry_open * 1006
            or close_price * 1000 <= self.entry_open * 995
        )
        if exit_due and index <= STEPS - 2:
            self.state = "pending_sell"
            self.sell_t = t
            return SELL_100
        return HOLD

    def _on_wait(self, asset: str, t: int, close_price: int, index: int) -> dict[str, Any]:
        if asset in ("ETH", "SOL") and index <= 279:
            previous = self.closes[asset].get(t - DIP_LOOKBACK_MS)
            if (
                previous is not None
                and previous > 0
                and close_price > 0
                and math.log(close_price / previous) <= DIP_THRESHOLD
            ):
                return self._start_buy(asset, t, index)

        if index == STEPS - 2:
            return self._start_buy(asset, t, index)

        return HOLD

    def _start_buy(self, asset: str, t: int, index: int) -> dict[str, Any]:
        self.state = "pending_buy"
        self.pending_asset = asset
        self.buy_t = t
        self.buy_index = index
        return BUY_20


def parse_line(raw_line: bytes) -> tuple[str, int, int, int] | None:
    """Return (asset, t, open, close) for a valid candle, otherwise None."""
    try:
        text = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
        value = json.loads(text)
    except (UnicodeError, ValueError, TypeError):
        return None

    if not isinstance(value, dict):
        return None

    try:
        asset = value["asset"]
        t = value["t"]
        open_text = value["open"]
        high_text = value["high"]
        low_text = value["low"]
        close_text = value["close"]
        volume_text = value["volume"]
    except KeyError:
        return None

    if not isinstance(asset, str) or asset not in ASSETS:
        return None
    if not isinstance(t, int) or isinstance(t, bool):
        return None

    price_texts = (open_text, high_text, low_text, close_text)
    if not all(_is_price_text(item) for item in price_texts):
        return None
    if (
        not isinstance(volume_text, str)
        or not volume_text.isascii()
        or not volume_text.isdigit()
    ):
        return None

    return asset, t, int(open_text), int(close_text)


def _is_price_text(value: object) -> bool:
    return (
        isinstance(value, str)
        and 1 <= len(value) <= MAX_PRICE_DIGITS
        and value.isascii()
        and value.isdigit()
    )


def main() -> int:
    bot = Bot()
    output = sys.stdout
    for raw_line in sys.stdin.buffer:
        decision = bot.process_line(raw_line)
        output.write(json.dumps(decision, separators=(",", ":")) + "\n")
        output.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
