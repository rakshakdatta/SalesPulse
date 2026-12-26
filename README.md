# SalesPulse

**A daily sales monitoring pipeline.** It validates each day of sales and loads it into PostgreSQL,
flags unusual days, forecasts the next week, shows everything in a dashboard and answers questions
in plain English with SQL that is checked before it runs.

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-dashboard-FF4B4B?logo=streamlit&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

It runs on one computer using free tools only. The data is historical, so the "daily run" is a
**replay** of past days.

![Sales overview](docs/screenshots/overview.jpg)

## Contents

[Features](#features) · [Results](#results) · [How it works](#how-it-works) ·
[Getting started](#getting-started) · [Commands](#commands) · [Project layout](#project-layout) ·
[Testing](#testing-and-automation) · [Limits](#limits)

## Features

- **Safe loading.** Each day is replaced inside one transaction, so running it twice changes nothing.
- **Data quality.** Every rejected row is kept with its reason, and accepted rows must pass a Pandera contract.
- **Anomaly detection.** Each day is compared with the same weekday in recent weeks, allowing for UK holidays.
- **7-day forecast.** LightGBM, shown next to the two simple rules it has to beat.
- **Weekly summary.** What changed and which country and product moved most, calculated without AI.
- **Ask your data.** Gemini writes SQL, which is parsed, checked and run with a read-only database role.
- **Dashboard.** Four pages: Overview, Anomalies, Forecast and Assistant.

| Unusual days | Forecast backtest |
|---|---|
| ![Anomalies](docs/screenshots/anomalies.jpg) | ![Backtest](docs/screenshots/forecast-backtest.jpg) |

## Results

All numbers were measured on this dataset. The CSV files in [`eval/`](eval) hold them.

| Measure | Result |
|---|---|
| Rows processed | 1,021,350 loaded, 23,498 rejected with reasons |
| 7-day forecast error (WAPE) | **25.9%**, against 28.3% for the best simple baseline |
| Anomaly detection on planted cases | precision 37%, recall 43% (first version: 14% and 41%) |
| Assistant accuracy | not measured yet |

### Forecasting

12 weekly backtests from 16 September to 8 December 2011. Each week is predicted using only earlier days.

| Model | MAE (£ per day) | WAPE |
|---|---|---|
| **LightGBM** | **10,665** | **25.9%** |
| Average of the same weekday over 4 weeks | 11,646 | 28.3% |
| Same day last week | 13,152 | 32.0% |

LightGBM's error is about 8% lower than the better baseline: a real but modest gain.

### Anomaly detection

There are no labels, so spikes and drops of known size were planted into a copy of the sales series
(20 trials, 20 planted days each).

| Method | Precision | Recall | F1 |
|---|---|---|---|
| First version (linear median/MAD) | 0.143 | 0.405 | 0.212 |
| **Current** (log scale, holidays, 90-day noise) | **0.371** | **0.427** | **0.397** |
| Isolation Forest | 0.173 | 0.385 | 0.239 |

| Planted change | First version finds | Current finds |
|---|---|---|
| Drop to a quarter | 29% | 75% |
| Drop to half | 8% | 22% |
| Doubled | 45% | 21% |
| Tripled | 80% | 53% |

- The current method is much better at drops and **worse at spikes**: on a log scale a doubling is
  no larger than a halving, and daily revenue regularly swings that much.
- It raises far fewer alarms: 15 on the untouched tested days against 53 before. These count as
  false positives, so precision is a lower bound.
- Variants and thresholds were chosen with random seeds 0-19; the tables use seeds 1000-1019. Both
  are planted into the same two years, so this is not the same as testing on new data.
- Isolation Forest has no holiday calendar or log scale, so it is not an equal comparison.

## How it works

```mermaid
flowchart LR
    X[Excel file] --> V["Clean and validate<br/>pandas + Pandera"]
    V --> S[(PostgreSQL)]
    V --> R[(Rejected rows)]
    S --> A[Anomaly detection]
    S --> F[7-day forecast]
    A --> S
    F --> S
    S --> W[Reporting views]
    W -->|read-only role| D[Streamlit dashboard]
    Q[Question] --> G[Gemini]
    G --> C["SQL check<br/>sqlglot"]
    C -->|read-only role| W
```

| Part | Tool |
|---|---|
| Language | Python 3.12 |
| Data handling and checks | pandas, NumPy, Pandera |
| Database | PostgreSQL 17 (Docker), psycopg 3 |
| Models | Median/MAD score, Isolation Forest (comparison), LightGBM |
| Assistant | Gemini API free tier, sqlglot |
| Dashboard | Streamlit, Altair |
| Tests and CI | pytest, GitHub Actions |

### Safety of the assistant

SQL written by a model is not trusted. It passes two independent layers:

1. **The query is parsed.** Only a single `SELECT` on four approved views, using approved functions, is allowed.
2. **The database enforces it.** The role can only read those views, with a 5 second timeout and a 200 row limit.

The views contain no customer IDs, and the SQL is shown with every answer. Only the question and the
view definitions are sent to Gemini, never sales rows. On the free tier Google may use prompts to
improve its products, so do not type private information.

## Getting started

### Requirements

- [Python 3.12](https://www.python.org/downloads/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- The [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) dataset
- Optional: a free [Google AI Studio](https://aistudio.google.com) key, for the assistant only

The commands below are for Windows PowerShell, which is where the project has been run.

### Setup (once)

Clone the repository, then from its folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e . --no-deps
python scripts/make_env.py
docker compose up -d --wait
```

`make_env.py` creates `.env` with random local database passwords. To use the assistant, add your
key after `GEMINI_API_KEY=` in that file.

Download the dataset, put `online_retail_II.xlsx` in a `data/` folder, then load it:

```powershell
python -m salespulse.cli init-db
python -m salespulse.cli load-history
python -m salespulse.cli replay --all
```

### Run

One command starts the database, checks the data and opens the dashboard at
<http://localhost:8501>:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

Add `-Test` to run the tests first, or `-CheckOnly` to check without opening the dashboard.

## Commands

Run as `python -m salespulse.cli <command>`.

| Command | What it does |
|---|---|
| `init-db` | Creates tables, views and the read-only role |
| `load-history` | Bulk loads everything up to a date (`--until`) |
| `run-daily` | Processes the next data day |
| `replay --days N` / `--all` | Processes several days |
| `detect` | Scores every day again |
| `forecast` | Forecasts the next 7 days |
| `summary` | Prints the week-on-week change and its drivers |
| `status` | Shows what is in the database |
| `ask "..."` | Asks a question in plain English (needs a key) |

To repeat the measurements: `python -m salespulse.evaluate anomaly`, `forecast` or `assistant`.

## Project layout

```text
src/salespulse/     loading, validation, models, SQL guard, assistant, command line
sql/                tables, reporting views, read-only role
app/                Streamlit dashboard
tests/              unit, SQL guard and database tests
eval/               40 assistant questions and measured results
scripts/            .env generator, daily run for Windows
docs/               data notes and screenshots
.github/workflows/  tests and daily replay
```

Cleaning rules and metric definitions are in [docs/data_notes.md](docs/data_notes.md).

## Testing and automation

```powershell
pytest
```

The tests cover cleaning rules, no use of future data, safe reruns, blocked SQL and the read-only
role itself. Database tests use a separate test database.

- [`tests.yml`](.github/workflows/tests.yml) runs the tests on each push.
- [`daily.yml`](.github/workflows/daily.yml) replays one day on a schedule. It does nothing unless a
  `DATABASE_URL` secret points to a database GitHub can reach. For the local database, use
  [`scripts/run_daily.ps1`](scripts/run_daily.ps1) with Windows Task Scheduler.

## Limits

- Historical data, replayed. Two years gives only one earlier Christmas to learn from.
- The holiday calendar is England and Wales for 2009-2011, typed by hand. Easter Sunday is missing,
  so Easter Sunday 2011 is flagged as a drop.
- The forecast has no holiday features and no uncertainty range.
- A generated query can run correctly and still answer the wrong question.
- Assistant accuracy has not been measured. 40 questions with reference SQL are ready in
  [`eval/questions.csv`](eval/questions.csv).

## License

The code is under the [MIT License](LICENSE). The dataset has its own license.

## Data credit

Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository.
<https://doi.org/10.24432/C5CG6D>. Licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
