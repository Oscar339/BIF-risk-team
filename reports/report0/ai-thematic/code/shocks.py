"""Report 0, sections 4 (shock definition) and 5 (how often shocks happen).

Shock rule, as agreed in ../README.md (24 Nov 2026):
  - basket = equal-weighted supply chain side of ../basket.csv (side == supplier), US listings only
  - z = (return today - mean) / standard deviation, both over the previous 250 trading days
    (today excluded); a shock is |z| > k, with k = 2.5 headline and 2, 3 as sensitivity checks
  - flagged days in the same direction within 5 trading days of the previous one form one
    episode, dated by its first day; up and down shocks are counted separately
  - label: an episode is "AI-led" if on one of its flagged days the gap (basket minus the
    S&P 500 ex-AI) also has |z| > k in the same direction, otherwise "broad"

S&P 500 ex-AI is built from the index itself, removing the basket names that are in it:
  r_exAI = (C_{t-1} * r_SPX - sum_i c_{i,t-1} * r_i) / (C_{t-1} - sum_i c_{i,t-1})
where C is the index market cap and c_i the market caps of the AI names in the index on day t.
Both AI sides (supply chain and hyperscalers) are removed; GOOG counts with GOOGL (when the
market-cap file gives Alphabet's whole-company value for both, as Bloomberg does, it is counted once).

Inputs, from BIF_SHARED/report0/bloomberg (the latest dated file of each; see the
Bloomberg log there for what each file is):
  basket_tr_<date>.csv          date + one column per ticker: total return index
  basket_mcap_<date>.csv        date + one column per ticker: market cap, USD mn
  spx_<date>.csv                date, SPXT (S&P 500 total return index), SPX_MCAP (USD mn)
  sp500_membership_<date>.csv   ticker, start, end (end blank = still a member)
Blank rows (market holidays) are dropped. With --history H, days before the first Bloomberg return
come from files of the same layout in H (CRSP, 2009-2018): the two are joined on daily returns.

Outputs: work/s4-shock-definition/ (rule, episodes, worked example), work/s5-frequency/ (counts,
tests, events matched), figures/fig_5_1_shock_counts.png.
Events list: work/s4-shock-definition/events.csv (date, event, kind, source).

Run:  python shocks.py --history H       # reads and writes BIF_SHARED/report0
      python shocks.py --data D --out O  # other input/output folders (e.g. a stand-in test)
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

HERE = Path(__file__).resolve().parent
BASKET = HERE.parent / "basket.csv"

LOOKBACK, JOIN = 250, 5
KS = (2.0, 2.5, 3.0)
HEADLINE_K = 2.5
SPLIT = pd.Timestamp("2022-11-30")          # ChatGPT launch: "before" includes this day
QUARTERS_FROM = pd.Timestamp("2020-01-01")
YEARS_FROM = pd.Timestamp("2010-01-01")
ALIASES = {"GOOGL": ["GOOG"]}               # share classes removed with their main ticker


# ---------------------------------------------------------------- inputs

def shared_report0():
    """BIF_SHARED/report0, or the shared folder found in the usual OneDrive places (a folder
    shared with you may be called "<Owner>'s files - BIF-risk-team-shared-data")."""
    if os.environ.get("BIF_SHARED"):
        return Path(os.environ["BIF_SHARED"]).expanduser() / "report0"
    roots = [Path(os.environ[v]) for v in ("OneDriveCommercial", "OneDrive") if os.environ.get(v)]
    roots += sorted((Path.home() / "Library" / "CloudStorage").glob("OneDrive*"))
    roots += [r / "Documents" for r in list(roots)]
    for r in roots:
        hits = sorted(r.glob("*BIF-risk-team-shared-data")) if r.is_dir() else []
        if hits:
            return hits[0] / "report0"
    sys.exit("Shared folder not found: set BIF_SHARED to your BIF-risk-team-shared-data folder (see START HERE.docx).")


def latest(folder, stem):
    """Newest <stem>_<date>.csv; the part after the stem has no "_" (so spx_ never matches spx_members_)."""
    files = sorted(f for f in Path(folder).glob(f"{stem}_*.csv") if "_" not in f.stem[len(stem) + 1:])
    if not files:
        sys.exit(f"No {stem}_<date>.csv in {folder}")
    return files[-1]


def read_basket():
    b = pd.read_csv(BASKET)
    us = b[~b.notes.fillna("").str.contains("weekly", case=False)]
    return {"supply": us.loc[us.side == "supplier", "ticker"].tolist(),
            "hyperscaler": us.loc[us.side == "hyperscaler", "ticker"].tolist(),
            "control": us.loc[us.side == "control", "ticker"].tolist()}


def _returns(folder):
    """Daily returns, market caps and the S&P 500 (return, cap) from one folder of files."""
    files = {s: latest(folder, s) for s in ("basket_tr", "basket_mcap", "spx")}
    tr = pd.read_csv(files["basket_tr"], index_col=0, parse_dates=True).dropna(how="all")
    mcap = pd.read_csv(files["basket_mcap"], index_col=0, parse_dates=True)
    spx = pd.read_csv(files["spx"], index_col=0, parse_dates=True).dropna(subset=["SPXT"])
    days = tr.index.intersection(spx.index)                  # trading days in both
    tr, spx = tr.loc[days], spx.loc[days]
    r = tr.pct_change(fill_method=None)
    s = pd.DataFrame({"r_spx": spx["SPXT"].pct_change(fill_method=None), "SPX_MCAP": spx["SPX_MCAP"]})
    return r.iloc[1:], mcap.reindex(days).ffill(limit=3), s, files


def load(data, history=None):
    """Returns r (daily returns), mcap (USD mn), spx (r_spx, SPX_MCAP), membership, files used."""
    r, mcap, spx, files = _returns(data)
    if history:
        hr, hm, hs, hf = _returns(history)
        before = hr.index < r.index[0]
        r = pd.concat([hr[before], r])
        mcap = pd.concat([hm[hm.index < mcap.index[0]], mcap])
        spx = pd.concat([hs[hs.index < spx.index[0]], spx])
        files.update({f"history_{k}": v for k, v in hf.items()})
    files["sp500_membership"] = latest(data, "sp500_membership")
    memb = pd.read_csv(files["sp500_membership"], parse_dates=["start", "end"])
    days = r.index
    return r, mcap.reindex(days), spx.reindex(days), memb, files


def count_share_classes_once(mcap):
    """Bloomberg gives Alphabet's whole-company value for GOOGL and GOOG alike: keep it once."""
    mcap = mcap.copy()
    for main, aliases in ALIASES.items():
        for a in aliases:
            if main in mcap and a in mcap:
                same = ((mcap[a] - mcap[main]).abs() <= 0.01 * mcap[main]) & mcap[a].notna()
                mcap.loc[same, a] = 0.0
    return mcap


