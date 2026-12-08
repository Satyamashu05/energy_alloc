"""Every chart in the report and the deck, drawn from the CSV / JSON outputs."""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from .config import CACHE, OUT, PROCESSED, TEST, Params

FIG = OUT / "figures"
INK, INK2, MUTED, GRID, SURF = "#0b0b0b", "#52514e", "#898781", "#e6e5e0", "#fcfcfb"
BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
BEFORE, AFTER = "#a5a49d", BLUE
CRIT = "#b42318"

plt.rcParams.update({
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF,
    "font.family": "DejaVu Sans", "font.size": 12, "text.color": INK,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "legend.frameon": False, "lines.linewidth": 2,
})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=170)
    plt.close(fig)


def target(ax, value, label, vertical=False, side="left"):
    line = ax.axvline if vertical else ax.axhline
    line(value, color=INK, lw=1.2, ls=(0, (4, 3)), zorder=4)
    if vertical:
        ax.annotate(label, (value, 1), xycoords=("data", "axes fraction"), xytext=(4, -4),
                    textcoords="offset points", va="top", fontsize=10, color=INK2)
    else:
        ax.annotate(label, (0.0 if side == "left" else 1.0, value),
                    xycoords=("axes fraction", "data"), xytext=(4 if side == "left" else -4, 4),
                    textcoords="offset points", ha=side, fontsize=10, color=INK2,
                    bbox=dict(fc=SURF, ec="none", pad=1), zorder=5)


def headline():
    t = pd.read_csv(OUT / "ladder.csv")
    b, a = t.iloc[0], t.iloc[5]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2))
    for ax, key, title, goal, top in zip(
            axes, ("reliability", "losses", "min_margin"),
            ("Service reliability (%)", "Storage & conversion losses (%)",
             "EBITDA, weakest cluster (%)"),
            (89.7, 8.0, 12.0), (109, 12.5, 18)):
        bars = ax.bar(["Status quo", "AI system"], [b[key], a[key]], width=.5, color=[BEFORE, AFTER])
        ax.bar_label(bars, fmt="%.1f", padding=4, fontsize=15, fontweight="bold", color=INK)
        ax.axhline(goal, color=INK, lw=1.2, ls=(0, (4, 3)))
        ax.text(.5, goal, f"target {goal:g}", ha="center", va="center", fontsize=9.5, color=INK2,
                bbox=dict(fc=SURF, ec="none", pad=1))
        ax.set_title(title)
        ax.set_ylim(0, top)
        ax.grid(axis="x", visible=False)
    save(fig, "01_headline")


def architecture():
    fig, ax = plt.subplots(figsize=(13, 6.6))
    ax.set(xlim=(0, 13), ylim=(0, 6.6))
    ax.axis("off")
    ax.grid(False)

    def box(x, y, w, h, title, body, fc="#f3f2ee", ec=GRID):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc=fc, ec=ec, lw=1.5))
        ax.text(x + .16, y + h - .2, title, fontsize=12.5, fontweight="bold", va="top")
        ax.text(x + .16, y + h - .58, body, fontsize=10.2, va="top", color=INK2, linespacing=1.5)

    def arrow(a, b):
        ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>", color=MUTED, lw=1.6,
                                             shrinkA=2, shrinkB=2))

    tint = dict(fc="#e3eefb", ec=BLUE)
    box(.1, 3.9, 2.8, 2.5, "Data", "Weather: temperature,\nrain, irradiance, wind\n"
        "Charging & swap logs\nIEX 15-minute prices\nRE generation\nBattery SoC / health")
    box(3.4, 3.9, 2.8, 2.5, "1  Forecast", "LightGBM quantiles\nP10 / P50 / P90 for load,\n"
        "swaps, solar, wind, price\nConformal calibration\nRefit each quarter", **tint)
    box(6.7, 3.9, 2.9, 2.5, "2  Plan at 10:00, D-1", "Stochastic LP, 3 scenarios\nDAM volume by hour\n"
        "RE pooling across metros\nHourly price (within 20%)\nBattery & pack targets", **tint)
    box(10.1, 3.9, 2.8, 2.5, "3  Bid & publish", "IEX bids: 96 blocks,\ntwo price-quantity steps\n"
        "Tariffs to app & fleets\nInter-state schedules\nTrader sign-off", **tint)
    box(10.1, .3, 2.8, 2.7, "4  Operate hourly", "One MPC per metro\nNowcast demand & RE\n"
        "DC vs. pack-charging split\nBattery charge/discharge\nModule sleep and wake", **tint)
    box(6.7, .3, 2.9, 2.7, "Hard guardrails", "5% reserve: power & packs\nGrid connection limit\n"
        "DISCOM contract demand\nSoC and C-rate limits\n20% price band\nFallback rules on failure")
    box(3.4, .3, 2.8, 2.7, "5  Settle & learn", "INR P&L by metro\nReliability, losses, wear\n"
        "Drift and coverage alarms\nQuarterly pack rebalancing")
    box(.1, .3, 2.8, 2.7, "Hub edge layer", "Charger controllers (OCPP)\nBattery management\n"
        "Swap-station lockers\nMeters\nRuns safely if link is lost")
    for a, b in (((2.92, 5.15), (3.38, 5.15)), ((6.22, 5.15), (6.68, 5.15)),
                 ((9.62, 5.15), (10.08, 5.15)), ((11.5, 3.88), (11.5, 3.02)),
                 ((10.08, 1.65), (9.62, 1.65)), ((6.68, 1.65), (6.22, 1.65)),
                 ((3.38, 1.65), (2.92, 1.65)), ((1.5, 3.02), (1.5, 3.88))):
        arrow(a, b)
    save(fig, "02_architecture")


