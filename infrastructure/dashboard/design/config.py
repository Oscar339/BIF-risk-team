"""Settings shared by the data pull and the PDF builder. Change fund set-up and limits here."""
from __future__ import annotations

import datetime as dt
import os
from pathlib import Path

DASHBOARD_DIR = Path(__file__).resolve().parents[1]  # infrastructure/dashboard (code and design)
REPO_DIR = DASHBOARD_DIR.parents[1]
REPORTS_DIR = REPO_DIR / "reports"  # one folder per publication: reports/report0, reports/report1, ...
DESIGN_DIR = DASHBOARD_DIR / "design"
PREVIEW_DIR = DESIGN_DIR / "preview"
HISTORY_FILE = REPORTS_DIR / "metrics_history.csv"  # gitignored; rebuilt from the report folders on every build


def _find_shared() -> Path | None:
    """The shared OneDrive folder BIF-risk-team-shared-data (raw Bloomberg, fund capital, report documents).
    Set the BIF_SHARED environment variable to point at it; otherwise the usual OneDrive places are tried."""
    if os.environ.get("BIF_SHARED"):
        return Path(os.environ["BIF_SHARED"]).expanduser()
    name = "BIF-risk-team-shared-data"
    roots = [REPO_DIR.parent]
    for var in ("OneDriveCommercial", "OneDrive"):  # Windows; a "shortcut to My files" lands in the OneDrive root
        if os.environ.get(var):
            roots += [Path(os.environ[var]), Path(os.environ[var]) / "Documents"]
    roots += sorted((Path.home() / "Library" / "CloudStorage").glob("OneDrive*"))  # Mac
    roots += [r / "Documents" for r in roots if r.name.startswith("OneDrive")]
    return next((r / name for r in roots if (r / name).is_dir()), None)


SHARED_DIR = _find_shared()  # None if not found (the pull still works; it just can't copy results there)
FUND_DIR = SHARED_DIR / "fund" if SHARED_DIR else None  # fund_capital.csv / fund_cash.csv (never in git)

# Fund capital (date,amount): the start capital, plus a row for any later top-up (+) or withdrawal (-).
# NAV = capital + P&L since inception, and cash = NAV - holdings. Kept in OneDrive, never git.
# Used ahead of the cash file below. The first file that exists is used.
CAPITAL_FILES = [p for p in (FUND_DIR and FUND_DIR / "fund_capital.csv", DASHBOARD_DIR / "data" / "fund_capital.csv") if p]

# Fund cash balances (date,cash; one row whenever cash changes). Kept in OneDrive, never git.
# The first file that exists is used.
CASH_FILES = [p for p in (FUND_DIR and FUND_DIR / "fund_cash.csv", DASHBOARD_DIR / "data" / "fund_cash.csv") if p]

# Team for positions PORT holds outside any sleeve (security,team; e.g. a team whose sleeve doesn't exist yet).
# Applied when the PDF is built, to rows that would otherwise show as "Unallocated". Names holdings, so it is
# kept in OneDrive (shared folder fund/), never git. The first file that exists is used.
TEAM_OVERRIDE_FILES = [p for p in (FUND_DIR and FUND_DIR / "team_overrides.csv",
                                   DASHBOARD_DIR / "data" / "team_overrides.csv") if p]

# ---------------------------------------------------------------- portfolio (Bloomberg PORT)
# These PORT portfolios belong to the BIF Bloomberg account that created them. Whoever runs the pull must be
# able to see them in PORT on their own Terminal (the owner shares them in PRTU); check_bloomberg.py tests this.
FUND = "U15794802-9231"  # BIF Portfolio 2026/27:All
SLEEVES = {  # member sleeves, from PRTU
    "U15794802-9236": "A. Jeffery",
    "U15794802-9232": "C. Hook",
    "U15794802-9237": "F. Howe",
    "U15794802-9307": "G. Smith",
    "U15794802-9233": "J. Wilczewski",
    "U15794802-9235": "L. Fowler",
    "U15794802-9234": "M. Yadukha",
    "U15794802-9238": "S. Dominguez",
    "U15794802-9308": "Y. Atasay",
}
# Sleeve -> investment team. CIO and Chairman sleeves are not sector teams and show as extra rows.
# TODO: add the Financials sleeve (J. Heyworth) here and to SLEEVES once it exists in PORT.
SLEEVE_TEAMS = {
    "U15794802-9236": "Consumer",
    "U15794802-9232": "CIO",
    "U15794802-9237": "Special Situations",
    "U15794802-9307": "TMT",
    "U15794802-9233": "Industrials",
    "U15794802-9235": "Materials",
    "U15794802-9234": "Healthcare",
    "U15794802-9238": "Chairman",
    "U15794802-9308": "Energy & Utilities",
}
REPORT_TEAMS = ["Financials", "Healthcare", "Industrials", "Consumer", "Materials",
                "Energy & Utilities", "Special Situations", "TMT"]  # always shown, in this order
