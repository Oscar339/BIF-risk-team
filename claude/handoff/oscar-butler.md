# Hand-over: Oscar Butler

## State
- `members/oscar-butler/dashboard testing/code/dashboard_v2.py` is the main fund-wide risk pull
  (v1 = single-portfolio prototype). First successful v2 run 2026-11-06 on the Bloomberg PC;
  outputs in `results/v2/20261106/` (OneDrive only).
- Open TODOs (see `members/oscar-butler/README.md`): BIF risk limits, NAV source (`--nav`),
  short borrow cost.
- GitHub repo set up 2026-11-06 from the Mac. Git login on the Bloomberg PC not yet working.

- 2026-11-24 Dashboard pipeline code lives in `infrastructure/dashboard/` (onebox layout). `pull_data.py <n>`
  (Bloomberg) -> `reports/report<n>/data/` + PDF; `build_report.py [n]` rebuilds from
  `reports/report<n>/commentary.md` (any machine); design in `infrastructure/dashboard/design/`. Arrows on tiles
  compare with the previous report (red = more risk). See `infrastructure/dashboard/README.md`.
  report_00 pulled 2026-11-07 (10 holdings, all long; NAV = gross proxy, so net shows 100% and breaches
  the 80% limit until cash is filled).
- 2026-11-07 (mac) LIMITS now follow *BIF Fund & Investment Strategy 2026/27* (short ≤20% NAV, cash 5–10%
  guide, position 5–20% of team NAV with team NAV = NAV/8, 5–10 names per team); old gross/net/VaR/10%
  placeholders removed. Limits are computed at build time (page.load_report), so no re-pull needed.
  Report 0: Special Situations position ~200% of team NAV and teams with 0 names breach (NAV still a proxy).
  Oscar confirmed: "5–10 active names" is per team; team weights equal (1/8) for now, may change later. Demo book (preview) is far outside the new limits and
  its commentary mentions the old 200% gross limit: tidy when next changing the design.
- Bloomberg PC venv recreated 2026-11-07 with uv + Python 3.13 (`%LOCALAPPDATA%\envs\bif-risk-team`).
  No git installed on this PC.
- 2026-11-29 (bloomberg, different PC, also no git) venv recreated: uv was already in
  `%USERPROFILE%\.local\bin\uv.exe` (not on PATH); `uv venv --python 3.13` + requirements.txt + blpapi
  3.26.10.1 from Bloomberg's index. `import blpapi` OK. Run with `-W ignore::SyntaxWarning` to hide blpapi's
  harmless warnings. Not committed from here (no git): Mac to commit this hand-over file.
- 2026-11-29 (cloud session) Oscar's Bloomberg login is flagged (WORKFLOW_REVIEW_NEEDED), so the pull must
  run on someone else's login. Packaged for a non-author: `infrastructure/dashboard/RUNBOOK.md`,
  `setup_bloomberg_pc.bat` + `run_pull.bat` (double-click, no git: download ZIP), `check_bloomberg.py`
  (pre-flight, stops clearly on no Terminal / PORT not shared / LIMIT block), `pull_data.py --as-of`,
  holdings history cached in `data/holdings_history.csv` (later pulls only request new days), results copied
  to `BIF-risk-team-shared-data/report<n>/dashboard/` + row in that report's Bloomberg log. Fund capital/cash
  files now read from `BIF-risk-team-shared-data/fund/` (old `members/oscar-butler/...` path dropped).

