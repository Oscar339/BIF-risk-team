"""Bloomberg pull for report 0 sections 4-6 (shock definition, frequency, effects). Run on a Bloomberg PC, Terminal logged in.

Writes to BIF_SHARED/report0/bloomberg/ (dated files, never overwritten) and adds a row per file
to the Bloomberg log there:
  basket_tr_<YYYYMMDD>.csv      TOT_RETURN_INDEX_GROSS_DVDS, daily from 2 Jan 2019, one column per ticker
  basket_mcap_<YYYYMMDD>.csv    CUR_MKT_CAP (USD mn), daily, one column per ticker
  spx_<YYYYMMDD>.csv            SPXT Index PX_LAST (S&P 500 total return) and SPX Index CUR_MKT_CAP
  spx_members_<YYYYMMDD>.csv    SPX Index INDX_MEMBERS today (to update the membership history)
  nvda_earnings_<YYYYMMDD>.csv  NVDA US Equity EARN_ANN_DT_TIME_HIST_WITH_EPS (earnings dates)
Only with --extras (old section 2.5, dropped on 1 Dec), since 2020:
  hyperscaler_capex_<YYYYMMDD>.csv  CAPITAL_EXPEND, quarterly, the hyperscaler side of the basket
  short_interest_<YYYYMMDD>.csv     SHORT_INT and SHORT_INT_RATIO (days to cover), monthly, all stocks
  etf_flows_<YYYYMMDD>.csv          FUND_FLOW (USD mn), daily, SPY, QQQ and SMH (sum by month later)
Tickers: the AI names in ../basket.csv (both sides, US listings), GOOG, SPY, and the six names Alex is adding;
the 20 control names only with --controls.

Kept small, as the 1 Dec analyst instructions ask: 7 API requests, data from 2019 (history before that
comes from CRSP). Run once; if Bloomberg returns a LIMIT error, stop and don't retry.

Run:  python bloomberg_pull_team2.py --smoke   # one security, one week: checks the connection
      python bloomberg_pull_team2.py           # the pull, 2 Jan 2019 to yesterday
"""
import argparse
import datetime as dt
import getpass
from pathlib import Path

import pandas as pd

import shocks as S

START = dt.date(2019, 1, 1)   # small pull (Analyst instructions, 1 Dec): 2020+ counts need a 250-day lookback;
                              # 2010-24 history comes from CRSP
EXTRA = ["GOOG", "SPY",                                   # Alphabet class C (removed from the benchmark); S&P check
         "AMKR", "SMCI", "DELL", "CLS", "CRWV", "GEV"]   # names Alex is adding to basket.csv
FROM_2020 = dt.date(2020, 1, 1)  # section 2.5 data
ETFS = ["SPY", "QQQ", "SMH"]     # S&P 500, Nasdaq 100, semiconductors
BATCH = 10                       # securities per historical request


def tickers(controls=False):
    """AI names (both sides) + EXTRA; the 20 control names only with --controls."""
    b = pd.read_csv(S.BASKET)
    us = b[~b.notes.fillna("").str.contains("weekly", case=False)]
    if not controls:
        us = us[us.side != "control"]
    return list(dict.fromkeys(us.ticker.tolist() + EXTRA))


def bbg(t):
    return t if t.endswith((" Index", " Equity")) else f"{t} US Equity"


def responses(session):
    import blpapi
    while True:
        ev = session.nextEvent(500)
        if ev.eventType() not in (blpapi.Event.PARTIAL_RESPONSE, blpapi.Event.RESPONSE):
            continue
        for msg in ev:
            if msg.hasElement("responseError"):
                raise SystemExit(f"Bloomberg error, stopping (don't retry in a loop): {msg.getElement('responseError')}")
            yield msg
        if ev.eventType() == blpapi.Event.RESPONSE:
            return


