# Hand-over: Giuseppe Biral

## State
- 2026-12-02 (mac) Section 4 of Report 0 (shock definition) is drafted. The shock code is in
  `reports/report0/ai-thematic/code/`:
  - `shocks.py`: the shock rule (sections 4 and 5). Reads `BIF_SHARED/report0/bloomberg/`, writes
    `work/s4-shock-definition/`, `work/s5-frequency/` and `figures/fig_5_1_shock_counts.png`.
  - `fig_section4.py`: Figure 4.1 from shocks.py's outputs.
  - `shock_correlation.py`: shock against calm correlation, Forbes-Rigobon, the midterm supplier case (section 6).
  - `bloomberg_pull_team2.py`: the 1 Dec Bloomberg pull (7 requests).
  - `test_shocks.py`: checks on synthetic data (`python test_shocks.py`).
- Rule: a shock day is when the supply chain basket's return is more than 2.5 standard deviations from its average
  over the previous 250 trading days; same-direction shock days within 5 trading days form one episode; up and down
  separately. AI-led if the gap to the S&P 500 ex-AI is also beyond 2.5 standard deviations (same z-score on the gap).
- Shocks are defined by the z-score rule only. The list of known events was dropped on 2 Dec; `shocks.py` skips
  event matching when there is no `events.csv`.
- Results use basket.csv as of 1 Dec (14 supply chain names).

## Requests
- [ ] 2026-12-02 for: no-bloomberg (from: mac) When basket.csv and benchmark.csv are final: rerun
  `python shocks.py`, then `python fig_section4.py`, and update the numbers in section 4. Amkor, Super Micro, Dell,
  Celestica, CoreWeave and GE Vernova are already in the 1 Dec pull, so no new Bloomberg pull is needed.

## Done
- 2026-12-01 (bloomberg + mac) Bloomberg pull ran (7 requests, 2019 onwards). Files in the shared
  `report0/bloomberg/`, logged in `Bloomberg log.xlsx`. On a first-login Bloomberg PC, Anaconda's Python 3.14 has
  no blpapi: use a conda env with Python 3.12.