INCEPTION = dt.date(2026, 10, 1)  # first date to look for holdings (drawdown starts here)

# ---------------------------------------------------------------- market data
BASE_CCY = "GBP"
HISTORY_YEARS = 5  # price history for VaR/ES and regressions
BENCHMARK = "MXWO Index"  # MSCI World (price), used for beta and factor regressions
BENCHMARK_TR = "NDDUWI Index"  # MSCI World net total return
FACTORS = {  # MSCI World factor indices; exposure is to (factor index - MSCI World)
    "value": "M1WO000V Index",
    "momentum": "M1WOMOM Index",
    "quality": "M1WOQU Index",
    "min_vol": "M1WOMVOL Index",
    "small_cap": "M1WOSC Index",
}
YIELDS = {"USGG10YR Index": "us_10y", "GUKG10 Index": "uk_10y"}  # for rates sensitivities

# ---------------------------------------------------------------- method
TRADING_DAYS = 252
COV_WINDOW = 252  # daily returns for ex-ante vol and risk contribution
BETA_WEEKS = 104  # weekly returns for beta / factor / rates regressions
MIN_WEEKS = 26
VAR_CONF = 0.99
VAR_WINDOW = 5  # component VaR: average position P&L over 2*5+1 scenarios around the VaR day
MIN_DAYS_FOR_STATS = 60  # below this, drawdown is flagged as indicative

# ---------------------------------------------------------------- mandate limits
# From "BIF Fund & Investment Strategy 2026/27" (portfolio construction table). Update here if the policy changes.
# Capital is split equally across the 8 sector teams, so a team's NAV = fund NAV x TEAM_NAV_SHARE.
# Weights may be changed during the year: if so, make this per team.
TEAM_NAV_SHARE = 1 / 8
# {metric: (min, max)}, None = no bound. Team metrics show the team furthest outside the range.
LIMITS: dict[str, tuple[float | None, float | None]] = {
    "short_pct_nav": (None, 20),  # short exposure max 20% of NAV
    "cash_pct_nav": (5, 10),  # cash about 5-10% of NAV (recommended)
    "team_position_pct_team_nav": (5, 20),  # each position 5-20% of its sector team's NAV
    "team_names": (5, 10),  # 5-10 active names per sector team
}
GUIDES = {"cash_pct_nav"}  # recommended, not a rule: outside the range shows "Outside", not "Breach"
LIMIT_LABELS = {"short_pct_nav": "Short % NAV", "cash_pct_nav": "Cash % NAV (guide)",
                "team_position_pct_team_nav": "Position % team NAV", "team_names": "Names per team"}
# Policy rules not checked automatically: market cap (nothing below $100M; below $500M needs Risk and CIO
# review), max 30% in one subsector or theme, Sharpe ratio target above 1.0, emerging-markets FX/liquidity plan.

# ---------------------------------------------------------------- headline tiles
# (summary key, label, value format, delta unit, risk sense) where risk sense says which way is MORE risk:
#   "up"   higher = more risk     "abs"  further from zero = more risk     "down"  lower = more risk
TILES = [
    ("var_99_pct_nav", "1-day VaR 99", "{:.2f}%", "pp", "up"),
    ("es_99_pct_nav", "1-day ES 99", "{:.2f}%", "pp", "up"),
    ("ex_ante_vol_pct", "Ex-ante volatility", "{:.1f}%", "pp", "up"),
    ("beta", "Beta to MSCI World", "{:.2f}", "", "abs"),
    ("gross_pct_nav", "Gross exposure", "{:.1f}%", "pp", "up"),
    ("net_pct_nav", "Net exposure", "{:+.1f}%", "pp", "abs"),
    ("largest_position_pct_nav", "Largest position", "{:.1f}%", "pp", "up"),
    ("current_drawdown_pct", "Drawdown from peak", "{:.1f}%", "pp", "down"),
]