def membership_matrix(memb, days, tickers):
    """True where the ticker is in the S&P 500 on that day."""
    m = pd.DataFrame(False, index=days, columns=tickers)
    for row in memb.itertuples():
        if row.ticker in m:
            end = row.end if pd.notna(row.end) else days[-1]
            m.loc[(days >= row.start) & (days <= end), row.ticker] = True
    return m


# ---------------------------------------------------------------- series

def basket_return(r, tickers):
    """Equal-weighted average of the tickers trading that day, and how many there were."""
    x = r[[t for t in tickers if t in r]]
    return x.mean(axis=1), x.notna().sum(axis=1)


def ex_ai_return(spx, r, mcap, member):
    """S&P 500 total return with the AI names taken out, using previous-close weights."""
    r_spx = spx["r_spx"]
    C = spx["SPX_MCAP"].shift(1)
    c = (mcap[member.columns].shift(1) * member).fillna(0)       # only names in the index today
    rc = (r[member.columns].fillna(0) * c).sum(axis=1)
    return (C * r_spx - rc) / (C - c.sum(axis=1)), c.sum(axis=1) / C


def zscore(x, look=LOOKBACK):
    past = x.shift(1).rolling(look)
    return (x - past.mean()) / past.std()


def episodes(z, k, join=JOIN):
    """One row per episode: side, first and last flagged day, flagged days, extreme z."""
    out = []
    for side, flag in (("down", z < -k), ("up", z > k)):
        days = z.index[flag.fillna(False).to_numpy()]
        pos = z.index.get_indexer(days)
        group = []
        for d, p in zip(days, pos):
            if group and p - group[-1][1] > join:
                out.append(group)
                group = []
            group.append((d, p, side))
        if group:
            out.append(group)
    rows = [{"side": g[0][2], "start": g[0][0], "end": g[-1][0], "flagged_days": len(g),
             "days": [d for d, _, _ in g]} for g in out]
    return pd.DataFrame(rows).sort_values("start").reset_index(drop=True) if rows else pd.DataFrame(
        columns=["side", "start", "end", "flagged_days", "days"])


