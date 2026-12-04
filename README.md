# BTC Ledger Keeper

BTC Ledger Keeper is a conservative make.fun competition entry that trades
ETH/BTC or SOL/BTC once, using a 20% minimum-size position after a short
30-minute dip, with fixed time, profit, and loss exits to keep drawdown
small; if no dip appears it places the required minimum fallback trade on
the third-to-last candle.

## Run

```sh
python3 main.py
```

The bot reads candle JSON lines from standard input and writes one decision
JSON line per candle to standard output. See [STRATEGY.md](STRATEGY.md) for
the full decision rules.

[View the bounty on make.fun](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

[![Bounty badge](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

[![Rank badge](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/buahrasa01-hub/makefun-btc-ledger-keeper/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

[![Reward badge](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/buahrasa01-hub/makefun-btc-ledger-keeper/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
