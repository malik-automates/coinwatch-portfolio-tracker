# Use Case: Automated Crypto Portfolio Reporting for a Small Investment Club

> * [ ] **Transparency note:** CoinWatch Capital is a **fictional client**, modelled on the kind of engagement small finance and e-commerce teams regularly hire freelancers for Market data is live from the CoinGecko API. The holdings are synthetic. Any figures marked *(estimate)* are my assumptions about the manual process, not measurements.

---

## At a Glance

|                              |                                                                                |
| ---------------------------- | ------------------------------------------------------------------------------ |
| **Client type**        | Boutique crypto investment club (about 10 holdings)                            |
| **Who it's for**       | A managing partner who needs trustworthy numbers every morning                 |
| **Core problem**       | Manual price lookups caused errors and wasted time                             |
| **Solution**           | Automated, validated, self-monitoring data pipeline                            |
| **Deliverables**       | Hourly-refreshed Google Sheet, daily Excel report, data-quality report per run |
| **Technology**         | Python, pandas, REST API, Google Sheets API, GitHub Actions                    |
| **Typical build time** | 3 to 5 working days for a first version                                        |

---

## 1. The Situation

The managing partner kept the club's portfolio in a spreadsheet. Every morning she opened a crypto price website, typed prices into the sheet, and checked the totals. The club had about ten holdings, and the routine took roughly 45 minutes *(estimate)* on a good day.

It was not a good process:

- **Two pricing mistakes** had already slipped into reports shown to other partners.
- **Nobody knew how fresh the numbers were.** A sheet last touched at 9am looked identical at 4pm.
- **A mistyped coin name** (or a delisted coin) produced a silent blank, and the portfolio total was quietly understated.
- **Everything depended on one person remembering.** On holiday, the process stopped.

## 2. What Wrong Numbers Actually Cost

For an investment group the cost of bad data isn't the 45 minutes. It is:

| Risk                          | Business impact                                   |
| ----------------------------- | ------------------------------------------------- |
| Understated portfolio value   | Wrong rebalancing and withdrawal decisions        |
| Stale prices shown as current | Partners act on yesterday's market                |
| Silent errors                 | Loss of trust in the whole reporting process      |
| Key-person dependency         | Reporting gaps whenever one person is unavailable |

## 3. What I Built (In Plain Language)

Think of it as a **robot analyst that works every hour and shows its working**:

1. **Reads the club's holdings** from their spreadsheet (coin, quantity, purchase price).
2. **Fetches live prices** from a market-data service. If the service is busy it waits and retries. If it is down, the system says so instead of guessing.
3. **Checks the data before using it.** Are required columns present? Did a suspicious number of coins fail to load? Are prices stale? If the data isn't trustworthy, it stops and explains why.
4. **Cleans and combines** everything: removes duplicate rows, fixes impossible values, matches holdings to live prices.
5. **Calculates** each position's value, profit or loss, and share of the portfolio, plus headline totals and the best and worst performers.
6. **Delivers**:
   - a **Google Sheet** that refreshes hourly, with a visible "last updated (UTC)" stamp
   - a formatted **Excel report** each morning, with KPI tiles and colour-coded gains and losses
7. **Writes a quality report** after every run, listing what was found, what was fixed, and what needs human attention.

## 4. What the Client Experiences

| Moment                                  | What happens                                                                                                        |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| **Any time**                      | Open the Google Sheet. Prices are no more than about an hour old, and the sheet says exactly when it was refreshed. |
| **Each morning**                  | A formatted Excel report is ready, with the same numbers and extra detail.                                          |
| **A coin name is mistyped**       | The report still ships for every other holding. The bad coin is flagged clearly, not hidden.                        |
| **The price service is down**     | The system refuses to publish stale numbers and records why.                                                        |
| **Something is genuinely broken** | An alert is raised so it gets fixed before the client notices.                                                      |

## 5. Designed for When Things Go Wrong

This table is the heart of the project. Anyone can write a script that works on a good day.

| Scenario                                         | System behaviour                                       | Why                                            |
| ------------------------------------------------ | ------------------------------------------------------ | ---------------------------------------------- |
| Holdings file is missing                         | **Stops**, clear error                           | There is nothing to report on                  |
| Price service returns nothing                    | **Stops**                                        | Stale or empty prices are worse than no report |
| More than 30% of coins can't be found            | **Stops**                                        | The watchlist itself is probably wrong         |
| One coin can't be found                          | **Continues**, flags it, marks the run "partial" | One typo should not block the whole report     |
| Output totals don't add up (allocation not 100%) | **Stops**                                        | Never ship numbers that fail a sanity check    |
| Excel or Google Sheets step fails                | **Continues**, marks the run "partial"           | The core dataset is already safely saved       |
| Price service rate-limits the system             | **Waits and retries** with increasing delays     | Temporary and recoverable                      |
| Prices are older than expected                   | **Warns** in the quality report                  | Lets the client judge                          |

