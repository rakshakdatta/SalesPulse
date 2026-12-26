"""Seven-day revenue forecast: two simple baselines against LightGBM."""
import lightgbm as lgb
import numpy as np
import pandas as pd

HORIZON = 7
FEATURES = ["lag_7", "lag_14", "lag_21", "lag_28", "weekday_mean_4", "mean_28", "weekday", "month"]


def make_features(revenue: pd.Series) -> pd.DataFrame:
    """Every feature for day t uses data from t-7 or earlier, so it is known for all 7 days ahead."""
    revenue = revenue.astype(float)
    f = pd.DataFrame(index=revenue.index)
    for lag in (7, 14, 21, 28):
        f[f"lag_{lag}"] = revenue.shift(lag)
    f["weekday_mean_4"] = f[["lag_7", "lag_14", "lag_21", "lag_28"]].mean(axis=1)
    f["mean_28"] = revenue.shift(HORIZON).rolling(28).mean()
    f["weekday"] = f.index.day_of_week
    f["month"] = f.index.month
    return f[FEATURES]


def _extend(history: pd.Series) -> pd.Series:
    future = pd.date_range(history.index[-1] + pd.Timedelta(days=1), periods=HORIZON)
    return pd.concat([history.astype(float), pd.Series(np.nan, index=future)])


def naive_forecast(history: pd.Series) -> pd.Series:
    """Each day next week equals the same weekday last week."""
    full = _extend(history)
    return full.shift(7).iloc[-HORIZON:]


def weekday_average_forecast(history: pd.Series) -> pd.Series:
    """Each day next week equals the average of that weekday over the last four weeks."""
    full = _extend(history)
    past = pd.concat([full.shift(7 * week) for week in range(1, 5)], axis=1)
    return past.mean(axis=1).iloc[-HORIZON:]


def lightgbm_forecast(history: pd.Series) -> pd.Series:
    full = _extend(history)
    features = make_features(full)
    train = features.iloc[:-HORIZON].dropna()
    model = lgb.train(
        {"objective": "mae", "learning_rate": 0.03, "num_leaves": 15, "min_data_in_leaf": 10,
         "seed": 0, "deterministic": True, "num_threads": 1, "verbosity": -1},
        lgb.Dataset(train, label=full.loc[train.index]),
        num_boost_round=300,
    )
    predicted = np.clip(model.predict(features.iloc[-HORIZON:]), 0, None)
    return pd.Series(predicted, index=full.index[-HORIZON:])


MODELS = {"seasonal_naive": naive_forecast, "weekday_average": weekday_average_forecast,
          "lightgbm": lightgbm_forecast}


def backtest(revenue: pd.Series, weeks: int = 12) -> pd.DataFrame:
    """Forecast each of the last `weeks` weeks using only the days before that week."""
    rows = []
    for back in range(weeks, 0, -1):
        cut = len(revenue) - back * HORIZON
        history, actual = revenue.iloc[:cut], revenue.iloc[cut: cut + HORIZON]
        for name, model in MODELS.items():
            predicted = model(history)
            for day in actual.index:
                rows.append((history.index[-1], day, name, float(actual[day]), float(predicted[day])))
    return pd.DataFrame(rows, columns=["made_on", "target_date", "model", "actual", "predicted"])


def score(results: pd.DataFrame) -> pd.DataFrame:
    """MAE and WAPE (total absolute error divided by total actual revenue)."""
    error = (results["actual"] - results["predicted"]).abs()
    grouped = results.assign(error=error).groupby("model")
    return pd.DataFrame({
        "mae": grouped["error"].mean(),
        "wape": grouped["error"].sum() / grouped["actual"].sum(),
        "days": grouped.size(),
    }).reset_index()