def history(session, secs, fields, start, end, periodicity="DAILY"):
    """{field: DataFrame(date x security)} from one HistoricalDataRequest."""
    req = session.getService("//blp/refdata").createRequest("HistoricalDataRequest")
    for s in secs:
        req.append("securities", s)
    for f in fields:
        req.append("fields", f)
    req.set("startDate", start.strftime("%Y%m%d"))
    req.set("endDate", end.strftime("%Y%m%d"))
    req.set("periodicitySelection", periodicity)
    session.sendRequest(req)
    rows = []
    for msg in responses(session):
        sd = msg.getElement("securityData")
        sec = sd.getElementAsString("security")
        if sd.hasElement("securityError"):
            print(f"  {sec}: security error, skipped ({sd.getElement('securityError')})")
            continue
        for r in sd.getElement("fieldData").values():
            row = {"date": r.getElementAsDatetime("date"), "security": sec}
            row.update({f: r.getElementValue(f) for f in fields if r.hasElement(f)})
            rows.append(row)
    d = pd.DataFrame(rows)
    return {f: d.pivot(index="date", columns="security", values=f) if f in d else pd.DataFrame() for f in fields}


def long_table(parts, fields, rename):
    """Stack {field: date x security} parts into rows of date, ticker, field1, field2, ..."""
    cols = []
    for f in fields:
        w = pd.concat([p[f] for p in parts if len(p[f])], axis=1).rename(columns=rename)
        cols.append(w.stack().rename(f))
    t = pd.concat(cols, axis=1).reset_index()
    t.columns = ["date", "ticker"] + fields
    return t.sort_values(["ticker", "date"])


def bulk(session, sec, field):
    """Rows of a bulk reference field as a DataFrame."""
    req = session.getService("//blp/refdata").createRequest("ReferenceDataRequest")
    req.append("securities", sec)
    req.append("fields", field)
    session.sendRequest(req)
    rows = []
    for msg in responses(session):
        for sd in msg.getElement("securityData").values():
            fd = sd.getElement("fieldData")
            if fd.hasElement(field):
                for item in fd.getElement(field).values():
                    rows.append({str(e.name()): e.getValueAsString() for e in item.elements()})
    return pd.DataFrame(rows)


def log_rows(folder, rows):
    log = folder / "Bloomberg log.xlsx"
    if not log.exists():
        print(f"No {log.name}: add these rows by hand:", *rows, sep="\n  ")
        return
    try:
        import openpyxl
        wb = openpyxl.load_workbook(log)
        for r in rows:
            wb.active.append(r)
        wb.save(log)
        print(f"Logged {len(rows)} files in {log.name}")
    except Exception as e:  # noqa: BLE001 (usually: the log is open in Excel)
        print(f"Couldn't write to {log.name} ({e}). Add these rows by hand:", *rows, sep="\n  ")


