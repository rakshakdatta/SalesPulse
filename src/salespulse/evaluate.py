"""Measure anomaly detection, forecasting and the assistant. Writes CSV files to eval/.

Usage: python -m salespulse.evaluate anomaly|thresholds|forecast|assistant|gold
"""
import argparse
import time

import numpy as np
import pandas as pd

from salespulse import assistant, config, db, metrics
from salespulse.anomaly import isolation_forest_flags, robust_scores, simple_scores
from salespulse.forecast import backtest, score

WARMUP = 100                        # days of history before any day is tested
FACTORS = (0.25, 0.5, 2.0, 3.0)     # two drops and two spikes
SEEDS = range(1000, 1020)           # fresh cases: tuning used seeds 0-19 only
PLANTED = 20                        # planted days per trial


def plant(revenue: pd.Series, seed: int, count: int = PLANTED, first: int = WARMUP,
          end: int | None = None) -> tuple[pd.Series, pd.Series]:
    """Copy the series and multiply some trading days by a known factor."""
    rng = np.random.default_rng(seed)
    position = np.arange(len(revenue))
    inside = (position >= first) & (position < (len(revenue) if end is None else end))
    eligible = np.flatnonzero((revenue.to_numpy() > 0) & inside)
    chosen = rng.choice(eligible, size=min(count, len(eligible)), replace=False)
    changed = revenue.astype(float).copy()
    factors = pd.Series(np.nan, index=revenue.index)
    for n, position in enumerate(chosen):
        factors.iloc[position] = FACTORS[n % len(FACTORS)]
        changed.iloc[position] *= factors.iloc[position]
    return changed, factors


def evaluate_anomaly(revenue: pd.Series) -> pd.DataFrame:
    """Both methods see exactly the same planted copies.

    Days that are really unusual in the original data count as false positives here,
    so precision is a lower bound.
    """
    totals = {name: {"tp": 0, "fp": 0, "fn": 0} for name in ("first_version", "median_mad", "isolation_forest")}
    tested = np.arange(len(revenue)) >= WARMUP
    for seed in SEEDS:
        changed, factors = plant(revenue, seed)
        truth = factors.notna().to_numpy()[tested]
        flags = {
            "first_version": simple_scores(changed)["is_anomaly"],
            "median_mad": robust_scores(changed)["is_anomaly"],
            "isolation_forest": isolation_forest_flags(changed, start=WARMUP, seed=seed),
        }
        for name, flagged in flags.items():
            found = flagged.to_numpy()[tested]
            totals[name]["tp"] += int((found & truth).sum())
            totals[name]["fp"] += int((found & ~truth).sum())
            totals[name]["fn"] += int((~found & truth).sum())
    rows = []
    for name, t in totals.items():
        precision = t["tp"] / max(t["tp"] + t["fp"], 1)
        recall = t["tp"] / max(t["tp"] + t["fn"], 1)
        rows.append({
            "method": name, "trials": len(SEEDS), "planted": t["tp"] + t["fn"],
            "tested_days_per_trial": int(tested.sum()), "true_positives": t["tp"],
            "false_positives": t["fp"], "precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(2 * precision * recall / max(precision + recall, 1e-9), 3),
        })
    return pd.DataFrame(rows)


GRID = np.arange(1.5, 4.01, 0.25)     # thresholds tried for each direction