def label(ep, zgap, k):
    def one(row):
        g = zgap.reindex(row.days)
        hit = (g < -k) if row.side == "down" else (g > k)
        return "AI-led" if hit.any() else "broad"
    ep = ep.copy()
    ep["label"] = [one(r) for r in ep.itertuples()] if len(ep) else []
    return ep


# ---------------------------------------------------------------- counting and tests

def binom_p(n_a, n_b, days_a, days_b):
    if n_a + n_b == 0:
        return np.nan
    return binomtest(int(n_b), int(n_a + n_b), days_b / (days_a + days_b)).pvalue


def compare(ep, days, cut, start, label_a, label_b):
    """Episodes per year before/after `cut` (both sides), with an exact binomial test."""
    days = days[days >= start]
    da, db = (days <= cut).sum(), (days > cut).sum()
    rows = []
    for side in ("down", "up"):
        e = ep[(ep.side == side) & (ep.start >= start)]
        na, nb = (e.start <= cut).sum(), (e.start > cut).sum()
        rows.append({"side": side, f"n_{label_a}": na, f"n_{label_b}": nb,
                     f"per_year_{label_a}": na / da * 252, f"per_year_{label_b}": nb / db * 252,
                     "trading_days_a": da, "trading_days_b": db, "p_value": binom_p(na, nb, da, db)})
    return pd.DataFrame(rows)


def null_rate(k, years=2000, seed=1):
    """Episodes per year per side on independent normal days, same rule."""
    z = zscore(pd.Series(np.random.default_rng(seed).standard_normal(252 * years)))
    e = episodes(z, k)
    return (e.side == "down").sum() / years, (e.side == "up").sum() / years


def match_events(ep, ev, days):
    """An event is caught if an episode has a flagged day on the event day or the next trading day."""
    flagged = {d: (r.side, r.label) for r in ep.itertuples() for d in r.days}
    out, near_event = [], set()
    for e in ev.itertuples():
        i = days.searchsorted(e.date)
        window = list(days[i:i + 2])
        near_event.update(window)
        hit = [(d,) + flagged[d] for d in window if d in flagged]
        out.append({"date": e.date.date(), "event": e.event, "kind": e.kind, "caught": bool(hit),
                    "flagged_day": hit[0][0].date() if hit else "",
                    "side": hit[0][1] if hit else "", "label": hit[0][2] if hit else ""})
    lonely = ep[~ep.days.apply(lambda ds: any(d in near_event for d in ds))]
    return pd.DataFrame(out), lonely


# ---------------------------------------------------------------- figures

