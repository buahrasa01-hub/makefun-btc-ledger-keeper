"""Protocol-level tests for the BTC Ledger bot."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOT = ROOT / "main.py"

START_T = 1_796_084_100_000
STEP_MS = 900_000
ASSETS = ("ETH", "SOL", "RAY")

HOLD = {"action": "hold"}
BUY_20 = {"action": "buy", "pct": 20}
SELL_100 = {"action": "sell", "pct": 100}


def candle_line(
    asset: str,
    index: int,
    open_price: int = 1_000_000,
    close_price: int | None = None,
) -> bytes:
    """Build one valid candle line at a synthetic practice-window index."""
    if close_price is None:
        close_price = open_price
    candle = {
        "asset": asset,
        "t": START_T + index * STEP_MS,
        "open": str(open_price),
        "high": str(max(open_price, close_price)),
        "low": str(min(open_price, close_price)),
        "close": str(close_price),
        "volume": "0",
    }
    return (json.dumps(candle, separators=(",", ":")) + "\n").encode()


def step_lines(
    index: int,
    open_price: int = 1_000_000,
    close_price: int | None = None,
) -> list[bytes]:
    return [
        candle_line(asset, index, open_price, close_price) for asset in ASSETS
    ]


class BotProtocolTests(unittest.TestCase):
    def run_bot(self, input_lines: list[bytes]) -> list[dict]:
        process = subprocess.run(
            [sys.executable, "-P", "-s", str(BOT)],
            input=b"".join(input_lines),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(process.returncode, 0)
        self.assertEqual(process.stderr, b"")

        output_lines = process.stdout.splitlines()
        self.assertEqual(
            len(output_lines),
            len(input_lines),
            "the bot must emit exactly one decision per input line",
        )
        return [json.loads(line) for line in output_lines]

    def test_fallback_buy_at_step_286(self) -> None:
        lines: list[bytes] = []
        for index in range(287):
            lines.extend(step_lines(index))

        decisions = self.run_bot(lines)

        for position, decision in enumerate(decisions):
            expected = BUY_20 if position == 286 * len(ASSETS) else HOLD
            self.assertEqual(decision, expected, f"unexpected decision at {position}")

    def test_dip_fill_and_timed_exit(self) -> None:
        prices = {index: 1_000_000 for index in range(16)}
        for index in range(10, 16):
            prices[index] = 994_000

        lines: list[bytes] = []
        for index in range(16):
            lines.extend(step_lines(index, open_price=prices[index]))

        decisions = self.run_bot(lines)

        self.assertEqual(decisions[10 * len(ASSETS)], BUY_20)
        self.assertEqual(decisions[11 * len(ASSETS)], HOLD)
        self.assertEqual(decisions[12 * len(ASSETS)], HOLD)
        self.assertEqual(decisions[13 * len(ASSETS)], HOLD)
        self.assertEqual(decisions[14 * len(ASSETS)], SELL_100)
        self.assertEqual(decisions[15 * len(ASSETS)], HOLD)
        self.assertEqual(sum(item == BUY_20 for item in decisions), 1)
        self.assertEqual(sum(item == SELL_100 for item in decisions), 1)

    def test_take_profit_after_fill(self) -> None:
        prices = {
            0: 1_000_000,
            1: 1_000_000,
            2: 1_000_000,
            3: 1_000_000,
            4: 1_000_000,
            5: 1_000_000,
            6: 1_000_000,
            7: 1_000_000,
            8: 1_000_000,
            9: 1_000_000,
            10: 994_000,
            11: 994_000,
            12: 1_000_000,
            13: 1_000_000,
        }

        lines: list[bytes] = []
        for index in range(14):
            lines.extend(step_lines(index, open_price=prices[index]))

        decisions = self.run_bot(lines)

        self.assertEqual(decisions[10 * len(ASSETS)], BUY_20)
        self.assertEqual(decisions[11 * len(ASSETS)], HOLD)
        self.assertEqual(decisions[12 * len(ASSETS)], SELL_100)
        self.assertEqual(sum(item == SELL_100 for item in decisions), 1)

    def test_rejected_buy_returns_to_wait_then_falls_back(self) -> None:
        lines: list[bytes] = []
        for index in range(121):
            price = 994_000 if index == 120 else 1_000_000
            lines.extend(step_lines(index, open_price=price))

        # There is no ETH line at index 121, so the buy order is rejected when
        # the next ETH line arrives at index 122.
        lines.extend(step_lines(122))
        lines.extend(step_lines(286))

        decisions = self.run_bot(lines)

        self.assertEqual(decisions[120 * len(ASSETS)], BUY_20)
        rejected_line_position = 121 * len(ASSETS)
        self.assertEqual(decisions[rejected_line_position], HOLD)
        self.assertEqual(decisions[rejected_line_position + len(ASSETS)], BUY_20)

    def test_garbage_lines_hold_and_keep_lockstep(self) -> None:
        too_long_price = "1" * 21
        garbage = [
            b"\n",
            b"not json\n",
            b"{}\n",
            b"[]\n",
            b'{"asset":"ETH"}\n',
            b'{"asset":"ETH","t":"1796084100000","open":"1",'
            b'"high":"1","low":"1","close":"1","volume":"0"}\n',
            b'{"asset":"BTC","t":1796084100000,"open":"1",'
            b'"high":"1","low":"1","close":"1","volume":"0"}\n',
            ('{"asset":"ETH","t":1796084100000,"open":"' + too_long_price + '",'
             '"high":"1","low":"1","close":"1","volume":"0"}\n').encode(),
            b'{"asset":"ETH","t":1796084100000,"open":1,'
            b'"high":"1","low":"1","close":"1","volume":"0"}\n',
            b'{"asset":"ETH","t":1796084100000,"open":"1",'
            b'"high":"1","low":"1","close":"1","volume":0}\n',
            b'{"asset":"ETH","t":' + b"9" * 5000 + b',"open":"1",'
            b'"high":"1","low":"1","close":"1","volume":"0"}\n',
        ]
        lines = garbage + step_lines(0) + step_lines(1)

        decisions = self.run_bot(lines)

        self.assertEqual(len(decisions), len(lines))
        self.assertTrue(all(decision == HOLD for decision in decisions))


if __name__ == "__main__":
    unittest.main()