def _planted_scores(revenue: pd.Series, seeds: range, first: int, end: int) -> tuple[np.ndarray, np.ndarray]:
    """Scores and planted factors for the days first..end, over all seeds."""
    scores, factors = [], []
    for seed in seeds:
        changed, factor = plant(revenue, seed, PLANTED // 2, first, end)
        scores.append(robust_scores(changed)["score"].to_numpy()[first:end])
        factors.append(factor.to_numpy()[first:end])
    return np.concatenate(scores), np.concatenate(factors)


def _measure(scores: np.ndarray, factors: np.ndarray, up: float, down: float) -> dict:
    found = (scores > up) | (scores < -down)
    planted = ~np.isnan(factors)
    hits = int((found & planted).sum())
    precision = hits / max(int(found.sum()), 1)
    recall = hits / max(int(planted.sum()), 1)
    return {
        "spike_threshold": up, "drop_threshold": down, "precision": round(precision, 3),
        "recall": round(recall, 3), "f1": round(2 * precision * recall / max(precision + recall, 1e-9), 3),
        "spike_recall": round(float(found[factors > 1].mean()), 3),
        "drop_recall": round(float(found[factors < 1].mean()), 3),
        "false_positives": int((found & ~planted).sum()),
    }


def evaluate_thresholds(revenue: pd.Series) -> pd.DataFrame:
    """Separate spike and drop thresholds: chosen on the first half of the days, judged on the second.

    The second half played no part in choosing the pair. It was part of the data when the
    detector itself was designed, so it is not completely unseen.
    """
    middle = WARMUP + (len(revenue) - WARMUP) // 2
    choose = _planted_scores(revenue, range(0, 20), WARMUP, middle)
    judge = _planted_scores(revenue, range(2000, 2020), middle, len(revenue))
    best = max(((up, down) for up in GRID for down in GRID), key=lambda pair: _measure(*choose, *pair)["f1"])
    rows = []
    for name, (up, down) in {"single_2.5": (2.5, 2.5), "separate": best}.items():
        for period, data in (("chosen_on", choose), ("judged_on", judge)):
            rows.append({"setting": name, "period": period, **_measure(*data, up, down)})
    return pd.DataFrame(rows)


def weekly_wins(detail: pd.DataFrame) -> pd.Series:
    """In how many weeks each model had the smallest total daily error."""
    error = (detail["actual"] - detail["predicted"]).abs()
    totals = detail.assign(error=error).groupby(["made_on", "model"])["error"].sum()
    return totals.unstack().idxmin(axis=1).value_counts()


def evaluate_forecast(revenue: pd.Series, weeks: int = 12) -> tuple[pd.DataFrame, pd.DataFrame]:
    # The export ends part-way through its last day, so that day is not used as an actual.
    detail = backtest(revenue.iloc[:-1], weeks)
    table = score(detail)
    table["weeks"] = weeks
    table["weeks_won"] = table["model"].map(weekly_wins(detail)).fillna(0).astype(int)
    table["first_day"] = detail["target_date"].min().date()
    table["last_day"] = detail["target_date"].max().date()
    return table.round({"mae": 2, "wape": 4}), detail


def normalise(frame: pd.DataFrame) -> list[tuple]:
    """Compare results by value: column names are ignored, row order is not."""
    def value(x):
        if x is None or (not isinstance(x, str) and pd.isna(x)):
            return None
        try:
            return round(float(x), 2)
        except (TypeError, ValueError):
            return str(x).strip()

    return [tuple(value(x) for x in row) for row in frame.itertuples(index=False, name=None)]


def same_answer(expected: pd.DataFrame, actual: pd.DataFrame) -> bool:
    """Correct if every expected column appears in the result with the same values in the same order.

    Extra columns are tolerated (for example a total next to a country name).
    """
    want, got = normalise(expected), normalise(actual)
    if len(want) != len(got):
        return False
    if not want:
        return True
    got_columns = list(zip(*got))
    return all(column in got_columns for column in zip(*want))


def load_questions() -> pd.DataFrame:
    return pd.read_csv(config.EVAL_DIR / "questions.csv")


def evaluate_gold() -> pd.DataFrame:
    """Check that every reference query passes the SQL guard and record its answer."""
    rows = []
    with db.connect_readonly() as conn:
        for q in load_questions().itertuples():
            result = assistant.run_query(conn, q.gold_sql)
            preview = "; ".join(", ".join(map(str, r)) for r in result.head(5).itertuples(index=False))
            rows.append({"id": q.id, "question": q.question, "rows": len(result), "answer": preview})
    return pd.DataFrame(rows)


def evaluate_assistant(pause: float) -> pd.DataFrame:
    rows = []
    with db.connect_readonly() as conn:
        for q in load_questions().itertuples():
            expected = assistant.run_query(conn, q.gold_sql)
            query, outcome, correct = "", "ok", False
            for attempt in range(3):
                try:
                    query = assistant.generate_sql(q.question)
                    break
                except Exception as error:  # rate limits and network errors: wait, then retry
                    outcome = f"api_error: {type(error).__name__}"
                    if attempt == 2:
                        break
                    time.sleep(30 * (attempt + 1))
            if query:
                outcome = "ok"
                try:
                    correct = same_answer(expected, assistant.run_query(conn, query))
                    outcome = "ok" if correct else "wrong_result"
                except Exception as error:
                    outcome = f"query_failed: {type(error).__name__}"
            rows.append({"id": q.id, "question": q.question, "correct": correct,
                         "outcome": outcome, "sql": query})
            print(q.id, outcome, flush=True)
            time.sleep(pause)
    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=["anomaly", "thresholds", "forecast", "assistant", "gold"])
    parser.add_argument("--pause", type=float, default=7.0, help="seconds between Gemini calls")
    args = parser.parse_args()
    config.EVAL_DIR.mkdir(exist_ok=True)

    if args.what in ("anomaly", "thresholds", "forecast"):
        with db.connect() as conn:
            revenue = metrics.revenue_series(conn)
    if args.what == "anomaly":
        table = evaluate_anomaly(revenue)
        table.to_csv(config.EVAL_DIR / "anomaly_results.csv", index=False)
    elif args.what == "thresholds":
        table = evaluate_thresholds(revenue)
        table.to_csv(config.EVAL_DIR / "threshold_results.csv", index=False)
    elif args.what == "forecast":
        table, detail = evaluate_forecast(revenue)
        table.to_csv(config.EVAL_DIR / "forecast_results.csv", index=False)
        detail.round({"actual": 2, "predicted": 2}).to_csv(config.EVAL_DIR / "forecast_backtest.csv", index=False)
    elif args.what == "gold":
        table = evaluate_gold()
        table.to_csv(config.EVAL_DIR / "gold_answers.csv", index=False)
    else:
        table = evaluate_assistant(args.pause)
        table.to_csv(config.EVAL_DIR / "assistant_results.csv", index=False)
        failed = table["outcome"].str.startswith("api_error").sum()
        print(f"Correct: {int(table['correct'].sum())} of {len(table)} ({failed} API errors)")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
