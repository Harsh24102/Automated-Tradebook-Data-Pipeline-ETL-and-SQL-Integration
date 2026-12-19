"""Render a dashboard preview (docs/dashboard.png) from the demo pipeline's reports.

It shows the same pages as the Power BI report (desk P&L, trader scorecard,
segment split, anomaly checks), drawn with matplotlib so it can be rebuilt
from code. All figures come from synthetic sample data.

Usage:
    python demo/run_pipeline.py
    python demo/make_dashboard.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).parent
OUT = HERE / "output"
DOCS = HERE.parent / "docs"

INK, INK_2, GRID, SURFACE, PANEL = "#191919", "#666666", "#e6e6e6", "#f5f5f3", "#ffffff"
PROFIT, LOSS, SERIES = "#257de0", "#f47230", "#257de0"


def crore(x, _=None, dp=1):
    return f"{'-' if x < 0 else ''}₹{abs(x) / 1e7:,.{dp}f} Cr"


def crore_axis(x, _=None):
    return crore(x, dp=0)


def lakh(x, _=None):
    return f"{'-' if x < 0 else ''}₹{abs(x) / 1e5:,.0f} L"


def style(ax, title):
    ax.set_facecolor(PANEL)
    ax.set_title(title, loc="left", fontsize=12, color=INK, fontweight="bold", pad=10)
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def kpi(fig, rect, label, value, note=""):
    ax = fig.add_axes(rect)
    ax.set_facecolor(PANEL)
    ax.set_xticks([]), ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.text(0.06, 0.68, label, fontsize=10, color=INK_2, transform=ax.transAxes)
    ax.text(0.06, 0.25, value, fontsize=22, color=INK, fontweight="bold", transform=ax.transAxes)
    if note:
        ax.text(0.94, 0.27, note, fontsize=9, color=INK_2, ha="right", transform=ax.transAxes)


def main():
    daily = pd.read_csv(OUT / "desk_daily.csv", parse_dates=["TradeDate"])
    traders = pd.read_csv(OUT / "trader_summary.csv").sort_values("M2M")
    segments = pd.read_csv(OUT / "segment_summary.csv")
    anomalies = pd.read_csv(OUT / "anomalies.csv")
    dq = pd.read_csv(OUT / "data_quality_log.csv").set_index("Check")["Rows"]

    fig = plt.figure(figsize=(16, 9), dpi=110, facecolor=SURFACE)
    fig.text(0.03, 0.955, "Trading Desk Performance", fontsize=20, fontweight="bold", color=INK)
    fig.text(0.03, 0.925,
             f"{daily.TradeDate.min():%d %b %Y} – {daily.TradeDate.max():%d %b %Y}  ·  "
             "SQL views → dashboard  ·  SYNTHETIC SAMPLE DATA (no real trades or clients)",
             fontsize=10, color=INK_2)

    # KPI row
    total = daily.M2M.sum()
    win_days = (daily.M2M > 0).mean()
    kpi(fig, [0.03, 0.78, 0.22, 0.11], "Net M2M P&L", lakh(total), f"{win_days:.0%} green days")
    kpi(fig, [0.27, 0.78, 0.22, 0.11], "Turnover", crore(daily.Turnover.sum()))
    kpi(fig, [0.51, 0.78, 0.22, 0.11], "Trades loaded", f"{int(dq['Clean rows loaded']):,}",
        f"{int(dq['Duplicate rows removed']):,} duplicates removed")
    kpi(fig, [0.75, 0.78, 0.22, 0.11], "Anomalies flagged", f"{len(anomalies):,}", "for compliance review")

    # Cumulative desk P&L
    ax = fig.add_axes([0.05, 0.40, 0.42, 0.31])
    style(ax, "Cumulative desk P&L")
    cum = daily.set_index("TradeDate").M2M.cumsum()
    ax.plot(cum.index, cum.values, color=SERIES, linewidth=2)
    ax.axhline(0, color=INK_2, linewidth=0.8)
    ax.yaxis.set_major_formatter(FuncFormatter(lakh))
    ax.annotate(lakh(cum.iloc[-1]), (cum.index[-1], cum.iloc[-1]), xytext=(-4, 8),
                textcoords="offset points", ha="right", fontsize=9, color=INK)
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))

    # P&L by trader
    ax = fig.add_axes([0.57, 0.40, 0.40, 0.31])
    style(ax, "M2M P&L by trader")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    colors = [PROFIT if v >= 0 else LOSS for v in traders.M2M]
    ax.barh(traders.UserID, traders.M2M, color=colors, height=0.62)
    ax.axvline(0, color=INK_2, linewidth=0.8)
    ax.xaxis.set_major_formatter(FuncFormatter(lakh))
    for y, (v, w) in enumerate(zip(traders.M2M, traders.WinRate)):
        ax.text(v + (1 if v >= 0 else -1) * abs(traders.M2M).max() * 0.02, y, f"{lakh(v)} · {w:.0%} win",
                va="center", ha="left" if v >= 0 else "right", fontsize=8, color=INK)
    lim = abs(traders.M2M).max() * 1.55
    ax.set_xlim(-lim, lim)
    ax.text(0.99, -0.12, "Blue = profit, orange = loss", transform=ax.transAxes, ha="right", fontsize=8, color=INK_2)

    # Turnover by segment
    ax = fig.add_axes([0.13, 0.07, 0.34, 0.24])
    style(ax, "Turnover by instrument")
    seg = segments.assign(Label=segments.Exchange + " " + segments.Symbol + " " + segments.SecurityType.str[:3]) \
        .groupby("Label").Turnover.sum().sort_values()
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.barh(seg.index, seg.values, color=SERIES, height=0.6)
    ax.xaxis.set_major_formatter(FuncFormatter(crore_axis))
    for y, v in enumerate(seg.values):
        ax.text(v, y, f"  {crore(v)}", va="center", fontsize=8, color=INK)
    ax.set_xlim(0, seg.max() * 1.25)

    # Anomaly table
    ax = fig.add_axes([0.57, 0.07, 0.40, 0.24])
    style(ax, "Latest anomalies")
    ax.axis("off")
    top = anomalies.sort_values(["TradeDate", "TradeTime"], ascending=False).head(6)
    rows = [[r.TradeDate, r.UserID, f"{r.Symbol} {'FUT' if r.OptionType == 'XX' else r.OptionType}", r.Side, f"{r.Price:,.2f}",
             f"{r.PctFromClose:+.0f}%" if abs(r.PctFromClose) > 30 else r.TradeTime, r.Reason]
            for r in top.itertuples()]
    tbl = ax.table(cellText=rows, colLabels=["Date", "Trader", "Contract", "Side", "Price", "Detail", "Reason"],
                   loc="upper left", cellLoc="left", colLoc="left", bbox=[0, 0, 1, 0.95], colWidths=[0.15, 0.10, 0.18, 0.08, 0.11, 0.13, 0.25])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(8)
    for (r, _), cell in tbl.get_celld().items():
        cell.set_edgecolor(GRID)
        cell.set_text_props(color=INK, fontweight="bold" if r == 0 else "normal")
        cell.set_facecolor(SURFACE if r == 0 else PANEL)

    DOCS.mkdir(exist_ok=True)
    fig.savefig(DOCS / "dashboard.png", facecolor=SURFACE)
    print(f"Saved {DOCS / 'dashboard.png'}")


if __name__ == "__main__":
    main()
