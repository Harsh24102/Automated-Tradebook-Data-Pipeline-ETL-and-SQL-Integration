"""Generate a synthetic tradebook and closing-price file for the demo pipeline.

Everything here is made up: trader IDs, client IDs, prices and volumes are random.
No real trading or client data is used.

The raw tradebook is deliberately messy, the way real exports arrive:
mixed date formats, stray spaces, lower-case sides, duplicate rows,
missing prices and a few out-of-hours or off-market trades.

Usage:
    python demo/generate_sample_data.py                 # 20,000 trades (committed sample)
    python demo/generate_sample_data.py --rows 1000000  # stress test
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

OUT_DIR = Path(__file__).parent / "sample_data"

# Instrument universe: symbol, exchange, security type, base price, tick, lot size, strike step
INSTRUMENTS = [
    ("NIFTY", "NSE", "OPTIDX", 22500, 0.05, 50, 50),
    ("BANKNIFTY", "NSE", "OPTIDX", 48000, 0.05, 15, 100),
    ("NIFTY", "NSE", "FUTIDX", 22500, 0.05, 50, None),
    ("SENSEX", "BSE", "OPTIDX", 74000, 0.05, 10, 100),
    ("CRUDEOIL", "MCX", "FUTCOM", 6800, 1.0, 100, None),
    ("GOLD", "MCX", "FUTCOM", 71000, 1.0, 1, None),
]

TRADERS = [f"TRD{n:03d}" for n in range(1, 13)]
MANAGERS = {t: f"MGR{(i % 3) + 1:02d}" for i, t in enumerate(TRADERS)}
SERVERS = ["SRV-A", "SRV-B", "SRV-C"]
STRATEGIES = [101, 102, 115, 120, 138]


def trading_days(start="2025-01-01", months=3):
    days = pd.bdate_range(start, periods=months * 21)
    return days


def underlying_paths(days, rng):
    """One random-walk close price per instrument per day."""
    closes = {}
    for sym, exch, stype, base, *_ in INSTRUMENTS:
        key = (sym, stype)
        if key in closes:
            continue
        rets = rng.normal(0.0003, 0.011, len(days))
        closes[key] = base * np.exp(np.cumsum(rets))
    return closes


def option_premium(spot, strike, opt_type, days_to_expiry):
    """Crude premium: intrinsic value + time value. Good enough for demo P&L."""
    intrinsic = max(spot - strike, 0) if opt_type == "CE" else max(strike - spot, 0)
    time_value = spot * 0.004 * np.sqrt(max(days_to_expiry, 1))
    return round(intrinsic + time_value, 2)


def build(rows, seed):
    rng = np.random.default_rng(seed)
    days = trading_days()
    paths = underlying_paths(days, rng)

    # Each trader has a skill bias so the dashboard shows winners and losers
    skill = {t: rng.normal(0.0004, 0.0012) for t in TRADERS}

    recs, closes = [], []
    per_day = max(rows // len(days), 1)
    for di, day in enumerate(days):
        expiry = (day + pd.offsets.Week(weekday=3)).normalize()  # next Thursday
        dte = (expiry - day).days
        for _ in range(per_day):
            sym, exch, stype, _, tick, lot, step = INSTRUMENTS[rng.integers(len(INSTRUMENTS))]
            spot = paths[(sym, stype)][di]
            trader = TRADERS[rng.integers(len(TRADERS))]
            side = rng.choice(["BUY", "SELL"])
            if stype == "OPTIDX":
                opt = rng.choice(["CE", "PE"])
                strike = round(spot / step) * step + step * rng.integers(-4, 5)
                fair = option_premium(spot, strike, opt, dte)
            else:
                opt, strike, fair = "XX", 0.0, spot
            # Trader edge: buy a bit cheaper / sell a bit dearer than fair (or worse)
            edge = skill[trader] * (1 if side == "BUY" else -1)
            price = max(round(fair * (1 - edge + rng.normal(0, 0.003)) / tick) * tick, tick)
            ts = day + pd.Timedelta(hours=9, minutes=15) + pd.Timedelta(seconds=int(rng.integers(0, 6 * 3600 + 15 * 60)))
            recs.append({
                "TradeTime": ts,
                "Server": SERVERS[rng.integers(len(SERVERS))],
                "ManagerID": MANAGERS[trader],
                "UserID": trader,
                "ClientID": f"CL{rng.integers(1, 40):04d}",
                "Exchange": exch,
                "StrategyID": int(rng.choice(STRATEGIES)),
                "SecurityType": stype,
                "Symbol": sym,
                "ExpiryDate": expiry.date(),
                "OptionType": opt,
                "StrikePrice": float(strike),
                "Side": side,
                "Quantity": int(lot * rng.integers(1, 21)),
                "Price": float(price),
            })
    trades = pd.DataFrame(recs)

    trades["TradeDate"] = trades["TradeTime"].dt.normalize()
    # Day-end closing prices ("bhavcopy") for every contract traded that day
    day_idx = {d: i for i, d in enumerate(days)}
    contracts = trades[["TradeDate", "Symbol", "SecurityType", "ExpiryDate", "OptionType", "StrikePrice"]].drop_duplicates()
    for r in contracts.itertuples(index=False):
        spot = paths[(r.Symbol, r.SecurityType)][day_idx[r.TradeDate]]
        if r.SecurityType == "OPTIDX":
            close = option_premium(spot, r.StrikePrice, r.OptionType, (pd.Timestamp(r.ExpiryDate) - r.TradeDate).days)
        else:
            close = round(spot, 2)
        closes.append({**r._asdict(), "ClosePrice": close})
    bhav = pd.DataFrame(closes)
    trades = trades.drop(columns="TradeDate")

    trades = make_messy(trades, rng)
    bhav["TradeDate"] = bhav["TradeDate"].dt.date
    return trades, bhav


def make_messy(df, rng):
    """Inject the problems the cleaning step has to handle."""
    df = df.copy()
    n = len(df)
    pick = lambda frac: rng.choice(n, size=max(int(n * frac), 1), replace=False)

    # Out-of-hours trades (after the 15:30 close)
    idx = pick(0.001)
    df.loc[idx, "TradeTime"] = df.loc[idx, "TradeTime"].dt.normalize() + pd.Timedelta(hours=17, minutes=45)

    # Mixed timestamp formats, as different servers export them
    df["TradeTime"] = df["TradeTime"].dt.strftime("%Y-%m-%d %H:%M:%S")
    idx = pick(0.3)
    df.loc[idx, "TradeTime"] = pd.to_datetime(df.loc[idx, "TradeTime"]).dt.strftime("%d-%m-%Y %H:%M:%S")

    # Lower-case / padded text
    idx = pick(0.1)
    df.loc[idx, "Side"] = df.loc[idx, "Side"].str.lower()
    idx = pick(0.05)
    df.loc[idx, "Symbol"] = " " + df.loc[idx, "Symbol"] + " "

    # Missing prices
    df.loc[pick(0.005), "Price"] = np.nan

    # Fat-finger option prices (anomalies the checks should catch)
    opts = np.flatnonzero(df["SecurityType"].to_numpy() == "OPTIDX")
    idx = rng.choice(opts, size=max(int(n * 0.002), 1), replace=False)
    df.loc[idx, "Price"] = (df.loc[idx, "Price"] * rng.choice([0.5, 1.8], size=len(idx))).round(2)

    # Duplicate rows (same trade exported twice)
    dupes = df.iloc[pick(0.02)]
    df = pd.concat([df, dupes]).sample(frac=1, random_state=int(rng.integers(1e9))).reset_index(drop=True)
    return df


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    OUT_DIR.mkdir(exist_ok=True)
    trades, bhav = build(args.rows, args.seed)
    trades.to_csv(OUT_DIR / "raw_tradebook.csv", index=False)
    bhav.to_csv(OUT_DIR / "bhavcopy.csv", index=False)
    print(f"Wrote {len(trades):,} raw trades and {len(bhav):,} closing prices to {OUT_DIR}")


if __name__ == "__main__":
    main()
