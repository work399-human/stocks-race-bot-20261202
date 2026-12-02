"""Trend bot for make.fun stocks-race-24h-20261202-0400.

Trades NVDAX, QQQX, SPYX and TSLAX (tokenized US stocks) against USDC on
1-minute bars, long only, starting from 1,000 USDC of paper money.

Strategy (swept on the published dev window, see README):
  * 180-bar (3-hour) trend: compare each asset's latest close with its close
    180 bars earlier, in integer basis points.
  * Strong trend (>= +80 bps over 180 bars) on the two volatile assets
    (NVDAX, TSLAX): buy up to 50% of equity in that asset.
  * Moderate trend (>= +30 bps over 180 bars) on any asset: hold a small
    $10 probe position, so the bot keeps a live read on every asset and
    keeps trading when the big trends are quiet.
  * Trend broken (<= -50 bps over 180 bars): exit the whole position.
  * Hysteresis band between the exit and the probe entry: hold what we have.
  * Sizing moves only when the gap to target exceeds $5, so 1-minute noise
    does not churn the book. A full round trip costs about 42 bps in fee,
    slippage and impact, so every trade needs a move bigger than that.

All arithmetic is integer (raw price/quantity units from hello), no wall
clock, no randomness: two runs on the same bars give identical orders.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- strategy parameters (basis points unless noted) -----------------------
LOOKBACK_BARS = 180        # 3 hours of 1-minute bars
ENTRY_STRONG_BPS = 80      # 180-bar return that triggers a full-size buy
ENTRY_PROBE_BPS = 30       # 180-bar return that triggers a small probe buy
EXIT_BPS = -50             # 180-bar return that triggers a full exit
PROBE_USDC = 10            # small probe position size, in whole USDC
FULL_WEIGHT_BPS = 5000     # full-size target: 50% of equity (the cap)
MIN_STEP_QUOTE_UNITS = 5_000_000   # $5: ignore smaller target gaps
MAX_SLIPPAGE_BPS = 150     # fills sit ~12 bps from the close; 150 is slack
MIN_NOTIONAL_QUOTE_UNITS = 1_000_000  # $1, the harness minimum

# Assets that may take a full-size position (the volatile ones). The calm
# ETFs (QQQX, SPYX) only ever hold probe size: their 180-bar moves rarely
# clear the round-trip cost, so full size there loses money.
FULL_SIZE_ASSETS = ("NVDAX", "TSLAX")
# Fixed iteration order: deterministic whatever hello's dict order is.
ASSET_ORDER = ("NVDAX", "QQQX", "SPYX", "TSLAX")


class TrendBot:
    """Keeps each asset's close history and decides one reply's orders."""

    def __init__(self, state):
        self.hello = state.hello
        self.symbols = [s for s in ASSET_ORDER if s in state.symbols]
        # closes[s]: latest closes, oldest first, at most LOOKBACK_BARS + 1.
        self.closes = {s: [] for s in self.symbols}
        self.quote_scale = int(self.hello["capital"]["quote_scale"])

    def note_bars(self, state, batch):
        """Record this batch's bars (only symbols that actually sent one)."""
        seen = {bar["symbol"] for bar in batch["bars"]}
        for symbol in self.symbols:
            if symbol not in seen:
                continue
            close = state.close(symbol)
            if close is None:
                continue
            history = self.closes[symbol]
            history.append(close)
            if len(history) > LOOKBACK_BARS + 1:
                del history[0]

    def trend_bps_num(self, symbol):
        """Numerator/denominator of the 180-bar return in bps, or None.

        Returns (num, den) with return_bps = num / den, computed as
        (close - old) * 10000 / old, kept as a fraction so no float is used.
        """
        history = self.closes[symbol]
        if len(history) <= LOOKBACK_BARS:
            return None
        old = history[0]
        new = history[-1]
        return ((new - old) * 10000, old)

    def qty_for_value(self, symbol, quote_units, price):
        """Raw quantity of the symbol worth quote_units at price."""
        spec = self.hello["symbols"]
        scales = None
        for entry in spec:
            if entry["symbol"] == symbol:
                scales = entry
                break
        if scales is None:
            return 0
        qty_scale = int(scales["qty_scale"])
        price_scale = int(scales["price_scale"])
        return quote_units * 10 ** (qty_scale + price_scale) // (
            price * 10 ** self.quote_scale
        )

    def decide(self, state, batch):
        """Orders for this batch: one buy or sell per asset at most."""
        if state.warming_up:
            return []
        self.note_bars(state, batch)
        orders = []
        cash_left = state.cash
        equity = state.equity
        probe_units = PROBE_USDC * 10 ** self.quote_scale
        for symbol in self.symbols:
            trend = self.trend_bps_num(symbol)
            if trend is None:
                continue
            num, den = trend
            close = state.close(symbol)
            holding = state.positions.get(symbol)
            held_qty = holding.qty if holding is not None else 0
            held_value = state.value(symbol, held_qty, close)
            # Target position value in quote units.
            if num <= EXIT_BPS * den:
                target = 0
            elif symbol in FULL_SIZE_ASSETS and num >= ENTRY_STRONG_BPS * den:
                target = equity * FULL_WEIGHT_BPS // 10000
            elif num >= ENTRY_PROBE_BPS * den:
                # Top a flat asset up to probe size; never dump a large hold
                # just because the trend softened into the probe band.
                target = probe_units if probe_units > held_value else held_value
            else:
                # Hysteresis band: between exit and probe entry, hold.
                continue
            if target == 0 and held_qty > 0:
                orders.append(
                    {
                        "side": "sell",
                        "symbol": symbol,
                        "qty": held_qty,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
            elif target > held_value + MIN_STEP_QUOTE_UNITS:
                # Buy up to the target, bounded by cash and the weight cap.
                room = state.weight_room(symbol) - 0
                amount = target - held_value
                if amount > cash_left:
                    amount = cash_left
                if amount > room:
                    amount = room
                if amount >= MIN_NOTIONAL_QUOTE_UNITS:
                    orders.append(
                        {
                            "side": "buy",
                            "symbol": symbol,
                            "notional_quote_units": amount,
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
                    cash_left -= amount
            elif target < held_value - MIN_STEP_QUOTE_UNITS:
                # Trim back toward the target (e.g. a winner outgrew the
                # 50% weight cap as its price rose).
                sell_value = held_value - target
                qty = self.qty_for_value(symbol, sell_value, close)
                if qty > held_qty:
                    qty = held_qty
                if qty > 0 and (
                    qty == held_qty
                    or state.value(symbol, qty, close) >= MIN_NOTIONAL_QUOTE_UNITS
                ):
                    orders.append(
                        {
                            "side": "sell",
                            "symbol": symbol,
                            "qty": qty,
                            "max_slippage_bps": MAX_SLIPPAGE_BPS,
                        }
                    )
        return orders


_BOT = None


def on_hello(state):
    global _BOT
    _BOT = TrendBot(state)


def on_batch(state, batch):
    return _BOT.decide(state, batch)


makefun_bars.run(on_batch, on_hello=on_hello)