## 6. Outcomes

| Metric                               | Before                                   | After                                                  |
| ------------------------------------ | ---------------------------------------- | ------------------------------------------------------ |
| Time to refresh portfolio values     | ~45 minutes *(estimate)*               | **40 seconds**, no human involved                |
| Refresh frequency                    | Once a day, if remembered                | Every hour (Sheet), every morning (Excel)              |
| Known pricing errors                 | 2 in recent weeks *(per client brief)* | 0 undetected; every anomaly is logged                  |
| Data freshness visible to client     | No                                       | Yes, a UTC timestamp on every refresh                  |
| Handling of bad inputs               | Silent failure                           | Flagged in a per-run quality report                    |
| Automated tests protecting the logic | None                                     | **4.53s** passing tests run on every code change |

**How to measure them:** runtime comes from `elapsed_seconds` in `run_manifest_*.json`. Test count comes from `pytest -q`. Issue counts come from `quality_report_*.json`.

## 7. Why It Is Built This Way

| Choice                              | Business reason                                                                  |
| ----------------------------------- | -------------------------------------------------------------------------------- |
| Validation before transformation    | Garbage in should never become a confident-looking report                        |
| Separate "stop" and "warn" rules    | Small problems don't take down the whole report, and big ones can't slip through |
| Hourly light run and daily full run | Keeps usage within a free data-plan quota while still being fresh                |
| A quality report for every run      | The client can see exactly what happened last Tuesday                            |
| Dry-run mode                        | Safe to test changes without touching the client's live Sheet                    |
| Automated tests                     | Future changes can't silently break the maths                                    |

## 8. Who Else Needs This Pattern

The same architecture (**pull from a source, validate, clean, combine, report, monitor**) applies well beyond crypto:

| Industry                       | Their version of this problem                    | What changes                                                       |
| ------------------------------ | ------------------------------------------------ | ------------------------------------------------------------------ |
| **E-commerce**           | Competitor and supplier price monitoring         | Source: product API or scraper. Report: margin and price-gap sheet |
| **Finance / accounting** | Multi-source reconciliation and weekly reporting | Source: bank or accounting exports. Rules: reconciliation checks   |
| **Marketing agencies**   | Cross-platform ad performance reports            | Source: ad-platform APIs. Report: client-ready dashboards          |
| **Logistics**            | Shipment and delivery status tracking            | Source: carrier APIs. Alerts: delayed shipments                    |
| **SaaS / startups**      | Weekly KPI packs from several tools              | Source: billing and CRM APIs. Output: auto-updated Sheet           |
| **Real estate**          | Listing and price-trend tracking                 | Source: listing feeds. Output: market snapshot report              |

About 80% of the code stays the same. The stage internals change, and so do the client's rules about what is fatal and what is only a warning.

## 9. How I Would Scope This for You

| Phase                  | What happens                                                                          | Typical time |
| ---------------------- | ------------------------------------------------------------------------------------- | ------------ |
| **1. Discovery** | Review your files and sources, agree on the numbers that matter and the failure rules | 0.5 day      |
| **2. Build**     | Pipeline, validation, report format                                                   | 2 to 3 days  |
| **3. Test**      | Run against your real data, including deliberately bad inputs                         | 0.5 to 1 day |
| **4. Automate**  | Scheduling, alerts, credentials set up in your own accounts                           | 0.5 day      |
| **5. Handover**  | Documentation and a short walkthrough. You own the code and the accounts.             | 0.5 day      |
| **Optional**     | Monthly retainer: monitoring, small changes, new data sources                         | ongoing      |

**Principles I work by:**

- **You own your accounts and keys.** API subscriptions and credentials should sit in *your* name, not mine.
- **No black boxes.** Everything is documented, and a quality report explains each run.
- **Honest limits.** Scheduled cloud jobs are reliable but not to-the-minute. If you need strict timing, I'll tell you and propose a different host.

## 10. Notes on Data and Licensing

- Market data comes from the CoinGecko API and is credited accordingly. CoinGecko's **free Demo plan does not include commercial rights**. A real client should hold their own **paid** API plan, and I would build against their key.
- This repository contains no real client data.
- This is a data-engineering demonstration, **not financial advice**.
