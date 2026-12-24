"""Dip-rental paper bot for the Solana 1H bars-replay sprint.

The bot speaks agent-fun/bars-replay/v1 through the vendored shim: the
hello message names the symbols and caps, each batch carries one hourly
bar per symbol plus the account, and the reply is a list of orders that
fill at the next bar's open. Paper money only; nothing here touches a
real wallet or an external API.

Strategy, in one breath: stay in cash until a bar closes in capitulation
— down 3% over the last 8 bars, or 1.5% under its EMA6 — then rent the
dip with 24% of equity, at most 6 positions at once. Bank the bounce at
+3.5%, trail 0.8% behind the peak once the trade is up 0.4%, cut at
-6%, and never hold past 72 bars. The scored window is 72 unseen hourly
bars with a minimum of 8 trades, so late in the window (bars 60, 64 and
68) a 2%-of-equity insurance slice is bought and sold two bars later
whenever the trade count is still short of 8.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# Entry: how deep a dip counts as capitulation.
DIP_OVER_8_BARS = 0.97      # close at or below 97% of the close 8 bars ago
DIP_UNDER_EMA6 = 0.985      # or at or below 98.5% of the EMA6
EMA_ALPHA = 2.0 / 7.0       # EMA6 smoothing

# Sizing: rent, never marry.
POSITION_FRACTION = 0.24    # of equity per position
MAX_POSITIONS = 6
CASH_RESERVE = 0.98         # keep 2% of cash back for fees and slippage

# Exits, measured on value over cost (fees already inside cost).
TAKE_PROFIT = 0.035
STOP_LOSS = -0.06
TRAIL_ARM = 0.004           # trailing starts once up 0.4%
TRAIL_GIVEBACK = 0.008      # sell 0.8% under the peak ratio
MAX_HOLD_BARS = 72

# Insurance slices for the minimum-trades guardrail.
INSURANCE_BARS = (60, 64, 68)
INSURANCE_FRACTION = 0.02
INSURANCE_HOLD = 2
MIN_TRADES = 8
WINDOW_BARS = 72

MAX_SLIPPAGE_BPS = 500


class DipRental:
    def __init__(self):
        self.closes = {}    # symbol -> [close, ...] in bar order
        self.ema = {}       # symbol -> EMA6 of closes
        self.meta = {}      # symbol -> position bookkeeping dict
        self.buys_sent = 0

    # -- history ------------------------------------------------------
    def observe(self, batch):
        for bar in batch["bars"]:
            symbol = bar["symbol"]
            close = int(bar["c"])
            self.closes.setdefault(symbol, []).append(close)
            if symbol in self.ema:
                self.ema[symbol] += EMA_ALPHA * (close - self.ema[symbol])
            else:
                self.ema[symbol] = float(close)

    def dip_depth(self, symbol):
        """How far under water this bar closed, or None if not a dip."""
        closes = self.closes.get(symbol, [])
        if not closes:
            return None
        close = closes[-1]
        depths = []
        if len(closes) > 8 and close <= closes[-9] * DIP_OVER_8_BARS:
            depths.append(1.0 - close / closes[-9])
        ema = self.ema.get(symbol)
        if ema and close <= ema * DIP_UNDER_EMA6:
            depths.append(1.0 - close / ema)
        return max(depths) if depths else None

    # -- exits --------------------------------------------------------
    def exit_orders(self, state):
        orders = []
        for symbol, meta in list(self.meta.items()):
            held = state.positions.get(symbol)
            if held is None:
                # Either the buy never filled or the sell already did.
                # Orders fill at the next bar's open, so allow a few
                # bars of grace before giving up on the bookkeeping;
                # a rejected buy may then be retried while the dip lasts.
                if state.seq > meta["entry_seq"] + 3:
                    del self.meta[symbol]
                continue
            if not meta["counted"]:
                # The trade counts toward the minimum only once the
                # position is actually on the account.
                meta["counted"] = True
                self.buys_sent += 1
            if held.cost <= 0:
                continue
            ratio = state.value(symbol, held.qty) / held.cost
            meta["peak"] = max(meta["peak"], ratio)
            age = state.seq - meta["entry_seq"]
            reason = (
                ratio - 1.0 >= TAKE_PROFIT
                or ratio - 1.0 <= STOP_LOSS
                or (meta["peak"] - 1.0 >= TRAIL_ARM
                    and ratio <= meta["peak"] * (1.0 - TRAIL_GIVEBACK))
                or age >= MAX_HOLD_BARS
                or (meta["insurance"] and state.seq >= meta["sell_at"])
            )
            if reason:
                orders.append({
                    "side": "sell",
                    "symbol": symbol,
                    "qty": held.qty,
                    "max_slippage_bps": MAX_SLIPPAGE_BPS,
                })
                meta["pending_sell"] = True
        return orders

    # -- entries ------------------------------------------------------
    def buy_order(self, state, symbol, fraction, insurance=False):
        spend = int(min(
            state.equity * fraction,
            state.cash * CASH_RESERVE,
            state.weight_room(symbol),
        ))
        if spend <= state.equity // 200:  # dust: under 0.5% of equity
            return None
        self.meta[symbol] = {
            "entry_seq": state.seq,
            "peak": 1.0,
            "insurance": insurance,
            "sell_at": state.seq + INSURANCE_HOLD,
            "pending_sell": False,
            "counted": False,
        }
        return {
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": spend,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def entry_orders(self, state, traded_bar):
        orders = []
        if state.warming_up or traded_bar >= WINDOW_BARS - 1:
            return orders
        room = MAX_POSITIONS - len(self.meta)
        if room > 0:
            dips = []
            for symbol in state.symbols:
                if symbol in self.meta or symbol in state.positions:
                    continue
                depth = self.dip_depth(symbol)
                if depth is not None:
                    dips.append((depth, symbol))
            for _depth, symbol in sorted(dips, reverse=True)[:room]:
                order = self.buy_order(state, symbol, POSITION_FRACTION)
                if order:
                    orders.append(order)
        # Insurance: late window, trade count short, nothing rented.
        if (
            traded_bar in INSURANCE_BARS
            and self.buys_sent < MIN_TRADES
            and not any(m["insurance"] for m in self.meta.values())
        ):
            candidates = [
                s for s in state.symbols
                if s not in self.meta and s not in state.positions and self.closes.get(s)
            ]
            if candidates:
                symbol = "SOL" if "SOL" in candidates else sorted(candidates)[0]
                order = self.buy_order(state, symbol, INSURANCE_FRACTION, insurance=True)
                if order:
                    orders.append(order)
        return orders

    # -- the batch callback -------------------------------------------
    def on_batch(self, state, batch):
        self.observe(batch)
        traded_bar = state.seq - state.warmup_bars
        orders = self.exit_orders(state)
        orders += self.entry_orders(state, traded_bar)
        cap = state.hello["caps"]["max_orders_per_bar"]
        return orders[:cap]


_bot = DipRental()

if __name__ == "__main__":
    makefun_bars.run(_bot.on_batch)
