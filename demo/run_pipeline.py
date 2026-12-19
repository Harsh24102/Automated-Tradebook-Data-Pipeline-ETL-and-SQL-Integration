"""Run the tradebook pipeline end to end on the synthetic sample data.

    Extract  raw_tradebook.csv + bhavcopy.csv
    Clean    parse mixed date formats, trim text, standardise sides,
             drop exact duplicates, drop rows with no price
    Validate row counts and rules, written to a data-quality log
    Load     SQLite database (demo/output/tradebook.db) using sql/01_schema.sql
    Report   build the views in sql/02_reports.sql and export them to CSV

The production version loads SQL Server through pyodbc (see python_code/scripts);
SQLite is used here so anyone can run the demo with no database server.

Usage:
    python demo/generate_sample_data.py
    python demo/run_pipeline.py
"""

import sqlite3
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
DATA = HERE / "sample_data"
OUT = HERE / "output"
SQL = HERE / "sql"

TRADE_COLS = ["TradeDate", "TradeTime", "Server", "ManagerID", "UserID", "ClientID", "Exchange",
              "StrategyID", "SecurityType", "Symbol", "ExpiryDate", "OptionType", "StrikePrice",
              "Side", "Quantity", "Price"]
REPORTS = ["v_desk_daily", "v_trader_summary", "v_segment_summary", "v_anomalies", "v_daily_m2m"]


def parse_timestamps(s: pd.Series) -> pd.Series:
    """Servers export either YYYY-MM-DD HH:MM:SS or DD-MM-YYYY HH:MM:SS."""
    iso = pd.to_datetime(s, format="%Y-%m-%d %H:%M:%S", errors="coerce")
    dmy = pd.to_datetime(s, format="%d-%m-%Y %H:%M:%S", errors="coerce")
    return iso.fillna(dmy)


def clean_trades(raw: pd.DataFrame, log: list) -> pd.DataFrame:
    df = raw.copy()
    log.append(("Raw rows", len(df)))

    for col in ["Server", "ManagerID", "UserID", "ClientID", "Exchange", "SecurityType", "Symbol", "OptionType", "Side"]:
        df[col] = df[col].astype(str).str.strip().str.upper()

    ts = parse_timestamps(df["TradeTime"])
    log.append(("Unparseable timestamps dropped", int(ts.isna().sum())))
    df = df[ts.notna()].copy()
    ts = ts[ts.notna()]
    df["TradeDate"] = ts.dt.strftime("%Y-%m-%d")
    df["TradeTime"] = ts.dt.strftime("%H:%M:%S")
    df["ExpiryDate"] = pd.to_datetime(df["ExpiryDate"]).dt.strftime("%Y-%m-%d")

    before = len(df)
    df = df.drop_duplicates()
    log.append(("Duplicate rows removed", before - len(df)))

    missing = df["Price"].isna() | (df["Price"] <= 0)
    log.append(("Rows with missing/invalid price removed", int(missing.sum())))
    df = df[~missing]

    bad_side = ~df["Side"].isin(["BUY", "SELL"])
    log.append(("Rows with invalid side removed", int(bad_side.sum())))
    df = df[~bad_side]

    df["Quantity"] = df["Quantity"].astype(int)
    df["StrategyID"] = df["StrategyID"].astype(int)
    log.append(("Clean rows loaded", len(df)))
    return df[TRADE_COLS].sort_values(["TradeDate", "TradeTime"]).reset_index(drop=True)


def clean_bhavcopy(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    for col in ["Symbol", "SecurityType", "OptionType"]:
        df[col] = df[col].astype(str).str.strip().str.upper()
    for col in ["TradeDate", "ExpiryDate"]:
        df[col] = pd.to_datetime(df[col]).dt.strftime("%Y-%m-%d")
    return df.drop_duplicates()


def main():
    OUT.mkdir(exist_ok=True)
    log = []

    trades = clean_trades(pd.read_csv(DATA / "raw_tradebook.csv"), log)
    bhav = clean_bhavcopy(pd.read_csv(DATA / "bhavcopy.csv"))

    db_path = OUT / "tradebook.db"
    db_path.unlink(missing_ok=True)
    with sqlite3.connect(db_path) as con:
        con.executescript((SQL / "01_schema.sql").read_text())
        trades.to_sql("trades", con, if_exists="append", index=False)
        bhav.to_sql("bhavcopy", con, if_exists="append", index=False)
        con.executescript((SQL / "02_reports.sql").read_text())

        unmatched = con.execute("""
            SELECT COUNT(*) FROM trades t LEFT JOIN bhavcopy b
            USING (TradeDate, Symbol, SecurityType, ExpiryDate, OptionType, StrikePrice)
            WHERE b.ClosePrice IS NULL""").fetchone()[0]
        log.append(("Trades with no closing price (excluded from M2M)", unmatched))

        for view in REPORTS:
            pd.read_sql(f"SELECT * FROM {view}", con).to_csv(OUT / f"{view.removeprefix('v_')}.csv", index=False)
        anomalies = con.execute("SELECT COUNT(*) FROM v_anomalies").fetchone()[0]
        total_m2m = con.execute("SELECT SUM(M2M) FROM v_desk_daily").fetchone()[0]
    log.append(("Anomalies flagged", anomalies))

    pd.DataFrame(log, columns=["Check", "Rows"]).to_csv(OUT / "data_quality_log.csv", index=False)
    width = max(len(c) for c, _ in log)
    print("Data quality log")
    for check, n in log:
        print(f"  {check:<{width}}  {n:>9,}")
    print(f"\nDesk M2M P&L: {total_m2m:,.0f}")
    print(f"Database: {db_path}\nReports:  {OUT}/*.csv")


if __name__ == "__main__":
    main()
