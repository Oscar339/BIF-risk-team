"""Report 0, section 6: what shocks do (price moves and correlation against the benchmark).

1. Shock vs calm correlation between the supply chain basket and the S&P 500 ex-AI.
   Shock periods = the 20 trading days starting at each shock episode (shocks.py, k = 2.5);
   calm = every other day since 2010. Split by direction, label (AI-led / broad) and by the
   30 Nov 2022 split.
2. AI-led vs broad sell-offs (multi-week falls), found by fixed rules:
     broad  = S&P 500 ex-AI down 10% or more, peak to low at least 20 trading days
     AI-led = supply chain basket down 20% or more, peak to low 20 to 60 trading days
   Correlation from the day after the peak to the low, against the 252 days before the peak,
   ranked against every same-length calm window (new window every 5 days).
3. Volatility bias: raw correlation rises with volatility even if the link is unchanged.
   Forbes-Rigobon adjustment, with the benchmark as the source of the shock:
     rho* = rho / sqrt(1 + delta (1 - rho^2)),  delta = var_shock(benchmark) / var_calm(benchmark) - 1
   Both raw and adjusted are reported.
4. Midterm case study: NVIDIA vs four suppliers (TSM, MU, AMKR, VRT), 5 Aug - 3 Nov 2026
   (before) and 4-13 Nov 2026 (after), with 95% Fisher intervals, the "normal range" from
   back-to-back 8-day blocks, and the check that leaves out 5 November.

Inputs as in shocks.py. Outputs: work/s6-effects/, figures/fig_6_2_shock_corr.png.
Run:  python shock_correlation.py --history H [--data D --out O]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import shocks as S

WINDOW = 20
SUPPLIERS = ["TSM", "MU", "AMKR", "VRT"]
CASE = {"from": "2026-08-05", "election": "2026-11-03", "to": "2026-11-13", "drop": "2026-11-05"}


def forbes_rigobon(rho, delta):
    return rho / np.sqrt(1 + delta * (1 - rho ** 2))


def fisher_ci(r, n, level=1.96):
    if n <= 3 or not np.isfinite(r):
        return np.nan, np.nan
    w, se = np.arctanh(r), 1 / np.sqrt(n - 3)
    return np.tanh(w - level * se), np.tanh(w + level * se)


def pooled(x, y, mask):
    a, b = x[mask], y[mask]
    ok = a.notna() & b.notna()
    return a[ok].corr(b[ok]), int(ok.sum()), b[ok].var()


def shock_vs_calm(basket, bench, ep, start):
    days = basket.loc[start:].index
    pos = {d: i for i, d in enumerate(days)}
    in_shock = pd.Series(False, index=days)
    groups = {}
    for e in ep.itertuples():
        if e.start < start or e.start not in pos:
            continue
        i = pos[e.start]
        w = days[i:i + WINDOW]
        in_shock.loc[w] = True
        for key in ("all", f"{e.side}", f"{e.side}, {e.label}",
                    f"{e.side}, {'after' if e.start > S.SPLIT else 'before'} 30 Nov 2022"):
            groups.setdefault(key, set()).update(w)
    calm = ~in_shock
    r_c, n_c, v_c = pooled(basket.loc[start:], bench.loc[start:], calm)
    rows = [{"period": "calm", "corr": r_c, "n_days": n_c, "bench_var": v_c, "delta": 0.0, "corr_adjusted": r_c}]
    for key, ds in sorted(groups.items()):
        m = pd.Series(False, index=days)
        m.loc[sorted(ds)] = True
        r, n, v = pooled(basket.loc[start:], bench.loc[start:], m)
        delta = v / v_c - 1
        rows.append({"period": f"shock: {key}", "corr": r, "n_days": n, "bench_var": v, "delta": delta,
                     "corr_adjusted": forbes_rigobon(r, delta)})
    t = pd.DataFrame(rows)
    t[["ci_low", "ci_high"]] = [fisher_ci(r, n) for r, n in zip(t["corr"], t.n_days)]
    return t


def drawdowns(ret):
    lvl = (1 + ret.fillna(0)).cumprod()
    dd = lvl / lvl.cummax() - 1
    out, start = [], None
    for d, v in dd.items():
        if start is None and v < 0:
            start, trough, depth = lvl[:d].idxmax(), d, v
        if start is not None:
            if v < depth:
                trough, depth = d, v
            if v == 0 or d == dd.index[-1]:
                out.append((start, trough, depth, ret.index.get_loc(trough) - ret.index.get_loc(start)))
                start = None
    return out


def selloffs(basket, bench, start):
    b, m = basket.loc[start:], bench.loc[start:]
    eps = [("broad", p, t, dep, n) for p, t, dep, n in drawdowns(m) if dep <= -0.10 and n >= 20]
    eps += [("AI-led", p, t, dep, n) for p, t, dep, n in drawdowns(b) if dep <= -0.20 and 20 <= n <= 60]
    idx = basket.index
    busy = pd.Series(False, index=idx)
    for _, p, t, _, _ in eps:
        busy.loc[p:t] = True
    rows = []
    for kind, p, t, dep, n in sorted(eps, key=lambda e: e[1]):
        i0, i1 = idx.get_loc(p) + 1, idx.get_loc(t) + 1
        L = i1 - i0
        during = basket.iloc[i0:i1].corr(bench.iloc[i0:i1])
        before = basket.iloc[max(0, i0 - 252):i0].corr(bench.iloc[max(0, i0 - 252):i0])
        calm = [basket.iloc[j:j + L].corr(bench.iloc[j:j + L]) for j in range(252, len(idx) - L, 5)
                if not busy.iloc[j:j + L].any()]
        delta = bench.iloc[i0:i1].var() / bench.iloc[max(0, i0 - 252):i0].var() - 1
        rows.append({"type": kind, "peak": p.date(), "low": t.date(), "fall": dep, "days": L,
                     "corr_year_before": before, "corr_during": during,
                     "percentile_vs_calm": 100 * np.mean(np.array(calm) < during),
                     "delta_var": delta, "corr_during_adjusted": forbes_rigobon(during, delta)})
    return pd.DataFrame(rows)


def midterm_case(r):
    # prices from CASE["from"], so the first return is the next day's (63 before, 8 after)
    x = r.loc[CASE["from"]:CASE["to"], ["NVDA"] + SUPPLIERS].iloc[1:].dropna()
    pre, post = x.loc[:CASE["election"]], x.loc[pd.Timestamp(CASE["election"]) + pd.Timedelta(days=1):]
    post_ex = post.drop(pd.Timestamp(CASE["drop"]), errors="ignore")
    rows = []
    for s in SUPPLIERS:
        before, after = pre.NVDA.corr(pre[s]), post.NVDA.corr(post[s])
        blocks = [pre.NVDA.iloc[i:i + 8].corr(pre[s].iloc[i:i + 8]) for i in range(0, len(pre) - 7, 8)]
        lo, hi = fisher_ci(after, len(post))
        rows.append({"supplier": s, "before": before, "after": after, "after_ci_low": lo, "after_ci_high": hi,
                     "normal_low": min(blocks), "normal_high": max(blocks),
                     "after_without_5_nov": post_ex.NVDA.corr(post_ex[s]),
                     "vol_before": pre[s].std() * 252 ** .5, "vol_after": post[s].std() * 252 ** .5,
                     "n_before": len(pre), "n_after": len(post)})
    return pd.DataFrame(rows)


def figure(t, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    keep = ["calm", "shock: down, AI-led", "shock: down, broad", "shock: up, AI-led", "shock: up, broad"]
    t = t.set_index("period").reindex(keep).dropna(subset=["corr"])
    y = np.arange(len(t))[::-1]
    fig, ax = plt.subplots(figsize=(8, 2.8), dpi=200)
    ax.hlines(y, t.ci_low, t.ci_high, color="#d6d6d0", lw=6)
    ax.scatter(t["corr"], y, color="#1d1d1b", zorder=3, label="Raw")
    ax.scatter(t.corr_adjusted, y, facecolor="white", edgecolor="#2a78d6", lw=1.6, zorder=3, label="Volatility-adjusted")
    ax.set_yticks(y, [f"{p.replace('shock: ', 'Shock: ')} ({n} days)" for p, n in zip(t.index, t.n_days)], fontsize=8)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Correlation, supply chain basket vs S&P 500 ex-AI (daily returns)", fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=7, ncol=2, loc="lower right", bbox_to_anchor=(1, 1.0))
    ax.set_title("Correlation in shock periods vs calm periods", loc="left", fontsize=10, fontweight="bold")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--history", type=Path, help="CRSP files (same layout) for the years before Bloomberg's")
    a = ap.parse_args()
    data = a.data or S.shared_report0() / "bloomberg"
    out = a.out or S.shared_report0()
    wc, figs = out / "work" / "s6-effects", out / "figures"
    for p in (wc, figs):
        p.mkdir(parents=True, exist_ok=True)

    names = S.read_basket()
    r, mcap, spx, memb, files = S.load(data, a.history)
    mcap = S.count_share_classes_once(mcap)
    ai_all = names["supply"] + names["hyperscaler"]
    removed = ai_all + [x for t in ai_all for x in S.ALIASES.get(t, [])]
    member = S.membership_matrix(memb, r.index, [t for t in removed if t in r])
    basket, _ = S.basket_return(r, names["supply"])
    bench, _ = S.ex_ai_return(spx, r, mcap, member)
    z, zgap = S.zscore(basket), S.zscore(basket - bench)
    ep = S.label(S.episodes(z.loc[S.YEARS_FROM:], S.HEADLINE_K), zgap, S.HEADLINE_K)

    t1 = shock_vs_calm(basket, bench, ep, S.YEARS_FROM)
    t1.round(4).to_csv(wc / "shock_vs_calm.csv", index=False)
    t2 = selloffs(basket, bench, S.YEARS_FROM)
    t2.round(4).to_csv(wc / "selloffs_ai_led_vs_broad.csv", index=False)
    figure(t1, figs / "fig_6_2_shock_corr.png")
    print(t1[["period", "n_days", "corr", "corr_adjusted", "ci_low", "ci_high"]].round(2).to_string(index=False))
    print(t2.round(2).to_string(index=False))

    have = [s for s in ["NVDA"] + SUPPLIERS if s in r]
    if len(have) == 1 + len(SUPPLIERS):
        t3 = midterm_case(r)
        t3.round(4).to_csv(wc / "midterm_suppliers.csv", index=False)
        print(t3.round(2).to_string(index=False))
    else:
        print("Midterm case study skipped: missing prices for", sorted(set(["NVDA"] + SUPPLIERS) - set(have)))
    print("Wrote", wc, figs / "fig_6_2_shock_corr.png", sep="\n  ")


if __name__ == "__main__":
    main()