def main():
    import blpapi
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--end", type=lambda s: dt.date.fromisoformat(s), default=dt.date.today() - dt.timedelta(days=1))
    ap.add_argument("--out", type=Path, help="default BIF_SHARED/report0/bloomberg")
    ap.add_argument("--controls", action="store_true", help="also the 20 control names")
    ap.add_argument("--extras", action="store_true", help="also capex, short interest and ETF flows (old section 2.5)")
    a = ap.parse_args()

    session = blpapi.Session()
    if not session.start() or not session.openService("//blp/refdata"):
        raise SystemExit("Could not connect to Bloomberg: is the Terminal open and logged in on this PC?")
    if a.smoke:
        h = history(session, ["NVDA US Equity"], ["TOT_RETURN_INDEX_GROSS_DVDS", "CUR_MKT_CAP"],
                    a.end - dt.timedelta(days=7), a.end)
        print(pd.concat(h, axis=1).tail())
        print("Smoke test OK" if len(h["CUR_MKT_CAP"]) else "No data came back: check the Terminal")
        session.stop()
        return

    out = a.out or S.shared_report0() / "bloomberg"
    out.mkdir(parents=True, exist_ok=True)
    stamp = dt.date.today().strftime("%Y%m%d")
    names = tickers(a.controls)
    secs = [bbg(t) for t in names]
    keys = ("basket_tr", "basket_mcap", "spx", "spx_members", "nvda_earnings") + (
        ("hyperscaler_capex", "short_interest", "etf_flows") if a.extras else ())
    files = {k: out / f"{k}_{stamp}.csv" for k in keys}
    clash = [f.name for f in files.values() if f.exists()]
    if clash:
        raise SystemExit(f"Already pulled today: {clash}. Files are never overwritten.")

    n_req, parts = 0, []
    for i in range(0, len(secs), BATCH):
        parts.append(history(session, secs[i:i + BATCH], ["TOT_RETURN_INDEX_GROSS_DVDS", "CUR_MKT_CAP"], START, a.end))
        n_req += 1
        print(f"  prices: {min(i + BATCH, len(secs))}/{len(secs)} securities")
    rename = dict(zip(secs, names))
    for field, key in (("TOT_RETURN_INDEX_GROSS_DVDS", "basket_tr"), ("CUR_MKT_CAP", "basket_mcap")):
        w = pd.concat([p[field] for p in parts], axis=1).rename(columns=rename).sort_index()
        w.index.name = "date"
        w.reindex(columns=[n for n in names if n in w]).to_csv(files[key])

    spxt = history(session, ["SPXT Index"], ["PX_LAST"], START, a.end)["PX_LAST"]
    spxc = history(session, ["SPX Index"], ["CUR_MKT_CAP"], START, a.end)["CUR_MKT_CAP"]
    n_req += 2
    spx = pd.DataFrame({"SPXT": spxt.iloc[:, 0], "SPX_MCAP": spxc.iloc[:, 0]})
    spx.index.name = "date"
    spx.to_csv(files["spx"])

    bulk(session, "SPX Index", "INDX_MEMBERS").to_csv(files["spx_members"], index=False)
    bulk(session, "NVDA US Equity", "EARN_ANN_DT_TIME_HIST_WITH_EPS").to_csv(files["nvda_earnings"], index=False)
    n_req += 2

    if a.extras:   # old section 2.5 (why it happens); not in the 1 Dec instructions
        hyper = pd.read_csv(S.BASKET).query("side == 'hyperscaler'").ticker.tolist()
        hs = [bbg(t) for t in hyper]
        cap = history(session, hs, ["CAPITAL_EXPEND"], FROM_2020, a.end, "QUARTERLY")
        long_table([cap], ["CAPITAL_EXPEND"], dict(zip(hs, hyper))).to_csv(files["hyperscaler_capex"], index=False)
        stocks = [t for t in names if t not in ("SPY", "RSP")]
        ss = [bbg(t) for t in stocks]
        si = [history(session, ss[i:i + BATCH], ["SHORT_INT", "SHORT_INT_RATIO"], FROM_2020, a.end, "MONTHLY")
              for i in range(0, len(ss), BATCH)]
        long_table(si, ["SHORT_INT", "SHORT_INT_RATIO"], dict(zip(ss, stocks))).to_csv(files["short_interest"], index=False)
        es = [bbg(t) for t in ETFS]
        fl = history(session, es, ["FUND_FLOW"], FROM_2020, a.end)["FUND_FLOW"].rename(columns=dict(zip(es, ETFS)))
        fl.index.name = "date"
        fl.to_csv(files["etf_flows"])
        n_req += 2 + len(si)
    session.stop()

    who, today = getpass.getuser(), str(dt.date.today())
    what = {"basket_tr": (f"Daily total return index, AI basket names + {', '.join(EXTRA)}, {START} to {a.end}", "TOT_RETURN_INDEX_GROSS_DVDS (BDH)"),
            "basket_mcap": ("Daily market cap (USD mn), same tickers", "CUR_MKT_CAP (BDH)"),
            "spx": ("S&P 500 total return index and market cap, daily", "SPXT Index PX_LAST; SPX Index CUR_MKT_CAP (BDH)"),
            "spx_members": ("S&P 500 members today", "SPX Index INDX_MEMBERS (BDS)"),
            "nvda_earnings": ("Nvidia earnings announcement dates", "NVDA US Equity EARN_ANN_DT_TIME_HIST_WITH_EPS (BDS)"),
            "hyperscaler_capex": ("Hyperscaler capital expenditure, quarterly since 2020", "CAPITAL_EXPEND (BDH, quarterly)"),
            "short_interest": ("Short interest and days to cover, monthly since 2020, all basket stocks", "SHORT_INT, SHORT_INT_RATIO (BDH, monthly)"),
            "etf_flows": ("Daily fund flows, SPY, QQQ, SMH, since 2020", "FUND_FLOW (BDH)")}
    log_rows(out, [[files[k].name, who, today, what[k][0], what[k][1], "s4, s5, s6 (Team 2)"] for k in files])
    print(f"Done: {n_req} Bloomberg requests. Files in {out}:", *[f.name for f in files.values()], sep="\n  ")


if __name__ == "__main__":
    main()
