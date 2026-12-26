from datetime import date

import numpy as np
import pandas as pd
import pytest

from salespulse import summary
from salespulse.calendar_uk import expected_closed
from salespulse.anomaly import isolation_forest_flags, robust_scores
from salespulse.evaluate import same_answer
from salespulse.forecast import MODELS, backtest, make_features
from salespulse.ingest import combine_sheets
from salespulse.validate import clean


def row(**changes):
    base = dict(invoice="1001", stock_code="85123A", description="MUG", quantity=2,
                invoice_ts=pd.Timestamp("2011-01-03 10:00"), price=2.5, customer_id=np.nan, country="France")
    return {**base, **changes}


@pytest.fixture
def series():
    days = pd.date_range("2010-01-01", periods=250)
    rng = np.random.default_rng(1)
    return pd.Series(1000 + 100 * days.day_of_week + rng.normal(0, 30, len(days)), index=days)


def test_clean_splits_rows_with_reasons():
    raw = pd.DataFrame([
        row(), row(),                                   # exact duplicate
        row(invoice="C1002", quantity=-1),              # valid cancellation
        row(stock_code="POST"), row(price=0.0, invoice="1003"),
        row(quantity=-5, invoice="1004"), row(invoice="A563185"),
    ])
    good, rejected = clean(raw)
    assert len(good) == 2 and good["is_cancellation"].sum() == 1
    assert sorted(rejected["reason"]) == sorted([
        "duplicate_row", "non_product_code", "non_positive_price",
        "negative_quantity_without_cancellation", "invalid_invoice",
    ])
    assert len(good) + len(rejected) == len(raw)


def test_overlapping_sheets_are_counted_once():
    a = pd.DataFrame([row(invoice_ts=pd.Timestamp("2010-11-30")), row(invoice_ts=pd.Timestamp("2010-12-02"))])
    b = pd.DataFrame([row(invoice_ts=pd.Timestamp("2010-12-01")), row(invoice_ts=pd.Timestamp("2010-12-02"))])
    assert len(combine_sheets([a, b])) == 3


def test_scores_use_only_the_past(series):
    changed = series.copy()
    changed.iloc[150:] *= 10
    pd.testing.assert_frame_equal(robust_scores(series).iloc[:150], robust_scores(changed).iloc[:150])
    pd.testing.assert_series_equal(isolation_forest_flags(series, 100).iloc[:147],
                                   isolation_forest_flags(changed, 100).iloc[:147])


def test_planted_spike_and_drop_are_found(series):
    series.iloc[200] *= 3
    series.iloc[210] *= 0.2
    scores = robust_scores(series)
    assert scores["direction"].iloc[200] == "spike"
    assert scores["direction"].iloc[210] == "drop"


def test_features_never_look_closer_than_seven_days(series):
    changed = series.copy()
    changed.iloc[-7:] = 1e9
    pd.testing.assert_frame_equal(make_features(series), make_features(changed))


@pytest.mark.parametrize("name", list(MODELS))
def test_models_forecast_the_next_seven_days(series, name):
    predicted = MODELS[name](series)
    assert len(predicted) == 7 and predicted.index[0] == series.index[-1] + pd.Timedelta(days=1)


def test_backtest_trains_on_earlier_dates_only(series):
    result = backtest(series, weeks=3)
    assert (result["made_on"] < result["target_date"]).all()
    assert len(result) == 3 * 7 * len(MODELS)


def test_contributions_add_up_to_total_change():
    end = date(2011, 1, 14)
    lines = pd.DataFrame({
        "sale_date": [date(2011, 1, d) for d in (1, 2, 3, 4, 8, 9, 10, 11)],
        "country": list("ABCDABCE"),
        "revenue": [10, 20, 30, 40, 15, 5, 90, 7],
    })
    table = summary.contributions(lines, end, "country", top=2)
    assert table["change"].sum() == pytest.approx((15 + 5 + 90 + 7) - 100)
    assert table["country"].iloc[-1] == "All others"
    assert "rose" in summary.sentence(table, table.rename(columns={"country": "description"}), end)


def test_answer_comparison():
    expected = pd.DataFrame({"country": ["France", "Spain"]})
    assert same_answer(expected, pd.DataFrame({"c": ["France", "Spain"], "total": [2, 1]}))
    assert not same_answer(expected, pd.DataFrame({"c": ["Spain", "France"]}))
    assert not same_answer(expected, pd.DataFrame({"c": ["France"]}))


def test_easter_sunday_is_expected_to_be_closed():
    assert expected_closed(pd.to_datetime(["2010-04-04", "2011-04-24", "2011-04-17"])).tolist() == [True, True, False]


def test_closing_on_a_holiday_is_not_an_anomaly(series):
    series.loc["2010-05-03"] = 0.0   # bank holiday
    series.loc["2010-05-12"] = 0.0   # ordinary Wednesday
    scores = robust_scores(series)
    assert not scores.loc["2010-05-03", "is_anomaly"]
    assert scores.loc["2010-05-12", "direction"] == "drop"
