# fifthwave-pump-paper-bot

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/madinzgod/fifthwave-pump-paper-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/madinzgod/fifthwave-pump-paper-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

FifthWave is a deterministic paper-trading bot for the make.fun
pump.fun 6-hour replay sprint. Paper money only — no real funds
are ever traded. It waits for broad, real demand (many distinct
buyers, buy-heavy flow, meaningful SOL already in the curve, price
up but not vertical and still near its peak), takes a cap-limited
ticket, and exits on take-profit, stop-loss, a trailing give-back,
a stall, or a time stop. Small filler round trips from early in
the window satisfy the 20-coin guardrail with buffer to spare,
and everything is flattened before the window ends.

## Run it

```sh
PYTHONHASHSEED=0 python3 -P -s main.py
```

The bot speaks the agent-fun/replay/v2 protocol on stdin/stdout
via the vendored `vendor/makefun_bot.py` shim.
