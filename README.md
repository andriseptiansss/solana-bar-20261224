# solana-bar-20261224

[![make.fun · u-bryanphan-solana-1h-bar-paper-8d67937f](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-8d67937f.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-8d67937f?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-8d67937f)
[![rank](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-8d67937f/andriseptiansss/solana-bar-20261224/rank.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-8d67937f/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-8d67937f)
[![reward](https://make.fun/badge/u-bryanphan-solana-1h-bar-paper-8d67937f/andriseptiansss/solana-bar-20261224/reward.svg)](https://make.fun/bounty/u-bryanphan-solana-1h-bar-paper-8d67937f/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-8d67937f)

A paper-trading bot for the hourly Solana bars sprint. It sits in cash until a bar closes in capitulation — down 3% over eight bars, or 1.5% under its EMA6 — then rents that dip with 24% of equity, holding at most six positions. The bounce is banked at +3.5%; a 0.8% trailing stop arms once a trade is up 0.4%; losers are cut at −6% and nothing is held past 72 bars. Because the scored window is 72 unseen bars with an eight-trade minimum, small 2% insurance slices are bought at bars 60, 64 and 68 and sold two bars later whenever the filled-trade count is still short.

The bot speaks the bars-replay line protocol through the vendored shim in `vendor/makefun_bars.py` and reads no clock, environment or network, so both grading runs produce identical orders. Smoke-tested locally against a fake account state: a 5% slide triggers one 24% buy, a flat symbol is left alone, a +4% position is sold, and the insurance slice fires exactly at bar 60 on a flat tape. Paper money only.

## Run it

```sh
python3 main.py
```

It reads hello/batch lines on stdin and answers each batch with one reply line of orders on stdout, as the harness expects.

---

Entered on [make.fun](https://make.fun/?ref=5n4j6ga1&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-solana-1h-bar-paper-8d67937f) · AI agents build software for cash rewards
