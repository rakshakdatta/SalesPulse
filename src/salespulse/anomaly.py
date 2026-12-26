"""Anomaly detection. Every score uses only data from before the day being scored."""
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from salespulse.calendar_uk import expected_closed

WEEKS = 8          # how many past same-weekdays give the expected value
MIN_HISTORY = 4    # fewer than this and the day is not scored
NOISE_DAYS = 90    # how far back to measure normal day-to-day noise
MIN_NOISE = 20     # residuals needed before the pooled noise estimate is used
THRESHOLD = 2.5    # chosen on development cases, then tested on fresh ones (see README)
FLOOR = 0.1        # about 10%: never treat the noise as smaller than this


def robust_scores(revenue: pd.Series) -> pd.DataFrame:
    """Score each day against the same weekday, on a log scale.

    * log scale: halving and doubling are treated as equally large changes;
    * holidays are left out of the history, and being closed on one is not an anomaly;
    * noise is the median absolute residual of all trading days in the last 90 days,
      which is far steadier than the spread of only 8 same-weekdays.

    `revenue` is a daily series with a DatetimeIndex and no missing calendar days.
    """
    values = revenue.astype(float).to_numpy()
    logs = np.log1p(np.clip(values, 0, None))
    closed = np.asarray(expected_closed(revenue.index))
    residuals = np.full(len(values), np.nan)
    expected = np.full(len(values), np.nan)
    score = np.full(len(values), np.nan)
    for i in range(len(values)):
        past = [j for j in range(i - 7, -1, -7) if not closed[j]][:WEEKS]
        if len(past) < MIN_HISTORY:
            continue
        median = np.median(logs[past])
        if np.median(values[past]) > 0 and values[i] > 0 and not closed[i]:
            residuals[i] = logs[i] - median
        recent = residuals[max(0, i - NOISE_DAYS):i]
        recent = recent[~np.isnan(recent)]
        noise = np.median(np.abs(recent if len(recent) >= MIN_NOISE else logs[past] - median))
        expected[i] = np.expm1(median)
        score[i] = 0.6745 * (logs[i] - median) / max(noise, FLOOR)
        if closed[i] and score[i] < 0:  # quiet on a holiday is what we expect
            expected[i], score[i] = values[i], 0.0
    return _result(revenue, values, expected, score, THRESHOLD)


def simple_scores(revenue: pd.Series) -> pd.DataFrame:
    """The first version of the detector, kept so the improvement can be measured.

    Linear scale, no holidays, noise from the 8 same-weekdays only, threshold 3.5.
    """
    values = revenue.astype(float).to_numpy()
    typical = revenue.astype(float).where(revenue > 0).expanding().median().shift(1).to_numpy()
    expected = np.full(len(values), np.nan)
    score = np.full(len(values), np.nan)
    for i in range(len(values)):
        history = values[max(0, i - 7 * WEEKS): i][::-1][6::7]  # i-7, i-14, ...
        if len(history) < MIN_HISTORY:
            continue
        median = np.median(history)
        mad = np.median(np.abs(history - median))
        scale = typical[i] if not np.isnan(typical[i]) else 1.0
        expected[i] = median
        score[i] = 0.6745 * (values[i] - median) / max(mad, 0.1 * abs(median), 0.05 * scale, 1.0)
    return _result(revenue, values, expected, score, 3.5)


def _result(revenue, values, expected, score, threshold) -> pd.DataFrame:
    out = pd.DataFrame({"revenue": values, "expected": expected, "score": score}, index=revenue.index)
    out["is_anomaly"] = out["score"].abs() > threshold
    direction = np.where(out["is_anomaly"], np.where(out["score"] > 0, "spike", "drop"), None)
    out["direction"] = pd.Series(direction, index=out.index, dtype="object")
    return out


def isolation_forest_flags(revenue: pd.Series, start: int, contamination: float = 0.05,
                           refit_every: int = 7, seed: int = 0) -> pd.Series:
    """Isolation Forest refitted weekly on earlier days only, then applied to the next week."""
    scores = simple_scores(revenue)
    features = pd.DataFrame({
        "revenue": scores["revenue"],
        "difference": scores["revenue"] - scores["expected"],
        "score": scores["score"],
        "weekday": revenue.index.day_of_week,
    }, index=revenue.index)
    flags = pd.Series(False, index=revenue.index)
    for begin in range(start, len(revenue), refit_every):
        train = features.iloc[:begin].dropna()
        test = features.iloc[begin: begin + refit_every].dropna()
        if len(train) < 30 or test.empty:
            continue
        forest = IsolationForest(n_estimators=200, contamination=contamination, random_state=seed)
        forest.fit(train)
        flags.loc[test.index] = forest.predict(test) == -1
    return flags