def ladder():
    t = pd.read_csv(OUT / "ladder.csv")
    names = ["Status quo", "+ ML forecasts", "+ Bid redesign", "+ Storage MPC",
             "+ Balancing", "+ Pricing (full)", "Perfect foresight"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 5), sharey=True)
    colors = [BEFORE] + ["#9ec5f4"] * 4 + [BLUE, SURF]
    for ax, key, title, goal, top in zip(axes, ("reliability", "losses", "min_margin"),
                                         ("Reliability (%)", "Losses (%)", "Weakest-cluster EBITDA (%)"),
                                         (89.7, 8, 12), (100, 11.5, 19)):
        ax.barh(names, t[key], height=.6, color=colors, edgecolor=[SURF] * 6 + [MUTED], linewidth=1)
        for i, v in enumerate(t[key]):  # values sit in their own column, clear of the target line
            ax.text(top * .015, i, f"{v:.1f}", ha="left", va="center", fontsize=11.5,
                    fontweight="bold", color="white" if i == 5 else INK)
        ax.axvline(goal, color=INK, lw=1.2, ls=(0, (4, 3)))
        ax.set_title(f"{title}\n", loc="left")
        ax.text(goal, 1.01, f"target {goal:g}", transform=ax.get_xaxis_transform(), ha="center",
                fontsize=9.5, color=INK2)
        ax.set_xlim(0, top)
        ax.grid(axis="y", visible=False)
    axes[0].invert_yaxis()
    save(fig, "03_ladder")


def clusters():
    t = pd.read_csv(OUT / "clusters.csv")
    short = ["Delhi", "Mumbai", "Bengaluru", "Hyderabad", "Chennai"]
    x = np.arange(5)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.7))
    for ax, key, title, goal, top in zip(axes, ("reliability", "losses", "margin"),
                                         ("Reliability (%)", "Losses (%)", "EBITDA margin (%)"),
                                         (89.7, 8, 12), (115, 13, 30)):
        for off, when, col, lab in ((-.2, "before", BEFORE, "Status quo"), (.2, "after", AFTER, "AI system")):
            b = ax.bar(x + off, t[f"{key}_{when}"], .36, color=col, label=lab)
            ax.bar_label(b, fmt="%.0f" if key == "reliability" else "%.1f", fontsize=8.5, padding=2, color=INK)
        ax.axhline(goal, color=INK, lw=1.2, ls=(0, (4, 3)), label=f"Target {goal:g}")
        ax.set_xticks(x, short, rotation=28, ha="right")
        ax.set_ylim(0, top)
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
        ax.legend(loc="upper right", fontsize=8.5, ncols=3, columnspacing=.8, handlelength=1.4)
    save(fig, "04_clusters")


