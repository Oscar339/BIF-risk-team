# Running the Bloomberg pull (for anyone on the team)

This pulls the BIF portfolio and market data from Bloomberg and builds the risk dashboard PDF.
It takes about 15 minutes the first time (mostly setup) and about 5 minutes after that. You don't
need to know Python or git.

**Keep it small and run it once.** Bloomberg flags "download anomalies" (bulk downloads, many
function calls, automated or repeated pulls) and then blocks the API with `WORKFLOW_REVIEW_NEEDED`
until the 1st of the next month (Help Desk reference H#1345039245). So:

- Run the pull **once** per report, by hand, unless you are asked to re-run it. Never in a loop, never
  "just to try again" after an error, and never on another login to get round a block.
- The pull reuses everything earlier pulls saved (holdings snapshots, 5 years of prices and yields), so a
  normal monthly pull is about 15 small requests. A pull with nothing cached is still under 25, but it
  downloads 5 years of daily prices, so seed the cache when you can (see "For the report owner").
- If you get blocked, stop and tell the report owner. It clears on the 1st of the month.

## Before you start (the report owner does this once)

1. **Share the PORT portfolio.** In PRTU, share *BIF Portfolio 2026/27* and the team sleeve
   portfolios with the runner's Bloomberg login. The runner should then see them in `PORT`.
2. **Share the OneDrive folder** `BIF-risk-team-shared-data` with the runner, with edit access.
3. **Fund capital** is in `BIF-risk-team-shared-data/fund/fund_capital.csv` (`date,amount`, one row
   for the start capital and one per later top-up or withdrawal). It must never go on GitHub.
4. Tell the runner the **report number** and the **as-of date** (e.g. report `0`, as of `2026-11-30`).

## Steps for the runner

### 1. Get the files (once)

- **Code:** open https://github.com/Oscar339/BIF-risk-team, click **Code > Download ZIP**, and
  unzip it somewhere on the Bloomberg PC, e.g. `Documents\BIF-risk-team`. (If you use git, a
  `git clone` works the same.) Download a fresh ZIP each time you are asked to run a new report.
- **Shared folder:** open the OneDrive share link for `BIF-risk-team-shared-data` and choose
  **Add shortcut to My files**. Wait until it appears in File Explorer under your OneDrive.

### 2. Set up Python on this PC (once per PC)

In the unzipped folder, open `infrastructure\dashboard` and double-click
**`setup_bloomberg_pc.bat`**. It creates a Python environment in
`%LOCALAPPDATA%\envs\bif-risk-team` (outside OneDrive) and installs the packages and Bloomberg's
`blpapi`. It ends with `blpapi ... installed`.

University Bloomberg PCs differ: if it says Python is missing, install Python 3.13 (Company Portal
or python.org) and run it again. If you move to a different Bloomberg PC, run it again there.

### 3. Open the Bloomberg Terminal

Log in to the Terminal on the same PC and leave it open. Type `PORT` and check you can see
*BIF Portfolio 2026/27*. If you can't, stop and ask the report owner to share it (see above).

### 4. Run the pull

Double-click **`run_pull.bat`** (same folder). It:

1. **Checks the PC** and prints `[ok]` or `[FAIL]` for each step: Python, packages, the shared
   folder, the fund capital file, the Bloomberg connection, one test price, and whether your login
   can see the BIF portfolio. It stops at the first `[FAIL]` before pulling anything.
2. Asks for the **report number** and the **as-of date** you were given. Press Enter for today.
3. Pulls the data, builds the PDF, and copies both to the shared folder.

Leave the window open until it says **Done**. It ends with a few lines like:

```
Bloomberg requests: 87 in 4.2 min
PDF:        ...\reports\report0\risk_dashboard_report0.pdf
Shared:     ...\BIF-risk-team-shared-data\report0\dashboard
Logged in:  ...\BIF-risk-team-shared-data\report0\bloomberg\Bloomberg log.xlsx
Done.
```

You can also run it from a command prompt in the unzipped folder:

```
%LOCALAPPDATA%\envs\bif-risk-team\Scripts\python -W ignore::SyntaxWarning infrastructure\dashboard\check_bloomberg.py
%LOCALAPPDATA%\envs\bif-risk-team\Scripts\python -W ignore::SyntaxWarning infrastructure\dashboard\pull_data.py 0 --as-of 2026-11-30
```

### 5. Send it back

If the window printed a `Shared:` line, **you're done**: the data and PDF are in
`BIF-risk-team-shared-data\report<N>\dashboard\` and a row was added to that report's
`Bloomberg log.xlsx`. Message the report owner to say it's there, and copy the last ~10 lines of
the window (or say if there were warnings).

If there was no `Shared:` line (shared folder not found), copy the folder
`reports\report<N>\data` from the unzipped code folder into
`BIF-risk-team-shared-data\report<N>\dashboard\` yourself.

**Never** upload the data, the PDF or `fund_capital.csv` to GitHub, and don't email them: the
data is Bloomberg-licensed and contains the fund's holdings. OneDrive only.

## If something goes wrong

| What you see | What to do |
|---|---|
| `[FAIL] ... blocked API requests ... WORKFLOW_REVIEW_NEEDED` or `category LIMIT` | **Stop.** Bloomberg has flagged a download anomaly on this login. Don't run it again or on another login. It resets on the 1st of the month (Help Desk H#1345039245). Tell the report owner. |
| `[FAIL] Could not connect to Bloomberg on this PC` | Open the Terminal on this same PC and log in, then run again. |
| `[FAIL] Can't see the BIF portfolio ... in PORT` | Your login hasn't been given the portfolio. Ask the report owner to share it in PRTU. |
| `[FAIL] blpapi not installed` / `Missing packages` / `Python environment not found` | Run `setup_bloomberg_pc.bat` (step 2). |
| `[note] Shared OneDrive folder ... not found` | The pull still works, but you'll have to copy the data by hand (step 5). Add the shortcut (step 1), wait for OneDrive to sync, run again next time. |
| `[note] No fund_capital.csv` | The pull still works, but % of NAV figures use a proxy and the page says so. Tell the report owner. |
| `report0 already has data` | You've already pulled it in this folder. Only re-run with `--force` if you were asked to. |
| `...waiting on Bloomberg (60s)` | Normal for big requests. Wait. It gives up after 2 minutes per request. |
| `PDF not written` | Close the PDF if it's open, then rebuild it: `...python infrastructure\dashboard\build_report.py <N>` (no Bloomberg needed). |
| Lots of `SyntaxWarning` text | Harmless (from blpapi). `run_pull.bat` hides it. |

## For the report owner afterwards

Copy `BIF-risk-team-shared-data\report<N>\dashboard\data\` into your repo copy as
`reports/report<N>/data/`, then carry on as usual with `build_report.py <N>` (see
[README.md](README.md)). The data folder includes `pull_log.txt` (as-of date, who pulled, request
count) plus `holdings_history.csv`, `prices.csv` and `yields.csv`, which the next pull reuses so it
only asks for what's new.

**Seeding the cache.** Any `prices.csv` (date × Bloomberg ticker, GBP) or `yields.csv` (date ×
`us_10y`/`uk_10y`) put in `BIF-risk-team-shared-data/bloomberg-cache/` is used as a starting cache.
Cached prices are checked against the last 10 days Bloomberg returns: any ticker that differs by more
than 0.5% (a split, a restatement, the wrong currency) is re-pulled in full, so a bad seed costs requests,
not accuracy.

**Holdings snapshots** for drawdown are weekly (Fridays, plus inception and the as-of date), one request
each; P&L between snapshots uses the last snapshot. `HOLDINGS_EVERY = "B"` in `design/config.py` makes
it daily (exact, about five times the requests).

Notes:
- `--as-of` with a past date asks PORT for holdings on that date (`REFERENCE_DATE`). Pulling on the
  evening of the as-of date itself is the safest; check the dashboard's holdings look right for a
  back-dated pull.
- If an earlier pull is already in the shared folder, it's kept as `data_replaced_<time>` next to
  the new one, never overwritten.
