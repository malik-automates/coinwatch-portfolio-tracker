<div align="center">

# 🪙 CoinWatch: Automated Crypto Portfolio Reporting

**A self-running data pipeline that turns a messy holdings spreadsheet and a live market API into a validated Google Sheet (hourly) and a formatted Excel report (daily), with no manual work.**

</div>

[![Tests](https://github.com/malik-automates/coinwatch-portfolio-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/malik-automates/coinwatch-portfolio-tracker/actions/workflows/tests.yml)
[![Hourly Pipeline](https://github.com/malik-automates/coinwatch-portfolio-tracker/actions/workflows/coinwatch-hourly.yml/badge.svg)](https://github.com/malik-automates/coinwatch-portfolio-tracker/actions/workflows/coinwatch-hourly.yml)
![Python](https://img.shields.io/badge/python-3.11-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.2-150458?logo=pandas&logoColor=white)
[![License: MIT](https://img.shields.io/github/license/malik-automates/coinwatch-portfolio-tracker)](LICENSE)
![Last commit](https://img.shields.io/github/last-commit/malik-automates/coinwatch-portfolio-tracker)

[**Business use case**](docs/use_case.md) |  [**Sample output**](#-sample-output) |  [**Quick start**](#-quick-start) |  [**Hire me**](#-about-the-author)

**Coinwatch pipeline running end to end**

<img src="docs/screenshots/pipeline_demo.gif" alt="CoinWatch pipeline running end to end" width="800">

---

## For Hiring Managers: 30-Second Summary

> This repository is a **portfolio project built around a realistic freelance engagement**: a small investment club that tracked its crypto holdings by hand and had made pricing errors. It shows how I take a messy, real-world data problem from raw inputs to an automated, monitored, tested delivery.
>
> **It runs itself.** Open the [Actions tab](https://github.com/malik-automates/coinwatch-portfolio-tracker/actions) and you will see scheduled runs, not just code.

| Skill | Where to see it |
| --- | --- |
| **API integration** (auth, retries, rate limits, graceful failure) | [`src/api_client/coingecko/http.py`](src/api_client/coingecko/http.py) |
| **ETL architecture** (extract, validate, transform, load) with one orchestrator | [`src/pipeline.py`](src/pipeline.py) |
| **Data validation and quality reporting** | [`src/validation/validator.py`](src/validation/validator.py) |
| **Messy data handling** (CSV and nested JSON, duplicates, bad IDs, missing values) | [`src/transform/transformer.py`](src/transform/transformer.py) |
| **Automated testing** (pytest, including orchestrator tests) | [`tests/`](tests/) |
| **CI/CD and scheduling** (GitHub Actions, secrets, exit-code policy) | [`.github/workflows/`](.github/workflows/) |
| **Client deliverables** (formatted Excel and live Google Sheets) | [Sample output](#-sample-output) |

---

## The Problem

CoinWatch Capital (a fictional client modelled on real engagements) managed a shared crypto portfolio. Every morning a partner copied prices from a website into a spreadsheet by hand. This caused:

- **Time lost**: a daily manual refresh
- **Errors**: pricing mistakes had already happened twice
- **No visibility**: no one knew when a number was stale or a coin had been mistyped
- **No trust**: partners couldn't rely on the figures for decisions

## The Solution

An automated pipeline that:

1. **Extracts** the client's holdings (CSV or XLSX) and live market data (REST API, flat and nested JSON)
2. **Validates** the data *before* touching it, and stops rather than ship numbers it can't trust
3. **Transforms** it: cleans duplicates and bad values, merges three sources, computes position value, unrealized P/L and allocation
4. **Delivers** a formatted Excel report and a live Google Sheet
5. **Reports on itself**: every run writes a data-quality report and a run manifest
6. **Runs unattended** on GitHub Actions, and tells you when something is wrong

### Results

| Metric | Before | After |
| --- | --- | --- |
| Portfolio refresh | ~55 min by hand | **40 seconds**, automated *(measured from `run_manifest`)* |
| Pricing errors | Silent | Flagged in every quality report |
| Mistyped / delisted coin | Corrupts the sheet | Flagged; the rest of the report still ships |
| Update frequency | Once a day, if remembered | Hourly Sheet refresh, daily Excel |
| Automated tests | None | **14 passed in 4.53s** (see badge) |
| API usage | n/a | ~1,050 calls/month for 10 coins (inside the free quota) |

---

## Architecture

```mermaid
flowchart LR
    A["watchlist.csv<br/>client holdings"] --> E
    B[("CoinGecko API<br/>markets + coin details")] --> E
    E["EXTRACT<br/>retry + rate limiting"] --> V1{"Validate raw data"}
    V1 -- fail --> X["STOP<br/>quality report written"]
    V1 -- pass --> T["TRANSFORM<br/>clean, merge, P/L, allocation"]
    T --> V2{"Validate output"}
    V2 -- fail --> X
    V2 -- pass --> L["LOAD<br/>CSV / JSON dataset"]
    L --> P1["Excel report"]
    L --> P2["Google Sheets"]
    L --> R["Quality report + run manifest"]
```

**Two entry layers, one job each.** `main()` in [`tracker.py`](./tracker.py) parses the CLI and returns an exit code. `run_pipeline()` in [`pipeline.py`](src/pipeline.py) owns stage order, failure policy and the audit trail. Because the pipeline is a function, the scheduler, the tests and the CLI all reuse it.

---

## Engineering Decisions

| Decision | Why it matters |
| --- | --- |
| **Fatal vs. soft failures, decided up front** | A wrong number can cause a bad financial decision, so those failures stop the run. A mistyped coin or a failed Excel build only warns. |
| **Meaningful exit codes** (`0` success, `1` failed, `2` partial) | Schedulers and CI can tell "delivered with warnings" from "broken." |
| **Retry with exponential backoff; never retry a 404** | Survives rate limits and network blips without wasting quota on errors that cannot succeed. |
| **Audit trail written in a `finally` block** | A failed run still leaves a quality report and manifest, which is exactly when you need them. |
| **`--dry-run` mode** | Run every stage and write or push nothing. Safe to demo and test. |
| **Secrets only via environment / GitHub Secrets** | No credentials in the repo, logs or artifacts. |
| **Idempotent Google Sheets push** | Running twice never duplicates data. |

---

## Sample Output

**Executive Summary (Excel):**

<!-- ![Excel executive summary](docs/screenshots/excel_executive_summary.gif) -->
<img src="docs/screenshots/excel_executive_summary.gif" alt="Excel executive summary" width="800">

**Live Google Sheet (refreshed hourly):**

<!-- ![Google Sheet](docs/screenshots/google_sheet.gif) -->
<img src="docs/screenshots/google_sheet.gif" alt="Google Sheet" width="800">



**Data-quality report (example):**

```json
{
  "run_id": "20261223_070701",
  "source_row_count": 12,
  "output_row_count": 10,
  "coins_requested": 11,
  "coins_failed": ["shiba-inu-typo"],
  "issues_found": [
    {"description": "coin_ids not found on CoinGecko: ['shiba-inu-typo']", "count": 1}
  ],
  "issues_fixed": [
    {"description": "Duplicate holdings removed", "count": 1},
    {"description": "Negative quantities corrected", "count": 1}
  ],
  "validation_passed": true
}
```

**Run summary (console):**

```text
RUN SUMMARY  ⚠️   PARTIAL
  extract           20.14s
  transform          0.21s
  TOTAL             24.30s
  → dataset         data/final/coinwatch_holdings_20261223_070701.csv
  → excel           data/final/CoinWatch_Portfolio_Report_20261223_070701.xlsx
```

*The "partial" status above is intentional: the demo watchlist includes one deliberately invalid coin ID to prove the pipeline degrades gracefully instead of crashing.*

## Quick Start

**Requirements:** Python 3.11+ and a free [CoinGecko Demo API key](https://www.coingecko.com/en/api/pricing).

```powershell
# Windows PowerShell
git clone https://github.com/malik-automates/coinwatch-portfolio-tracker.git
cd coinwatch-portfolio-tracker

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

Copy-Item .env.example .env             # then paste your key into .env
python script/create_watchlist.py       # generates a sample (synthetic) watchlist

python tracker --dry-run                # safe: runs everything, writes nothing
python tracker.py                       # real run - export an excel report without pushing to google sheets
python tracker.py --push-sheets         # real run - export an excel report and push to google sheets

```

```bash
# macOS / Linux
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python script/create_watchlist.py && python tracker.py --dry-run
```

**Outputs** land in `data/final/`: the cleaned dataset, the Excel report, a quality report and a run manifest.

### CLI reference

| Flag | Purpose |
| --- | --- |
| `--dry-run` | Run all stages, write and push nothing |
| `--push-sheets` | Update the Google Sheet |
| `--output-format csv\|json` | Dataset format |
| `--skip-validation` | Not recommended for production |
| `--log-level DEBUG` | Verbose logging |
| `--env production\|staging\|dev` | Environment label |

**Exit codes:** `0` success · `1` failed · `2` partial (delivered with warnings)

### Run the tests

```bash
pytest tests/ -v
```

---

## Automation (GitHub Actions)

| Workflow | Schedule | What it does |
| --- | --- | --- |
| [`coinwatch-hourly.yml`](.github/workflows/coinwatch-hourly.yml) | Hourly (light) + daily 07:17 UTC (full) | Runs the pipeline, pushes to Google Sheets, uploads logs and audit files, writes a job summary |
| [`tests.yml`](.github/workflows/tests.yml) | Every push and pull request | Runs the pytest suite and a CLI smoke test |

Scheduled GitHub workflows are best-effort rather than exact-to-the-minute, which is why the Google Sheet always carries its own **UTC "last updated" timestamp**.

**Required repository secrets:** `COINGECKO_API_KEY`, `GOOGLE_SERVICE_ACCOUNT_JSON`, and `WATCHLIST_CSV_B64` (or a committed `config/watchlist.csv` in a private repo).

---

## Project Structure

```text
coinwatch-portfolio-tracker/
├── .github/
│   └── workflows/               # GitHub Actions CI/CD and automated testing workflows
├── data/
│   ├── cache/                   # Cached CoinGecko API JSON responses to reduce rate-limit hits
│   ├── credentials/             # Google Service Account keys for Google Sheets integration
│   ├── final/                   # Timestamped Excel/JSON portfolio outputs, quality reports, and run manifests
│   ├── processed/               # Intermediate cleaned datasets ready for reporting
│   └── raw/                     # Input watchlist source files (watchlist.csv, watchlist.json)
├── docs/
│   └── screenshots/             # Visual previews of Excel reports and dashboards for documentation
├── logs/
│   └── tracker.log              # Pipeline execution, API retry, and error logs
├── src/
│   ├── api_client/
│   │   └── coingecko/
│   │       ├── fetcher.py       # CoinGecko market and coin-detail data extraction logic
│   │       └── http.py          # HTTP session handling, retries, and rate-limit management
│   ├── core/
│   │   ├── config.py            # Environment settings, file paths, and pipeline constants
│   │   ├── exceptions.py        # Custom domain and pipeline error classes
│   │   ├── logging_setup.py     # Centralized logger formatting and file rotation config
│   │   └── models.py            # Data structures and schemas for coins, holdings, and reports
│   ├── load/
│   │   └── loader.py            # save dataset, Excel, Sheets
│   ├── reporting/
│   │   ├── excel.py             # Formatted multi-sheet Excel workbook generator (OpenPyXL)
│   │   └── gsheets.py           # Google Sheets API exporter and worksheet updater
│   ├── transform/
│   │   ├── aggregator.py        # Portfolio-level summaries, asset allocations, and totals
│   │   ├── calculator.py        # PnL, market metrics, and valuation calculations
│   │   ├── cleaner.py           # Deduplication, null handling, and schema normalization
│   │   ├── enrich.py            # Merges raw watchlist holdings with live CoinGecko market metadata
│   │   └── transformer.py       # Main transformation stage orchestrator
│   ├── utils/
│   │   ├── coingecko_utils.py   # Coin ID mapping and API payload helper functions
│   │   └── excel_utils.py       # Reusable OpenPyXL styling, column auto-fit, and formatting helpers
│   ├── validation/
│   │   └── validator.py         # Input watchlist and API schema validation rules
│   ├── cli.py                   # Command-line argument parser and execution flags
│   ├── extract.py               # Extraction stage orchestrator (local watchlist + API fetch)
│   ├── pipeline.py              # End-to-end ETL workflow runner and manifest tracker
│   └── profiler.py              # Dataset profiling and summary statistics generator
├── tests/
│   ├── data/cache/              # Mock API payloads and fixtures for offline testing
│   ├── test_cleaner.py          # Unit tests for data cleaning and normalization rules
│   ├── test_fetcher.py          # Unit tests for CoinGecko fetcher logic
│   ├── test_http.py             # Unit tests for HTTP client retries and error handling
│   └── test_pipeline.py         # End-to-end integration tests for the ETL pipeline
├── .env.example                 # Template for required environment variables and API keys
├── .gitignore                   # Excludes credentials, logs, cache, and generated outputs from Git
├── LICENSE                      # Project license terms
├── README.md                    # Project documentation and setup guide
├── pytest.ini                   # Pytest configuration and test discovery settings
├── requirements.txt             # Python package dependencies
└── tracker.py                   # Main CLI entry point to launch the Coinwatch pipeline
```

---

## Roadmap (future enhancement)

- [ ] Price-move alerts (Slack / email) with configurable thresholds ([#5](https://github.com/malik-automates/coinwatch-portfolio-tracker/issues/5))
- [ ] Store historical snapshots (SQLite) for trend and drawdown charts ([#6](https://github.com/malik-automates/coinwatch-portfolio-tracker/issues/6))
- [ ] Streamlit dashboard on top of the dataset
- [ ] Multi-currency reporting (USD, EUR, GBP) in one run

---

## ⚠️ Disclaimer and Data Attribution

- **Not financial advice.** This is a data-engineering demonstration. Figures may be delayed or inaccurate.
- Holdings in this repository are **synthetic**. No real portfolio data is included.
- **Data provided by [CoinGecko](https://www.coingecko.com).** Use of the CoinGecko API is subject to the [CoinGecko API terms](https://www.coingecko.com/en/api_terms).

## 📄 License

Released under the [MIT License](LICENSE).

## About the Author

**Abdulmalik Abdulsamad**: Freelance Data Operation Specialist

I build **automated data pipelines, API integrations, and reporting systems** that replace manual spreadsheet work: data cleaning, ETL automation, Excel and Google Sheets reporting.

📫 **Let's talk:** [Upwork profile](https://www.upwork.com/freelancers/MY_PROFILE) · [LinkedIn](https://www.linkedin.com/in/MY_PROFILE) · <malikings44@gmail.com>

*If you have a manual reporting process that eats someone's morning, I would like to hear about it.*
