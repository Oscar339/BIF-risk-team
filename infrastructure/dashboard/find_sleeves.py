"""Find which PORT sleeves exist and what each holds, in ONE Bloomberg request.

Use it when the dashboard shows positions as "Unallocated" or a sleeve comes back "Unknown/Invalid
Security": it tells you the sleeve IDs to put in design/config.py (SLEEVES / SLEEVE_TEAMS).

Usage (from the repo folder, Bloomberg Terminal open and logged in):
    python infrastructure/dashboard/find_sleeves.py --report 0 --as-of 2026-11-30

Asks PORT for the holdings (PORTFOLIO_MPOSITION) of every sleeve in config.py plus nearby IDs that
might be new sleeves, all in a single request. Prints, per portfolio found, how many positions it
holds and which of the report's "Unallocated" positions it holds. Holdings are written only to the
shared OneDrive folder (report<N>/dashboard/sleeve_check_<date>.csv), never to the repo.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd  # noqa: E402

from design import config as C  # noqa: E402

PREFIX, BASE = C.FUND.rsplit("-", 1)[0], int(C.FUND.rsplit("-", 1)[1])
# Sleeve IDs so far sit at FUND+1..+7 and 9307/9308: try the gaps and a few beyond each block.
NEARBY = [*range(BASE + 1, BASE + 15), *range(9300, 9316)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", type=int, default=0)
    ap.add_argument("--as-of", type=dt.date.fromisoformat, default=dt.date.today())
    a = ap.parse_args()

    ids = sorted({*C.SLEEVES, *(f"{PREFIX}-{i}" for i in NEARBY)} - {C.FUND})
    unalloc: set[str] = set()
    pos_file = C.SHARED_DIR / f"report{a.report}" / "dashboard" / "data" / "positions.csv" if C.SHARED_DIR else None
    if pos_file and pos_file.exists():
        p = pd.read_csv(pos_file)
        unalloc = set(p.loc[p["team"].isin(["Unallocated", "Unassigned"]), "security"])

    from design.bloomberg import Bloomberg, BloombergBlocked

    try:
        with Bloomberg() as bbg:
            h = bbg.portfolio(ids, "PORTFOLIO_MPOSITION", as_of=a.as_of)  # one request for all IDs
            warn, n = bbg.warnings, bbg.requests
    except BloombergBlocked as e:
        raise SystemExit(f"\n{e}") from None

    invalid = sorted(w.split(" ", 1)[0] for w in warn if "invalid" in w.lower())
    print(f"\nBloomberg requests: {n}. Portfolios checked: {len(ids)}, as of {a.as_of}.\n")
    rows = []
    for pid, g in (h.groupby("port_id") if not h.empty else []):
        held = set(g["security"])
        known = C.SLEEVES.get(pid)
        team = C.SLEEVE_TEAMS.get(pid, "")
        hits = sorted(held & unalloc)
        status = f"in config: {known} ({team})" if known else "NOT IN CONFIG"
        print(f"{pid}: {len(held):>3} positions  {status}" + (f"  holds {len(hits)} Unallocated: {', '.join(hits)}" if hits else ""))
        rows.append({"port_id": pid, "in_config": bool(known), "config_name": known or "", "config_team": team,
                     "n_positions": len(held), "unallocated_held": ";".join(hits), "all_positions": ";".join(sorted(held))})
    empty_cfg = [p for p in C.SLEEVES if p not in set(h.get("port_id", [])) and p not in invalid]
    for p in empty_cfg:
        print(f"{p}: valid but EMPTY on {a.as_of}  in config: {C.SLEEVES[p]} ({C.SLEEVE_TEAMS.get(p)})")
        rows.append({"port_id": p, "in_config": True, "config_name": C.SLEEVES[p], "config_team": C.SLEEVE_TEAMS.get(p),
                     "n_positions": 0, "unallocated_held": "", "all_positions": ""})
    bad_cfg = [p for p in C.SLEEVES if p in invalid]
    for p in bad_cfg:
        print(f"{p}: Unknown/Invalid for this login  in config: {C.SLEEVES[p]} ({C.SLEEVE_TEAMS.get(p)})")
        rows.append({"port_id": p, "in_config": True, "config_name": C.SLEEVES[p], "config_team": C.SLEEVE_TEAMS.get(p),
                     "n_positions": None, "unallocated_held": "", "all_positions": "INVALID"})
    if unalloc:
        found = set().union(*(set(r["unallocated_held"].split(";")) - {""} for r in rows)) if rows else set()
        left = sorted(unalloc - found)
        print(f"\nUnallocated in report{a.report}: {len(unalloc)}; held by a sleeve found here: {len(found)}; "
              f"in no sleeve: {', '.join(left) or 'none'}")
    if C.SHARED_DIR:
        out = C.SHARED_DIR / f"report{a.report}" / "dashboard" / f"sleeve_check_{dt.date.today():%Y%m%d}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(out, index=False)
        print(f"\nSaved (OneDrive only): {out}")


if __name__ == "__main__":
    main()
