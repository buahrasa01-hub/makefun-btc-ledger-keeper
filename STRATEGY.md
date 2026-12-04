# Strategy

## One round trip, minimum size

The bot makes at most one complete ETH/BTC or SOL/BTC round trip. Position
size is always 20%, the protocol minimum, so no more than one fifth of equity
is ever exposed to an asset. Once the sell is filled, the bot stays in the
`done` state and never re-enters.

## Dip entry

While waiting, the bot records every candle close per asset. It buys ETH or
SOL when the current close is at least 0.55% below the close from 30 minutes
earlier, meaning the 15-minute close ratio is at or below `log -0.0055`.
Dip entries are allowed only through step 279, leaving room for the exit.
RAY is never selected by the dip rule.

## Exit rules

The buy decided on one asset's line fills at that asset's next candle open.
After the fill, the bot records the fill open and targets an exit at candle
index `buy_index + 4`, roughly four 15-minute candles after the decision.
It also exits early if the close is at least 0.6% above the fill open
(`entry_open * 1.006`) or at least 0.5% below it
(`entry_open * 0.995`). A sell decided on a line fills at that asset's next
candle open.

## Fallback entry

If no dip has appeared, the first asset line at step 286 receives a
minimum-size 20% buy. Its next candle is the final step, so this guarantees
one filled trade while limiting exposure to the last candle. ETH is normally
first in the input order; SOL or RAY can be selected if ETH has no line at
that step. The final forced sale is left to the competition harness.

## Rejection recovery

An order is rejected if its asset has no candle at the next step. A rejected
buy returns the bot to `wait`, where it can look for another dip or use the
step-286 fallback. A rejected sell leaves the bot holding, reissues the full
sell on the rejecting line when there is still time, and waits for the next
candle. This keeps the bot aligned with the actual fill schedule rather than
assuming every decision executes.

## Drawdown control

The strategy caps both exposure and time in the market: at most 20% of
equity is held, and a normal round trip lasts about one hour. Two 0.3% fees
on a 20% position cost about 0.12% of total equity. Fixed early take-profit
and stop-loss thresholds bound most intra-trade moves, while the fallback
trade keeps the required fill to one candle of exposure.

## Backtest summary

On 81 rolling 288-step windows of ETH/BTC and SOL/BTC 15-minute history, the
median score was 0.99766 with median drawdown about 1210 ppm. A pure
last-candle minimum trade had a median score of 0.99761 over the same runs.
