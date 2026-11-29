"""Check this PC is ready for the Bloomberg pull, without pulling any portfolio data.

Usage (from the repo folder):
    python infrastructure/dashboard/check_bloomberg.py

Sends at most 2 tiny Bloomberg requests (one price, one PORT lookup) and prints a tick or a cross for
each step. pull_data.py runs the same checks first, so you only need this on its own when setting up.
Exits with code 1 if anything that would stop the pull fails.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

OK, BAD, NOTE = "  [ok]  ", "  [FAIL]", "  [note]"


def run_checks(bloomberg: bool = True) -> bool:
    """Print one line per check. Returns False if the pull cannot run."""
    ok = True
    print("Checking this PC for the Bloomberg pull:")

    if sys.version_info < (3, 10):
        print(f"{BAD} Python {sys.version.split()[0]}: need 3.10 or newer (3.13 recommended)")
        return False
    print(f"{OK} Python {sys.version.split()[0]} ({sys.executable})")

    missing = [m for m in ("numpy", "pandas", "scipy", "statsmodels", "matplotlib", "openpyxl")
               if importlib.util.find_spec(m) is None]
    if missing:
        print(f"{BAD} Missing packages: {', '.join(missing)}. Run setup_bloomberg_pc.bat (RUNBOOK.md step 2).")
        return False
    print(f"{OK} Python packages installed")

    from design import config as C
    from design import page as P

    if P.find_browser():
        print(f"{OK} Edge/Chrome found (for the PDF)")
    else:
        print(f"{NOTE} No Edge or Chrome found: data will be saved but the PDF won't be printed")
    if C.SHARED_DIR:
        print(f"{OK} Shared OneDrive folder: {C.SHARED_DIR}")
    else:
        print(f"{NOTE} Shared OneDrive folder BIF-risk-team-shared-data not found: results stay in this folder only. "
              "Add the shared folder to your OneDrive (RUNBOOK.md step 1) or set BIF_SHARED.")
    cap = next((f for f in C.CAPITAL_FILES if f.exists()), None)
    if cap:
        print(f"{OK} Fund capital file: {cap}")
    else:
        print(f"{NOTE} No fund_capital.csv in the shared folder's fund/: % of NAV figures will use a proxy "
              "unless you pass --nav")

    if not bloomberg:
        return ok
    if importlib.util.find_spec("blpapi") is None:
        print(f"{BAD} blpapi not installed. Run setup_bloomberg_pc.bat (RUNBOOK.md step 2).")
        return False
    from design.bloomberg import Bloomberg, BloombergBlocked

    try:
        bbg = Bloomberg()
    except Exception as e:  # noqa: BLE001
        print(f"{BAD} {e}")
        return False
    with bbg:
        print(f"{OK} Connected to the Bloomberg Terminal")
        try:
            px = bbg.reference([C.BENCHMARK], ["PX_LAST"])
            if px.empty or px["PX_LAST"].isna().all():
                print(f"{BAD} Connected, but no price came back for {C.BENCHMARK}: {bbg.warnings}")
                return False
            print(f"{OK} Market data works ({C.BENCHMARK} price received)")
            hold = bbg.portfolio([C.FUND], "PORTFOLIO_MPOSITION", as_of=dt.date.today())
        except BloombergBlocked as e:
            print(f"{BAD} {e}")
            return False
        if hold.empty:
            print(f"{BAD} Can't see the BIF portfolio {C.FUND} in PORT from this login.")
            print("         Ask the portfolio owner to share it (and the team sleeves) with you in PRTU, then check it")
            print(f"         opens in PORT on this Terminal. Bloomberg said: {bbg.warnings or 'no holdings returned'}")
            return False
        print(f"{OK} BIF portfolio visible in PORT ({len(hold)} positions)")
    return ok


if __name__ == "__main__":
    good = run_checks()
    print("\nReady: run the pull." if good else "\nNot ready: fix the [FAIL] line above, then run this again.")
    sys.exit(0 if good else 1)