def losses():
    r = json.loads((OUT / "ladder.json").read_text())
    names = list(r[0]["losses"])
    val = lambda i, k: 100 * sum(r[i]["losses"][k]) / sum(r[i]["intake"])
    y = np.arange(len(names))
    fig, ax = plt.subplots(figsize=(12, 5.2))
    for off, i, col, lab in ((-.19, 0, BEFORE, "Status quo"), (.19, 5, AFTER, "AI system")):
        b = ax.barh(y + off, [val(i, k) for k in names], .35, color=col, label=lab)
        ax.bar_label(b, fmt="%.2f", padding=3, fontsize=10, color=INK)
    ax.set_yticks(y, names)
    ax.invert_yaxis()
    ax.set_xlim(0, 4.2)
    ax.set_title("Where energy is lost (% of energy taken in)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    save(fig, "05_losses")


def pnl():
    r = json.loads((OUT / "ladder.json").read_text())
    b, a = r[0], r[5]
    items = [("Status quo", sum(b["ebitda"])), ("Revenue", sum(a["revenue"]) - sum(b["revenue"]))]
    short = {"Renewable PPA": "RE & pooling", "IEX DAM": "IEX", "DISCOM energy": "DISCOM",
             "Revenue share": "Site share", "Battery wear": "Battery wear", "AI platform": "AI platform"}
    for k, lab in short.items():
        items.append((lab, sum(b["cost"][k]) - sum(a["cost"][k])))
    shown = sum(v for _, v in items)
    items += [("Other", sum(a["ebitda"]) - shown), ("AI system", sum(a["ebitda"]))]
    fig, ax = plt.subplots(figsize=(12, 5.2))
    level = 0
    for i, (name, v) in enumerate(items):
        end = i in (0, len(items) - 1)
        bottom = 0 if end else (level if v >= 0 else level + v)
        col = (BEFORE if i == 0 else BLUE) if end else ("#9ec5f4" if v >= 0 else "#f2b59c")
        ax.bar(i, abs(v), .62, bottom=bottom, color=col)
        ax.text(i, bottom + abs(v) + 14, f"{v:,.0f}" if end else f"{v:+,.0f}", ha="center", fontsize=11)
        level = v if end else level + v
    ax.set_xticks(range(len(items)), [n for n, _ in items], rotation=20, ha="right")
    ax.set_title("EBITDA bridge, FY26 replay (INR crore per year)")
    ax.margins(y=.1)
    ax.grid(axis="x", visible=False)
    save(fig, "06_ebitda_bridge")


def day_replay():
    b, a = np.load(CACHE / "hourly_base.npz"), np.load(CACHE / "hourly_full.npz")
    dates = pd.date_range(*TEST, inclusive="left")
    d, h = dates.get_loc(pd.Timestamp("2026-03-16")), np.arange(24)
    fig, axes = plt.subplots(2, 2, figsize=(13, 7.6), sharex=True)
    ax = axes[0, 0]
    ax.plot(h, b["demand"][d].sum((0, 2)), color=INK2, ls="--", label="Customer demand")
    ax.plot(h, (b["dc"] + b["sw"])[d].sum(1), color=BEFORE, label="Delivered, status quo")
    ax.plot(h, (a["dc"] + a["sw"])[d].sum(1), color=BLUE, label="Delivered, AI")
    ax.set_title("Energy delivered (MW)")
    ax.legend(fontsize=9.5)
    ax = axes[0, 1]
    p = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    ax.plot(h, p[(p.cluster == 0) & (p.ts.dt.normalize() == dates[d])].price, color=ORANGE)
    ax.set_title("IEX day-ahead price, real (INR/kWh)")
    ax.set_ylim(0, 11)
    ax = axes[1, 0]
    for data, col, lab in ((b, BEFORE, "Status quo"), (a, BLUE, "AI")):
        ax.plot(h, data["b"][d].sum(1), color=col, label=lab)
    ax.set_title("Charged swap-pack inventory (MWh)")
    ax.legend(fontsize=9.5)
    ax = axes[1, 1]
    for c, col, lab in ((0, BLUE, "Delhi"), (2, ORANGE, "Bengaluru"), (4, AQUA, "Chennai")):
        ax.step(h, 100 * a["delta"][d, 0, :, c], where="mid", color=col, label=lab)
    ax.axhline(0, color=MUTED, lw=1)
    ax.set_title("AI DC tariff against reference (%)")
    ax.legend(fontsize=9.5)
    for ax in axes[1]:
        ax.set_xlabel("Hour of day")
        ax.set_xticks(range(0, 24, 3))
    fig.suptitle("Replay of Monday 16 March 2026, all five metros", x=.01, ha="left", color=INK2)
    save(fig, "07_day_replay")


def forecasts():
    t = pd.read_csv(OUT / "forecast_scorecard.csv")
    t = t[t.period == "FY26 test"]
    names = ["DC load", "Swap load", "Solar", "Wind", "IEX price"]
    keys, models = ["dc", "swap", "solar", "wind", "price"], ["Status quo", "Ridge", "LightGBM + CQR"]
    x = np.arange(5)
    fig, ax = plt.subplots(figsize=(12, 4.9))
    for off, m, col in zip((-.27, 0, .27), models, (BEFORE, "#9ec5f4", BLUE)):
        b = ax.bar(x + off, [t[(t.target == k) & (t.model == m)].wape.iloc[0] for k in keys], .25,
                   color=col, label=m)
        ax.bar_label(b, fmt="%.1f", fontsize=9.5, padding=2, color=INK)
    ax.set_xticks(x, names)
    ax.set_title("Day-ahead forecast error on FY26 (WAPE, %; lower is better)")
    ax.legend(loc="upper left")
    ax.margins(y=.12)
    ax.grid(axis="x", visible=False)
    save(fig, "08_forecasts")


def variance():
    df = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    df = df[df.ts >= TEST[0]]
    s = df.groupby("ts")[["dc", "swap", "solar", "wind", "temp"]].sum().astype(float)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    d = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    d = d[(d.cluster == 0) & d.ts.dt.hour.between(13, 15) & (d.ts.dt.day_of_week < 5)]
    years = (d.ts - pd.Timestamp("2025-10-01")) / pd.Timedelta(days=365)
    load = (d.dc + d.swap).astype(float) / (1 + Params().growth) ** years
    g = load.groupby((d.temp // 3) * 3 + 1.5)
    g = g.agg(["mean", "count", lambda x: x.quantile(.1), lambda x: x.quantile(.9)])
    g = g[g["count"] >= 25]
    axes[0].fill_between(g.index, g.iloc[:, 2], g.iloc[:, 3], color=BLUE, alpha=.15, lw=0)
    axes[0].plot(g.index, g["mean"], color=BLUE, marker="o")
    axes[0].set(title="Heat lifts Delhi load (MW)",
                xlabel="13:00-15:00 temperature, C (band: P10-P90)")
    m = s.groupby(s.index.month)[["solar", "wind"]].mean().loc[[4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2, 3]]
    lab = list("AMJJASONDJFM")
    axes[1].plot(range(12), m.solar, color=YELLOW, marker="o", label="Solar")
    axes[1].plot(range(12), m.wind, color=AQUA, marker="o", label="Wind")
    axes[1].set_xticks(range(12), lab)
    axes[1].set_title("Monsoon flips the RE mix (MW)")
    axes[1].set_ylim(0)
    axes[1].legend()
    h = s.groupby(s.index.hour).mean()
    axes[2].plot(h.index, h.dc + h.swap, color=BLUE, label="Load")
    axes[2].plot(h.index, h.solar + h.wind, color=AQUA, label="Contracted RE")
    axes[2].set(title="Timing mismatch (MW)", xlabel="Hour of day", xticks=range(0, 24, 4))
    axes[2].set_ylim(0)
    axes[2].legend()
    save(fig, "09_variance")


def prices():
    df = pd.read_parquet(PROCESSED / "hourly_panel.parquet")
    df = df[df.cluster == 0]
    fig, ax = plt.subplots(figsize=(12, 4.2))
    for src, col in (("REAL", BLUE), ("PROXY", ORANGE)):
        v = df.set_index("ts").price.astype(float).where((df.price_source == src).values)
        ax.plot(v.resample("W").mean(), color=col, label={"REAL": "Real IEX 15-minute data",
                "PROXY": "Reconstructed from published levels"}[src])
    ax.set_title("IEX day-ahead price, weekly mean (INR/kWh)")
    ax.set_ylim(0)
    ax.legend(loc="upper right")
    save(fig, "10_prices")


def stress():
    t = pd.read_csv(OUT / "stress_tests.csv")
    a, b = [t[t.policy == p].reset_index(drop=True) for p in ("AI", "Status quo")]
    y = np.arange(len(a))
    fig, axes = plt.subplots(1, 3, figsize=(14, 8), sharey=True)
    for ax, key, title, goal in zip(axes, ("reliability", "losses", "min_margin"),
                                    ("Reliability (%)", "Losses (%)", "Weakest-cluster EBITDA (%)"),
                                    (89.7, 8, 12)):
        ax.hlines(y, b[key], a[key], color=GRID, lw=2)
        ax.scatter(b[key], y, s=52, color=BEFORE, label="Status quo", zorder=3)
        ok = (a[key] <= goal) if key == "losses" else (a[key] >= goal)
        ax.scatter(a[key][ok], y[ok], s=64, color=BLUE, label="AI, meets target", zorder=3)
        ax.scatter(a[key][~ok], y[~ok], s=64, marker="X", color=CRIT, label="AI, misses target", zorder=3)
        for i, v in enumerate(a[key]):
            ax.text(v, i - .22, f"{v:.1f}", ha="center", va="bottom", fontsize=8.5)
        ax.axvline(goal, color=INK, lw=1.2, ls=(0, (4, 3)))
        ax.set_title(title)
        ax.grid(axis="y", visible=False)
    axes[0].set_yticks(y, a.scenario, fontsize=10.5)
    axes[0].invert_yaxis()
    from matplotlib.lines import Line2D
    marks = [Line2D([], [], marker=m, ls="", ms=8, color=c, label=lab) for m, c, lab in
             (("o", BEFORE, "Status quo"), ("o", BLUE, "AI, meets target"), ("X", CRIT, "AI, misses target"))]
    fig.legend(handles=marks, loc="lower center", ncols=3, bbox_to_anchor=(.6, 0))
    fig.tight_layout(rect=(0, .05, 1, 1))
    fig.savefig(FIG / "11_stress.png", dpi=170)
    plt.close(fig)


def montecarlo():
    t = pd.read_csv(OUT / "monte_carlo.csv")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5))
    for ax, key, title, goal in zip(axes, ("reliability", "losses", "min_margin"),
                                    ("Reliability (%)", "Losses (%)", "Weakest-cluster EBITDA (%)"),
                                    (89.7, 8, 12)):
        both = np.r_[t[f"base_{key}"], t[f"ai_{key}"]]
        bins = np.linspace(both.min(), both.max(), 36)
        ax.hist(t[f"base_{key}"], bins, color=BEFORE, label="Status quo", alpha=.9)
        ax.hist(t[f"ai_{key}"], bins, color=BLUE, label="AI system", alpha=.8)
        ax.margins(y=.28)
        hit = (t[f"ai_{key}"] <= goal) if key == "losses" else (t[f"ai_{key}"] >= goal)
        target(ax, goal, f"target {goal:g}", vertical=True)
        ax.set_title(f"{title}\nAI meets it in {100 * hit.mean():.0f}% of runs")
        if key == "reliability":
            ax.legend(fontsize=9, loc="upper left", bbox_to_anchor=(0, .88))
        ax.grid(axis="x", visible=False)
    save(fig, "12_montecarlo")


def scalability():
    t = pd.read_csv(OUT / "scalability.csv")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2))
    for ax, key, title in zip(axes, ("day_ahead_seconds", "hourly_ms_p95", "hourly_cycle_seconds_one_core"),
                              ("Day-ahead solve (s)", "Hourly LP per metro, p95 (ms)",
                               "Hourly cycle, one core (s)")):
        ax.plot(t.clusters, t[key], color=BLUE, marker="o")
        ax.set_title(title)
        ax.set_xlabel("Clusters")
        ax.set_ylim(0, t[key].max() * 1.35)
        ax.set_xticks([5, 40, 80, 160])
        for i in (0, len(t) - 1):
            ax.annotate(f"{t[key][i]:.2f}", (t.clusters[i], t[key][i]), xytext=(0, 9),
                        textcoords="offset points", ha="center", fontsize=10)
    save(fig, "13_scalability")


def economics():
    t = pd.read_csv(OUT / "economics.csv")
    fig, ax = plt.subplots(figsize=(12, 4.2))
    b = ax.barh(t.case, t.npv_12pct_cr, height=.55,
                color=[BLUE if v >= 0 else CRIT for v in t.npv_12pct_cr])
    ax.bar_label(b, fmt="%.0f", padding=5, color=INK)
    ax.axvline(0, color=MUTED, lw=1)
    ax.invert_yaxis()
    ax.margins(x=.14)
    ax.set_title("Five-year NPV at 12%, after tax (INR crore)")
    ax.grid(axis="y", visible=False)
    save(fig, "14_economics")


ALL = [headline, architecture, ladder, clusters, losses, pnl, day_replay, forecasts, variance,
       prices, stress, montecarlo, scalability, economics]

if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    for make in ALL:
        make()
        print("drew", make.__name__, flush=True)
