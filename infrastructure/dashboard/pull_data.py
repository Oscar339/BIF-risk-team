"""Step 1: pull the data for one risk dashboard report from Bloomberg, then build its PDF.

Run on a Bloomberg PC with the Terminal open and logged in.

Running it for someone else? Follow RUNBOOK.md (or double-click run_pull.bat on Windows).

Usage (from the repo folder):
    python infrastructure/dashboard/pull_data.py 0                      # report0, as of today
    python infrastructure/dashboard/pull_data.py 0 --as-of 2026-11-30   # month-end data, pulled later
    python infrastructure/dashboard/pull_data.py 1 --nav 3000000
    python infrastructure/dashboard/pull_data.py 1 --force              # re-pull a report that already has data

It checks the PC first (same checks as check_bloomberg.py) and stops with a clear message if Bloomberg
isn't connected, the BIF portfolio isn't visible, or Bloomberg has blocked the login.

Pulls only what the dashboard page uses: current fund and sleeve holdings, daily holdings since
inception (for drawdown), GBP prices for the holdings, MSCI World and its factor indices, and
US/UK 10y yields. Writes reportN/data/ (gitignored, contains holdings), creates
reportN/commentary.md if needed and builds the PDF.

NAV: PORT holds no cash, so NAV = start capital + P&L from fund/fund_capital.csv in the shared OneDrive
folder (or holdings + cash from fund/fund_cash.csv, or --nav). With none, % of NAV figures use gross market
value (flagged on the page).

Bloomberg flags bulk or repeated downloads (Help Desk H#1345039245), so the pull keeps its footprint small:
holdings snapshots (weekly by default, one request each) and 5-year price/yield history are saved in data/
(holdings_history.csv, prices.csv, yields.csv) and reused, so later pulls request only what's new.

When the shared OneDrive folder is found, the data and PDF are copied to
BIF-risk-team-shared-data/report<N>/dashboard/ and a row is added to that report's Bloomberg log.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import math
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from design import config as C  # noqa: E402
from design import page as P  # noqa: E402
from design import risk as R  # noqa: E402


def load_cash(warnings: list[str]) -> pd.Series | None:
    """Fund cash by date (date,cash). Each row holds until the next."""
    f = next((p for p in C.CASH_FILES if p.exists()), None)
    if f is None:
        warnings.append("No fund_cash.csv found: NAV excludes cash")
        return None
    df = pd.read_csv(f)
    if df.empty:
        warnings.append(f"{f} is empty: NAV excludes cash")
        return None
    df["date"] = pd.to_datetime(df["date"], dayfirst=True)
    df["cash"] = pd.to_numeric(df["cash"].astype(str).str.replace(",", ""), errors="coerce")
    print(f"Cash from {f}")
    return df.dropna().groupby("date")["cash"].last().sort_index()


def load_capital() -> pd.Series | None:
    """Capital paid into the fund by date (date,amount)."""
    f = next((p for p in C.CAPITAL_FILES if p.exists()), None)
    if f is None:
        return None
    df = pd.read_csv(f)
    if df.empty:
        return None
    df["date"] = pd.to_datetime(df["date"], dayfirst=True)
    df["amount"] = pd.to_numeric(df["amount"].astype(str).str.replace(",", ""), errors="coerce")
    print(f"Capital from {f}")
    return df.dropna().groupby("date")["amount"].sum().sort_index()


def team_split(current: pd.DataFrame, fund: pd.DataFrame) -> pd.DataFrame:
    """Each fund position split across the teams whose sleeves hold it (by share of position).
    Anything not in a sleeve is 'Unallocated'. Returns security, team, share."""
    sl = current[current["port_id"].isin(C.SLEEVES)].copy()
    sl["team"] = sl["port_id"].map(lambda p: C.SLEEVE_TEAMS.get(p) or "Unassigned")
    sl = sl.groupby(["security", "team"], as_index=False)["position"].sum()
    sl["share"] = sl["position"] / sl["security"].map(fund["position"])
    sl = sl[sl["security"].isin(fund.index)]
    rest = 1 - sl.groupby("security")["share"].sum().reindex(fund.index).fillna(0.0)
    rest = rest[rest.abs() > 1e-6]
    un = pd.DataFrame({"security": rest.index, "team": "Unallocated", "share": rest.to_numpy()})
    return pd.concat([sl[["security", "team", "share"]], un], ignore_index=True)


def clean(v):
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) or math.isinf(v) else float(v)
    if isinstance(v, np.integer):
        return int(v)
    return v


HOLDINGS_FILE = "holdings_history.csv"
RECHECK_DAYS = 1  # always re-request the last cached snapshot, in case PORT was corrected after the event


def cached_holdings(as_of: dt.date) -> pd.DataFrame:
    """Daily fund holdings already pulled by earlier reports (repo copies and shared-folder copies)."""
    files = list(C.REPORTS_DIR.glob(f"report*/data/{HOLDINGS_FILE}"))
    if C.SHARED_DIR:
        files += list(C.SHARED_DIR.glob(f"report*/dashboard/data/{HOLDINGS_FILE}"))
    frames = [pd.read_csv(f, parse_dates=["date"]) for f in files]
    frames = [f for f in frames if not f.empty and f["port_id"].eq(C.FUND).any()]
    if not frames:
        return pd.DataFrame(columns=["date", "port_id", "security", "position"])
    h = pd.concat(frames, ignore_index=True)
    h = h[(h["port_id"] == C.FUND) & (h["date"] <= pd.Timestamp(as_of))]
    # one copy per date: the most complete file wins
    return h.drop_duplicates(["date", "port_id", "security"], keep="last")


def holdings_since_inception(bbg, as_of: dt.date) -> pd.DataFrame:
    """Holdings snapshots from INCEPTION to as_of (see C.HOLDINGS_EVERY), requesting only the dates not cached."""
    days = pd.DatetimeIndex(sorted(set(pd.date_range(C.INCEPTION, as_of, freq=C.HOLDINGS_EVERY))
                                   | {pd.Timestamp(C.INCEPTION), pd.Timestamp(as_of)}))
    days = days[days.dayofweek < 5]
    cache = cached_holdings(as_of)
    have = sorted(set(cache["date"]))
    keep = set(have[:-RECHECK_DAYS]) if len(have) > RECHECK_DAYS else set()
    todo = [d for d in days if d not in keep]
    print(f"Pulling holdings snapshots since {C.INCEPTION} (for drawdown): {len(todo)} dates to request, "
          f"{len(keep)} reused from earlier pulls...")
    new, _ = bbg.holdings_history([C.FUND], C.INCEPTION, as_of, dates=todo) if todo else (cache.iloc[:0], None)
    old = cache[cache["date"].isin(keep)]
    return pd.concat([old, new], ignore_index=True).sort_values(["date", "security"]).reset_index(drop=True)


PRICES_FILE, YIELDS_FILE = "prices.csv", "yields.csv"
OVERLAP_DAYS = 10  # re-request this many days before the cached end, and check they still match
MATCH_TOL = 0.005  # a cached price differing by more than 0.5% (split, restatement) -> re-request full history


def cached_series(name: str) -> pd.DataFrame:
    """Wide date x security history saved by earlier pulls (newest file wins where they overlap).
    Also reads BIF-risk-team-shared-data/bloomberg-cache/<name>, for seeding the cache from an older pull."""
    files = list(C.REPORTS_DIR.glob(f"report*/data/{name}"))
    if C.SHARED_DIR:
        files += list(C.SHARED_DIR.glob(f"report*/dashboard/data/{name}"))
        files += list(C.SHARED_DIR.glob(f"bloomberg-cache/{name}"))
    out = pd.DataFrame()
    for f in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True):
        df = pd.read_csv(f, index_col=0, parse_dates=True)
        out = df if out.empty else out.combine_first(df)
    return out.sort_index()


def history_with_cache(bbg, secs: list[str], start: dt.date, end: dt.date, cache: pd.DataFrame, label: str,
                       currency: str | None = None) -> pd.DataFrame:
    """PX_LAST history for secs as a wide frame, requesting only what the cache doesn't already cover.
    Securities with cache back to `start` get only the last few weeks; the rest get full history."""
    start_ts = pd.Timestamp(start)
    inc_from, full = {}, []
    for s in secs:
        col = cache[s].dropna() if s in cache else pd.Series(dtype=float)
        if len(col) and col.index[0] <= start_ts + pd.Timedelta(days=7) and col.index[-1] >= start_ts:
            inc_from[s] = col.index[-1] - pd.Timedelta(days=OVERLAP_DAYS)
        else:
            full.append(s)
    frames = []
    if inc_from:
        since = min(inc_from.values()).date()
        print(f"Pulling {label}: {len(inc_from)} from {since} (rest cached), {len(full)} with full history...")
        new = bbg.history(list(inc_from), ["PX_LAST"], since, end, currency=currency)
        new = new.pivot(index="date", columns="security", values="PX_LAST")
        for s in list(inc_from):
            both = pd.concat([cache[s], new.get(s)], axis=1, keys=["old", "new"]).dropna()
            if new.get(s) is None or both.empty or ((both["new"] / both["old"] - 1).abs() > MATCH_TOL).any():
                full.append(s)  # cache no longer matches Bloomberg (or no overlap): take full history
                del inc_from[s]
        if inc_from:
            old = cache[list(inc_from)]
            frames.append(new[list(inc_from)].combine_first(old.loc[old.index >= start_ts]))
    else:
        print(f"Pulling {label}: {len(full)} with full history...")
    if full:
        if inc_from:
            print(f"  ...{len(full)} need full history: {', '.join(full)}")
        px = bbg.history(full, ["PX_LAST"], start, end, currency=currency)
        frames.append(px.pivot(index="date", columns="security", values="PX_LAST"))
    out = pd.concat(frames, axis=1).sort_index() if frames else pd.DataFrame()
    return out.loc[(out.index >= start_ts) & (out.index <= pd.Timestamp(end))]


def share_results(n: int, data: Path, as_of: dt.date, requests: int) -> Path | None:
    """Copy data + PDF to the shared OneDrive folder and add a row to its Bloomberg log."""
    if not C.SHARED_DIR:
        print("Shared OneDrive folder not found: send the data folder above to the report owner yourself.")
        return None
    dest = C.SHARED_DIR / f"report{n}" / "dashboard"
    if (dest / "data").exists():
        old = dest / f"data_replaced_{dt.datetime.now():%Y%m%d_%H%M}"
        (dest / "data").rename(old)
        print(f"Earlier shared data kept in {old}")
    shutil.copytree(data, dest / "data")
    for f in P.report_dir(n).glob(f"risk_dashboard_report{n}.*"):
        shutil.copy2(f, dest / f.name)
    print(f"Shared:     {dest}")
    log = C.SHARED_DIR / f"report{n}" / "bloomberg" / "Bloomberg log.xlsx"
    if log.exists():
        try:
            import openpyxl

            wb = openpyxl.load_workbook(log)
            wb.active.append([f"report{n}/dashboard/data/", getpass.getuser(), str(dt.date.today()),
                              f"Risk dashboard pull as of {as_of} ({requests} API requests)",
                              "PORT holdings (PORTFOLIO_DATA, PORTFOLIO_MPOSITION), PX_LAST history", "Risk dashboard R1"])
            wb.save(log)
            print(f"Logged in:  {log}")
        except Exception as e:  # noqa: BLE001  (usually: the log is open in Excel)
            print(f"Couldn't add a row to {log.name} ({e}). Add one by hand: who, today's date, 'risk dashboard pull'.")
    return dest


def pull(n: int, nav: float | None = None, force: bool = False, as_of: dt.date | None = None) -> Path:
    from design.bloomberg import Bloomberg  # only needed here, so build_report.py works without blpapi

    data = P.report_dir(n) / "data"
    if (data / "summary.json").exists() and not force:
        raise SystemExit(f"{data} already has data. Use the next report number, or --force to re-pull this one.")
    today = as_of or dt.date.today()  # the "as of" date of the report; prices and holdings stop here
    if today > dt.date.today():
        raise SystemExit(f"--as-of {today} is in the future.")
    start = today - dt.timedelta(days=round(365.25 * C.HISTORY_YEARS))
    t0 = time.time()
    ccy = C.BASE_CCY

    with Bloomberg() as bbg:
        print("Pulling current holdings...")
        current = bbg.portfolio([C.FUND, *C.SLEEVES], "PORTFOLIO_DATA",
                                as_of=today if today < dt.date.today() else None)
        hist = holdings_since_inception(bbg, today)
        universe = sorted(set(current.loc[current["port_id"] == C.FUND, "security"]) | set(hist["security"]))
        if not universe:
            raise SystemExit(f"No holdings found for {C.FUND}. Bloomberg warnings: {bbg.warnings}")
        secs = universe + [C.BENCHMARK, C.BENCHMARK_TR, *C.FACTORS.values()]
        prices = history_with_cache(bbg, secs, start, today, cached_series(PRICES_FILE),
                                    f"{C.HISTORY_YEARS}y {ccy} prices ({len(universe)} holdings + MSCI World and factors)", ccy)
        y_cache = cached_series(YIELDS_FILE).rename(columns={v: k for k, v in C.YIELDS.items()})
        yields = history_with_cache(bbg, list(C.YIELDS), start, today, y_cache, "US/UK 10y yields")
        yields = yields.rename(columns=C.YIELDS)
        warnings = bbg.warnings
        requests = bbg.requests

    # Current fund positions (signed market value in base currency) and NAV
    fund = current[current["port_id"] == C.FUND].groupby("security")[["position", "market_value"]].sum()
    mv = (np.sign(fund["position"]) * fund["market_value"].abs()).rename("mv")
    fund_hist = hist[hist["port_id"] == C.FUND]
    capital = None if nav else load_capital()
    cash, cash_today = None, None
    if capital is not None and not fund_hist.empty:
        _, pnl, net, _ = R.fund_pnl(fund_hist, prices)
        nav_path = R.nav_from_capital(capital, pnl)
        cash = nav_path - net  # implied cash; drawdown then measures returns on NAV
        nav, nav_source = float(nav_path.iloc[-1]), "start capital + P&L since inception"
        cash_today = nav - float(mv.sum())
    else:
        if capital is not None:
            warnings.append("No holdings history: fund_capital.csv not used")
        cash = load_cash(warnings)
        if cash is not None and len(cash.loc[:pd.Timestamp(today)]):
            cash_today = float(cash.loc[:pd.Timestamp(today)].iloc[-1])
        if nav:
            nav_source = "user (--nav)"
        elif cash_today is not None:
            nav, nav_source = float(mv.sum() + cash_today), "holdings + cash"
        else:
            nav, nav_source = float(mv.abs().sum()), "proxy: gross market value (fill fund_capital.csv or pass --nav)"
            warnings.append("NAV not available: all % of NAV figures use gross market value")

    rets, wk = R.daily_returns(prices), R.weekly_returns(prices)
    factors, beta, port_wk = R.factor_exposures(mv, wk, nav)
    risk, share, pos_pnl, hist_pnl = R.risk_metrics(mv, rets, nav, warnings)
    summary = {
        "report": n, "as_of": str(today), "fund": C.FUND, "base_ccy": ccy, "nav": nav, "nav_source": nav_source,
        "cash": cash_today, **R.exposure(mv, nav), **R.concentration(mv, nav),
        "beta": float((mv * beta.reindex(mv.index)).sum() / nav),  # NAV-weighted stock betas to MSCI World
        **risk, **factors, **R.rates_sensitivity(port_wk, yields),
        **R.drawdown(fund_hist, prices, nav if nav_source.startswith("user") else None, cash, warnings),
    }
    summary = {k: clean(v) for k, v in summary.items()}

    split = team_split(current, fund)
    positions = split.assign(mv=split["security"].map(mv) * split["share"],
                             risk_share_pct=split["security"].map(share) * split["share"])

    data.mkdir(parents=True, exist_ok=True)
    hist.to_csv(data / HOLDINGS_FILE, index=False)  # reused by the next pull, so it only asks for new dates
    prices.to_csv(data / PRICES_FILE)  # likewise: next month only the new weeks are requested
    yields.to_csv(data / YIELDS_FILE)
    (data / "pull_log.txt").write_text(
        f"as_of: {today}\npulled_on: {dt.datetime.now():%Y-%m-%d %H:%M}\npulled_by: {getpass.getuser()}\n"
        f"bloomberg_requests: {requests}\nminutes: {(time.time() - t0) / 60:.1f}\n", encoding="utf-8")
    (data / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    positions[["security", "team", "mv", "risk_share_pct"]].to_csv(data / "positions.csv", index=False)
    R.var_contributions(pos_pnl).to_csv(data / "var_contribution.csv", index=False)
    hist_pnl.to_csv(data / "var_hist_pnl.csv")
    R.check_limits(summary, positions).to_csv(data / "limits.csv", index=False)
    (data / "warnings.txt").write_text("\n".join(warnings), encoding="utf-8")

    print(f"\nReport {n}, as of {today}. NAV £{nav:,.0f} ({nav_source})")
    print(f"Gross {summary['gross_pct_nav']:.1f}% | Net {summary['net_pct_nav']:+.1f}% | Beta {summary['beta']:.2f} | "
          f"Ex-ante vol {summary['ex_ante_vol_pct']:.1f}% | VaR99 {summary['var_99_pct_nav']:.2f}%")
    if warnings:
        print(f"{len(warnings)} warnings -> {data / 'warnings.txt'}")
    print(f"Bloomberg requests: {requests} in {(time.time() - t0) / 60:.1f} min")
    print(f"Data: {data}")
    return data, requests


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report", type=int, help="Report number, e.g. 0 for report0 (use the next unused number)")
    ap.add_argument("--nav", type=float, help="Fund NAV in GBP including cash (overrides fund_cash.csv)")
    ap.add_argument("--force", action="store_true", help="Overwrite this report's existing data")
    ap.add_argument("--as-of", type=dt.date.fromisoformat, metavar="YYYY-MM-DD",
                    help="Pull as of this past date (e.g. month-end) instead of today")
    ap.add_argument("--no-share", action="store_true", help="Don't copy results to the shared OneDrive folder")
    a = ap.parse_args()

    from check_bloomberg import run_checks  # noqa: E402
    from design.bloomberg import BloombergBlocked  # noqa: E402

    if a.as_of and a.as_of > dt.date.today():
        raise SystemExit(f"--as-of {a.as_of} is in the future.")
    if (P.report_dir(a.report) / "data" / "summary.json").exists() and not a.force:
        raise SystemExit(f"report{a.report} already has data. Use the next report number, or --force to re-pull it.")
    if not run_checks():
        raise SystemExit("\nStopped before pulling: fix the [FAIL] line above (see RUNBOOK.md, 'If something goes wrong').")
    print()
    try:
        data, requests = pull(a.report, a.nav, a.force, a.as_of)
    except BloombergBlocked as e:
        raise SystemExit(f"\n{e}") from None
    P.ensure_commentary(a.report)
    from build_report import build  # noqa: E402

    build(a.report)
    if not a.no_share:
        share_results(a.report, data, a.as_of or dt.date.today(), requests)
    print("\nDone. See RUNBOOK.md step 5 for what to send back.")
