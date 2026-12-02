"""Figure 4.1 for report 0: the supply chain basket's daily z-score since 2020, with shock
episodes (k = 2.5) marked AI-led or broad. Reads shocks.py's outputs in work/s4-shock-definition.

Run:  python fig_section4.py [--out O]   # O = the report0 folder shocks.py wrote to
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import shocks as S

AI_LED, BROAD, INK, SUB = "#2a78d6", "#8c8c86", "#1d1d1b", "#6b6b66"
NAMED = {"2025-01-27": "DeepSeek", "2026-11-05": "US midterms"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    out = a.out or S.shared_report0()
    w = out / "work" / "s4-shock-definition"
    d = pd.read_csv(w / "daily_z.csv", index_col=0, parse_dates=True).loc[S.QUARTERS_FROM:]
    e = pd.read_csv(w / "episodes_basket.csv", parse_dates=["start"])
    e = e[(e.k == S.HEADLINE_K) & (e.start >= S.QUARTERS_FROM)]
    k = S.HEADLINE_K

    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=200)
    ax.plot(d.index, d.z_basket, color="#c9c9c4", lw=0.6, zorder=1)
    for y in (k, -k):
        ax.axhline(y, color=SUB, lw=0.9, ls="--", zorder=2)
    quiet = pd.Timestamp("2020-09-01")      # a calm stretch, clear of the dots
    ax.text(quiet, k + 0.15, f"+{k:g} sd (shock line)", fontsize=7.5, color=SUB, va="bottom")
    ax.text(quiet, -k - 0.15, f"−{k:g} sd (shock line)", fontsize=7.5, color=SUB, va="top")
    for lab, col in (("AI-led", AI_LED), ("broad", BROAD)):
        x = e[e.label == lab]
        ax.scatter(x.start, d.z_basket.reindex(x.start), s=22, color=col, zorder=3,
                   label=f"{'AI-led' if lab == 'AI-led' else 'Broad'} shock ({len(x)})")
    for date, name in NAMED.items():
        t = pd.Timestamp(date)
        if t in d.index:
            z = d.z_basket[t]
            ax.annotate(name, (t, z), xytext=(6, -2 if z < 0 else 2), textcoords="offset points",
                        fontsize=7.5, color=INK, va="top" if z < 0 else "bottom")
    ax.axhline(0, color=SUB, lw=0.5)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_ylabel("z-score (standard deviations)", fontsize=8, color=SUB)
    ax.tick_params(labelsize=8, colors=SUB)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2)
    n_up, n_down = (e.side == "up").sum(), (e.side == "down").sum()
    fig.suptitle(f"Figure 4.1. Supply chain basket: {len(e)} shock episodes since 2020 ({n_down} down, {n_up} up)",
                 x=0.01, ha="left", fontsize=10, fontweight="bold", color=INK)
    fig.text(0.01, 0.005, "Source: Bloomberg daily total returns, 2 Jan 2019 to 30 Nov 2026 (z-scores from 2020). "
             "Each dot marks the first day of an episode.", fontsize=7, color=SUB)
    fig.tight_layout(rect=(0, 0.03, 1, 0.98))
    path = out / "figures" / "fig_4_1_shock_days.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    print("Wrote", path)


if __name__ == "__main__":
    main()