def quarterly_figure(ep, path, k):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    q = pd.period_range(QUARTERS_FROM, ep.start.max() if len(ep) else QUARTERS_FROM, freq="Q")
    e = ep[ep.start >= QUARTERS_FROM].assign(q=lambda x: x.start.dt.to_period("Q"))
    cnt = {(s, l): e[(e.side == s) & (e.label == l)].groupby("q").size().reindex(q, fill_value=0)
           for s in ("up", "down") for l in ("AI-led", "broad")}
    x = np.arange(len(q))
    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=200)
    ax.bar(x, cnt[("up", "AI-led")], color="#2a78d6", width=.75, label="Up, AI-led")
    ax.bar(x, cnt[("up", "broad")], bottom=cnt[("up", "AI-led")], color="#9ec2ee", width=.75, label="Up, broad")
    ax.bar(x, -cnt[("down", "AI-led")], color="#e34948", width=.75, label="Down, AI-led")
    ax.bar(x, -cnt[("down", "broad")], bottom=-cnt[("down", "AI-led")], color="#f2a7a6", width=.75, label="Down, broad")
    split = q.get_loc(pd.Period(SPLIT, "Q")) + .5
    ax.axvline(split, color="#6b6b66", ls="--", lw=1)
    ax.text(split + .2, ax.get_ylim()[1] * .9, "ChatGPT launch\n30 Nov 2022", fontsize=7, color="#6b6b66", va="top")
    ax.axhline(0, color="#6b6b66", lw=.8)
    ax.set_xticks(x[::4], [str(p.year) for p in q[::4]], fontsize=8)
    top = max(1, int(np.abs(ax.get_ylim()).max()))
    ax.set_yticks(range(-top, top + 1), [abs(v) for v in range(-top, top + 1)], fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title(f"Shock episodes per quarter, supply chain basket (z = {k:g})", loc="left", fontsize=10, fontweight="bold")
    ax.legend(frameon=False, fontsize=7, ncol=4, loc="upper left", bbox_to_anchor=(0, -0.1))
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, help="folder with the Bloomberg exports (default BIF_SHARED/report0/bloomberg)")
    ap.add_argument("--out", type=Path, help="report0 folder to write work/ and figures/ into (default BIF_SHARED/report0)")
    ap.add_argument("--history", type=Path, help="folder with CRSP files (same layout) for the years before Bloomberg's")
    ap.add_argument("--example", default="2026-11-05", help="date for the worked example")
    a = ap.parse_args()
    data = a.data or shared_report0() / "bloomberg"
    out = a.out or shared_report0()
    wa, wb, figs = out / "work" / "s4-shock-definition", out / "work" / "s5-frequency", out / "figures"
    for p in (wa, wb, figs):
        p.mkdir(parents=True, exist_ok=True)

    names = read_basket()
    r, mcap, spx, memb, files = load(data, a.history)
    mcap = count_share_classes_once(mcap)
    print("Inputs:", ", ".join(f.name for f in files.values()))
    ai_all = names["supply"] + names["hyperscaler"]
    removed = ai_all + [x for t in ai_all for x in ALIASES.get(t, [])]
    member = membership_matrix(memb, r.index, [t for t in removed if t in r])
    basket, n_names = basket_return(r, names["supply"])
    bench, ai_weight = ex_ai_return(spx, r, mcap, member)
    gap = basket - bench
    z, zgap, zb = zscore(basket), zscore(gap), zscore(bench)
    missing = sorted(set(names["supply"]) - set(r.columns))
    if missing:
        print("WARNING: no prices for", missing)

    daily = pd.DataFrame({"basket_ret": basket, "n_names": n_names, "benchmark_ret": bench,
                          "ai_weight_in_spx": ai_weight, "gap": gap, "z_basket": z, "z_gap": zgap,
                          "z_benchmark": zb})
    daily.loc[YEARS_FROM:].to_csv(wa / "daily_z.csv", float_format="%.6f")

    all_ep, all_bench, comp, null = [], [], [], []
    trading = z.loc[YEARS_FROM:].dropna().index
    for k in KS:
        ep = label(episodes(z.loc[YEARS_FROM:], k), zgap, k).assign(k=k)
        eb = episodes(zb.loc[YEARS_FROM:], k).assign(k=k)
        all_ep.append(ep)
        all_bench.append(eb)
        for name, e in (("basket", ep), ("benchmark", eb)):
            c1 = compare(e, trading, SPLIT, QUARTERS_FROM, "before", "after").assign(k=k, series=name, view="2020+ split at 30 Nov 2022")
            c2 = compare(e, trading, pd.Timestamp("2024-12-31"), YEARS_FROM, "before", "after").assign(k=k, series=name, view="2010-24 vs 2025-26")
            comp += [c1, c2]
        null.append({"k": k, "null_down_per_year": null_rate(k)[0], "null_up_per_year": null_rate(k)[1]})
    ep = pd.concat(all_ep, ignore_index=True)
    eb = pd.concat(all_bench, ignore_index=True)

    def flat(e):
        return e.assign(days=e.days.apply(lambda ds: " ".join(str(d.date()) for d in ds)),
                        start=e.start.dt.date, end=e.end.dt.date)
    flat(ep).to_csv(wa / "episodes_basket.csv", index=False)
    flat(eb).to_csv(wb / "episodes_benchmark.csv", index=False)

    for freq, fname in (("Q", "counts_quarterly.csv"), ("Y", "counts_yearly.csv")):
        start = QUARTERS_FROM if freq == "Q" else YEARS_FROM
        e = ep[ep.start >= start]
        t = e.groupby(["k", e.start.dt.to_period(freq), "side", "label"]).size().unstack(["side", "label"], fill_value=0)
        t.to_csv(wb / fname)
    tests = pd.concat(comp, ignore_index=True)
    tests.round(4).to_csv(wb / "tests.csv", index=False)
    pd.DataFrame(null).round(3).to_csv(wb / "null_simulation.csv", index=False)

    ev_file = wa / "events.csv"
    if ev_file.exists():
        ev = pd.read_csv(ev_file, parse_dates=["date"])
        head = ep[ep.k == HEADLINE_K]
        hits, lonely = match_events(head, ev, r.index)
        hits.to_csv(wb / "events_matched.csv", index=False)
        flat(lonely).to_csv(wb / "flagged_without_event.csv", index=False)
        recent = hits[pd.to_datetime(hits.date) >= QUARTERS_FROM]
        print(f"Events since 2020 caught at z = {HEADLINE_K:g}: {recent.caught.sum()} of {len(recent)}")
    else:
        print(f"No {ev_file.name} yet: events not matched")

    quarterly_figure(ep[ep.k == HEADLINE_K], figs / "fig_5_1_shock_counts.png", HEADLINE_K)

    d = pd.Timestamp(a.example)
    if d in daily.index:
        x = daily.loc[d]
        past = basket.loc[:d].iloc[-LOOKBACK - 1:-1]
        gpast = gap.loc[:d].iloc[-LOOKBACK - 1:-1]
        lines = [f"Worked example, {d.date()} (inputs: {files['basket_tr'].name}, {files['spx'].name})",
                 f"Supply chain basket return: {x.basket_ret:.4%} ({int(x.n_names)} names)",
                 f"Previous {LOOKBACK} days: mean {past.mean():.4%}, standard deviation {past.std():.4%}",
                 f"z = ({x.basket_ret:.4%} - {past.mean():.4%}) / {past.std():.4%} = {x.z_basket:.2f}",
                 f"S&P 500 ex-AI return: {x.benchmark_ret:.4%} (AI names {x.ai_weight_in_spx:.1%} of the index)",
                 f"Gap: {x.gap:.4%}; previous {LOOKBACK} days mean {gpast.mean():.4%}, sd {gpast.std():.4%}; z = {x.z_gap:.2f}"]
        for k in KS:
            shock = abs(x.z_basket) > k
            ai_led = shock and abs(x.z_gap) > k and np.sign(x.z_gap) == np.sign(x.z_basket)
            lines.append(f"k = {k:g}: {'shock' if shock else 'no shock'}"
                         + (f", {'AI-led' if ai_led else 'broad'}" if shock else ""))
        (wa / "worked_example.txt").write_text("\n".join(lines) + "\n")
        print("\n".join(lines))

    h = tests[(tests.k == HEADLINE_K) & (tests.series == "basket")]
    print(h[["view", "side", "per_year_before", "per_year_after", "p_value"]].round(3).to_string(index=False))
    print("Wrote", wa, wb, figs / "fig_5_1_shock_counts.png", sep="\n  ")


if __name__ == "__main__":
    main()