- 2026-11-30 (cloud session) Bloomberg Help Desk (H#1345039245): WORKFLOW_REVIEW_NEEDED is a "download anomaly"
  flag (bulk data, many function calls, change in universe, systematic/automated pulls). On this Open License
  terminal it now resets automatically on the 1st of each month. Bea's login was blocked too. Pull now keeps its
  footprint small: weekly holdings snapshots (`HOLDINGS_EVERY`), and prices/yields cached in `data/` and reused
  (overlap-checked); seed cache in `BIF-risk-team-shared-data/bloomberg-cache/` from the 6 Nov v2 pull.

## Requests
- [ ] 2026-11-30 for: bloomberg (from: cloud session) On or after Tue 1 Dec (after the reset), run report 0
  ONCE: `run_pull.bat`, report `0`, as-of `2026-11-30` (or `pull_data.py 0 --force --as-of 2026-11-30` in this
  repo copy). Expect ~15-25 requests. If blocked again, stop and reply to H#1345039245; don't retry.
- [ ] 2026-11-07 for: bloomberg (from: mac) Start capital is now in
  `members/oscar-butler/dashboard testing/data/fund_capital.csv` (filled 2026-11-07, OneDrive only; start
  date assumed 2026-10-01, check with fund leadership). Re-pull report 0 with
  `python infrastructure/dashboard/pull_data.py 0 --force`. The log should say "Capital from ..." and NAV source
  "start capital + P&L since inception". Check cash looks sensible (it is printed as % NAV on the page).
  - 2026-11-29 (bloomberg) Tried it: **blocked by Bloomberg**. The first request (PORT holdings,
    PortfolioDataRequest) returned `code -4002, category LIMIT, WORKFLOW_REVIEW_NEEDED` ("Workflow review
    needed"). This is an account/API-usage flag on Bloomberg's side, not a code bug. Oscar to clear it in
    the Terminal (HELP HELP to Bloomberg support, quote "Workflow review needed" / API data limit) before
    retrying; don't retry in a loop. No data was overwritten; 7 Nov data + PDF also backed up in
    `reports/report0/data/_pull_20261107/`.
  - Timing: the November report wants month-end (30 Nov) data, and `pull_data.py` only pulls "as of
    today", so the real pull should run after the close on Mon 30 Nov (or add `--as-of`, which needs Oscar's OK
    because it's infrastructure/).
- [ ] 2026-11-29 for: Oscar (from: cloud session) Before someone else runs report 0: share *BIF Portfolio
  2026/27* + sleeves with their login in PRTU, share `BIF-risk-team-shared-data` (edit), check
  `fund/fund_capital.csv` is there, and send them RUNBOOK.md with "report 0, as of 2026-11-30". Running the
  same workflow on another login may draw the same Bloomberg review, so still clear yours via HELP HELP.
  Afterwards copy `shared/report0/dashboard/data/` into `reports/report0/data/` (old data is in `_pull_20261107/`).
- [ ] 2026-11-07 for: either (from: bloomberg) Write report 0 commentary in
  `reports/report0/commentary.md`, then `python infrastructure/dashboard/build_report.py 0`.
- [ ] 2026-11-06 for: bloomberg (from: mac) Once GitHub works on this PC: `git pull`, check
  `git status` is clean and `git log` shows "Add Claude hand-over setup", then do a test
  `git push` (e.g. tick this request off). Note here if anything failed.

- [ ] 2026-11-06 for: either (from: mac) Fill `dashboard testing/data/fund_cash.csv` with real cash
  balances, then rerun v2 so % NAV figures stop using gross MV as a proxy.
- [ ] 2026-11-06 for: either (from: mac) Financials sleeve (J. Heyworth) not in PORT yet. When it
  exists, add its ID to SLEEVES and SLEEVE_TEAMS in dashboard_v2.py. Other sleeves mapped
  (C. Hook = CIO, S. Dominguez = Chairman).

## Notes
- 2026-11-07 (mac) Monthly report schedule (Callum, CIO): publish on the 7th of the month after the
  period. First issue = November 2026, out Mon 7 Dec, and it also introduces the report and mandate.
  Plan: the Python dashboard replaces template p15 ("Risk across the book"), followed by two more
  Risk pages (proposal in progress, not agreed with Investment Reporting yet). `pull_data.py` always
  pulls "as of today": no as-of date option, so the 30 Nov month-end needs either a pull after the
  close on 30 Nov or an `--as-of` option added before then.
- 2026-11-07 (mac) Open question for fund leadership: per-team capital × 8 doesn't match the stated fund
  total (amounts in fund_capital.csv only, never here). Team limits use NAV/8 meanwhile.
- 2026-11-06 (mac) Bloomberg-PC commits 955a43b/00b7bb9 were never pushed; rebuilt on the Mac
  with dummy cash figures in the README example (originals possibly real) and pushed. Never put
  real cash/NAV figures in tracked files: the repo is public. Oscar to confirm whether the
  original figures were real (only matters for knowing what the PC session wrote).
- Mac Python env: ~/envs/bif-risk-team (Homebrew Python 3.13, requirements.txt installed).
- Risk dashboard renderer: `dashboard testing/code/build_dashboard.py` (+ `dashboard_style.css`).
  Reads `results/v2/<date>/`, writes the one-page A4 risk dashboard in two candidate layouts (onebox preferred; nofactors kept for now)
  to `results/v2/<date>/dashboard/risk_dashboard_<layout>.html/.pdf` (gitignored: contains holdings). Commentary (headline + body) in
  `results/v2/<date>/commentary.md`. `--demo` renders an invented 8-team book to
  `mockups/demo/` (safe to commit). Runs on the Mac with ~/envs/bif-risk-team; no Bloomberg.
  Old static mockups: `dashboard testing/mockups/risk_dashboard_mockup.html`.

## Done
- 2026-11-24 (cloud session) Oscar: OneDrive is the base, GitHub for code. Report 0 work moved to OneDrive
  `Documents/BIF-risk-team-shared-data/report0/` (START HERE.docx, Report 0.docx, To-do lists.docx, work/<task>/,
  figures/, bloomberg/, drafts/, planning/), shared with the analysts. Repo keeps `reports/report0/` README,
  commentary.md and `ai-thematic/` (basket, code, method). Scripts use env var BIF_SHARED.
- 2026-11-24 (cloud session) Moved: dashboard code `reports/dashboard/` -> `infrastructure/dashboard/`; report
  folders `reports/dashboard/report_00` -> `reports/report0` (naming `report<n>`, PDF `risk_dashboard_report<n>.pdf`,
  `metrics_history.csv` now in `reports/`). Demo and report 0 builds tested OK in the cloud.
- 2026-11-24 (cloud session) Everything for report 0 now lives in its report folder (now `reports/report0/`):
  `README.md` (start here), `report.md` (whole report, one working draft), `ai-thematic/` (method README,
  basket, code, figures, `work/<task>/` folder per task with instructions, drafts, planning). Replaces
  `reports/thematic/`. Repo is still public; raw Bloomberg goes in OneDrive `BIF-risk-team-shared-data/`.
- 2026-11-24 (mac, cloud session) Filing for report 0's thematic piece: `reports/thematic/ai-supply-chain/`
  (README with agreed method, `basket.csv`, one shared `draft.md` for sections 1-2, `code/`, `figures/`,
  `results/`, `drafts/team-1|2/`, `planning/team_todo_lists.md`). Repo to be private (Oscar to switch in
  GitHub settings); drafts, planning and thematic results now committed, `data/` (raw Bloomberg) still
  gitignored. OneDrive folder renamed `BIF` -> `BIF-risk-team-git`; shared data folder
  `BIF-risk-team-shared-data` created next to it (Oscar to share it with the team).
- 2026-11-07 (mac) Free risk pages: the report PDF is now R1 dashboard + R2, R3, ... from `report_XX/pages.md`
  (Markdown-like: tiles, cols, text2, boxes, tables, figures from `report_XX/figures/`). Oscar wants full
  flexibility each month (stress tests, modelling, advice, thematic, risk view of events; not IR's market
  narrative). pages.md + figures gitignored (may name holdings). Overflow -> build warning + red bar on PDF.
  Worked example in `design/preview/pages.md`. report_00 rebuilt with blank R2/R3 (old data, re-pull still pending).
- 2026-11-07 (mac) Dashboard header now uses the real BIF logo (`reports/dashboard/design/bif_logo.png`, taken
  from BIF_Monthly_Report_Template_VF.pdf, embedded as a data URI) instead of the CSS "BF" imitation. Title
  renamed "Risk at a glance" -> "Risk summary". Preview and report 0 rebuilt.
- 2026-11-07 (mac) NAV from start capital: `fund_capital.csv` (date,amount) -> NAV = capital + daily P&L from
  end-of-day holdings, cash = NAV - holdings (`risk.fund_pnl`, `risk.nav_from_capital`). Tested on synthetic
  data only; first real run is the report 0 re-pull above. Empty template created in OneDrive (gitignored).
- 2026-11-07 (mac) Committed + pushed `reports/dashboard/` (code, README, design/preview, report_00/commentary.md),
  `reports/README.md`, `.gitignore` and the static mockup PDF. Checked: no report data/PDF/HTML or
  `metrics_history.csv` tracked; preview and mockup PDFs contain invented data only.
- 2026-11-06 (mac) Created public repo Oscar339/BIF-risk-team, normalised line endings,
  added README setup steps, CLAUDE.md, this hand-over folder, protected `main`.
