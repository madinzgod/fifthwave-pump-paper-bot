"""FifthWave: a deterministic paper-trading bot for the pump.fun 6h replay.

Paper money only; no real funds. Strategy: wait for broad, real demand
(many distinct buyers, buy-heavy flow, meaningful SOL already in the
curve, price up but not vertical and still near its peak), take a
cap-limited ticket, then exit on take-profit, stop-loss, a trailing
give-back, a stall, or a time stop. Small filler round trips late in
the window keep the >=20-coin guardrail satisfied, and everything is
flattened before the window ends. Fully deterministic: no clock, no
randomness, sorted iteration everywhere.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL
WINDOW_SLOTS = 54_000          # 6 hours at ~400ms per slot
FLUSH_AT = 52_000              # flatten everything this far into the window
FILLER_FROM = 10_000           # start guardrail filler round trips here
TARGET_MINTS = 24              # guardrail needs 20; keep a real buffer
FILLER_LAMPORTS = SOL // 40    # 0.025 SOL, above the 0.01 round-trip floor
MAX_TICKET = SOL // 2          # 0.5 SOL ceiling per main entry
MIN_REAL = 5 * SOL             # real SOL reserves required for a main entry
MIN_BUYERS = 10
MIN_BUY_SHARE = 0.72
MIN_RISE, MAX_RISE = 1.4, 3.5
MIN_PEAK_FRAC = 0.78
MIN_AGE, MAX_AGE = 240, 5_400  # slots since creation
TAKE_PROFIT = 1.70
STOP_LOSS = 0.72
TRAIL_ARM, TRAIL_GIVEBACK = 1.40, 0.75
STALL_SLOTS, STALL_MAX = 3_000, 1.05
TIME_STOP = 9_000
FILLER_HOLD = 600
SLIPPAGE_BPS = 3_000

first_slot = None
coins = {}        # mint -> demand stats
entries = {}      # mint -> {"slot": int, "peak_ratio": float, "filler": bool}
traded = set()    # mints we have bought at least the round-trip floor on
closed = set()    # mints whose position we have fully exited


def price(curve):
    if curve.virtual_token_reserves <= 0:
        return 0.0
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def track(state, batch):
    for e in batch["events"]:
        mint = e["mint"]
        c = coins.get(mint)
        if c is None:
            curve = state.curves.get(mint)
            c = coins[mint] = {
                "born": curve.created_slot if curve and curve.created_slot else batch["slot"],
                "first_price": price(curve) if curve else 0.0,
                "peak_price": 0.0,
                "buyers": set(),
                "buy_vol": 0,
                "sell_vol": 0,
            }
        curve = state.curves.get(mint)
        if curve is not None:
            p = price(curve)
            if p > 0:
                if c["first_price"] <= 0:
                    c["first_price"] = p
                c["peak_price"] = max(c["peak_price"], p)
        if e["event"] == "TradeEvent":
            amount = int(e.get("sol_amount") or 0)
            if e.get("is_buy"):
                c["buy_vol"] += amount
                if e.get("user"):
                    c["buyers"].add(e["user"])
            else:
                c["sell_vol"] += amount


def exit_orders(state, elapsed, budget):
    orders = []
    for mint in sorted(state.positions):
        holding = state.positions[mint]
        curve = state.curves.get(mint)
        if curve is None or holding.token_amount <= 0 or holding.cost_lamports <= 0:
            continue
        ratio = price(curve) * holding.token_amount / holding.cost_lamports
        ent = entries.setdefault(mint, {"slot": state.slot, "peak_ratio": ratio, "filler": False})
        ent["peak_ratio"] = max(ent["peak_ratio"], ratio)
        held = state.slot - ent["slot"]
        if ent["filler"]:
            leave = held >= FILLER_HOLD or ratio >= 1.20 or ratio <= 0.80
        else:
            leave = (
                ratio >= TAKE_PROFIT
                or ratio <= STOP_LOSS
                or (ent["peak_ratio"] >= TRAIL_ARM and ratio <= ent["peak_ratio"] * TRAIL_GIVEBACK)
                or (held >= STALL_SLOTS and ratio < STALL_MAX)
                or held >= TIME_STOP
            )
        if elapsed >= FLUSH_AT:
            leave = True
        if leave and len(orders) < budget:
            orders.append({"side": "sell", "mint": mint,
                           "token_amount": holding.token_amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            closed.add(mint)
    return orders


def entry_orders(state, elapsed, budget, slots_free, free):
    orders = []
    tx = state.tx_fee_lamports()
    need_filler = elapsed >= FILLER_FROM and len(traded) < TARGET_MINTS
    ranked = []
    for mint in sorted(coins):
        if mint in traded or mint in state.positions:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        c = coins[mint]
        p = price(curve)
        if p <= 0 or c["first_price"] <= 0 or c["peak_price"] <= 0:
            continue
        age = state.slot - c["born"]
        total_vol = c["buy_vol"] + c["sell_vol"]
        buy_share = c["buy_vol"] / total_vol if total_vol else 0.0
        rise = p / c["first_price"]
        main_ok = (
            MIN_AGE <= age <= MAX_AGE
            and len(c["buyers"]) >= MIN_BUYERS
            and buy_share >= MIN_BUY_SHARE
            and curve.real_quote_reserves >= MIN_REAL
            and MIN_RISE <= rise <= MAX_RISE
            and p >= MIN_PEAK_FRAC * c["peak_price"]
        )
        filler_ok = (
            need_filler
            and curve.real_quote_reserves >= SOL  # cap then clears the 0.01 floor
            and age >= 60
            and buy_share >= 0.50
        )
        urgent = elapsed >= 30_000 and len(traded) < 20
        if main_ok and not urgent:
            ranked.append((0, -len(c["buyers"]), mint, False))
        elif filler_ok or (urgent and curve.real_quote_reserves >= SOL and age >= 30):
            ranked.append((0 if urgent else 1, -curve.real_quote_reserves, mint, True))
        elif main_ok:
            ranked.append((1, -len(c["buyers"]), mint, False))
    ranked.sort()
    for _, _, mint, is_filler in ranked:
        if len(orders) >= budget or slots_free <= 0 or elapsed >= FLUSH_AT:
            break
        cap = state.max_buy_lamports(mint)
        amount = FILLER_LAMPORTS if is_filler else min(cap, MAX_TICKET)
        amount = min(amount, cap)
        if amount < SOL // 100 or free < amount + tx:
            continue
        orders.append({"side": "buy", "mint": mint, "quote_lamports": amount,
                       "max_slippage_bps": SLIPPAGE_BPS})
        entries[mint] = {"slot": state.slot, "peak_ratio": 1.0, "filler": is_filler}
        traded.add(mint)
        free -= amount + tx
        slots_free -= 1
    return orders


def on_batch(state, batch):
    global first_slot
    if first_slot is None:
        first_slot = batch["slot"]
    elapsed = batch["slot"] - first_slot
    track(state, batch)
    caps = state.hello["caps"]
    budget = caps["max_orders_per_batch"]
    orders = exit_orders(state, elapsed, budget)
    slots_free = caps["max_open_positions"] - state.committed_position_count() + len(orders)
    orders += entry_orders(state, elapsed, budget - len(orders),
                           slots_free, state.free_cash_lamports())
    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
