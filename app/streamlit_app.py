"""SalesPulse dashboard. Reads through the read-only database role only."""
import pandas as pd
import streamlit as st

import charts
import ui
from salespulse import assistant, config, db, metrics, summary

QUESTION_LIMIT = 10
PERIODS = {"30 days": 30, "90 days": 90, "6 months": 180, "1 year": 365, "All time": None}
MODEL_NAMES = {"lightgbm": "LightGBM", "weekday_average": "4-week average", "seasonal_naive": "Same as last week"}
ACCENTS = ["#4f8ff7", "#8b6cf6", "#19c3a5", "#f59e4b"]
LABEL, CUR, PREFIX = "UK online gift retailer", "£", ""

st.set_page_config(page_title="SalesPulse", page_icon=":material/monitoring:", layout="wide")
ui.style()


@st.cache_data(ttl=300)
def load_daily() -> pd.DataFrame:
    with db.connect_readonly() as conn:
        return metrics.daily_sales(conn)


@st.cache_data(ttl=300)
def load_table(query: str, params: tuple | None = None) -> pd.DataFrame:
    with db.connect_readonly() as conn:
        return db.query_frame(conn, query, params)


def money(value: float) -> str:
    size, sign = abs(value), "-" if value < 0 else ""
    steps = [(1e7, "Cr"), (1e5, "L")] if CUR == "₹" else [(1e6, "M"), (1e3, "K")]
    for limit, suffix in steps:
        if size >= limit:
            return f"{sign}{CUR}{size / limit:,.{2 if size >= 1e6 else 1}f}{suffix}"
    return f"{sign}{CUR}{size:,.0f}"


def overview() -> None:
    daily = load_daily()
    last = daily.index[-1]
    ui.hero("Performance", "Sales overview", LABEL, f"Data to {last:%d %b %Y}")
    choice = st.segmented_control("Period", list(PERIODS), default="6 months", label_visibility="collapsed")
    days = PERIODS[choice or "6 months"] or len(daily)
    view = daily.iloc[-days:]
    before = daily.iloc[-2 * days: -days] if len(daily) >= 2 * days else None
    weekly = view.resample("W").sum(numeric_only=True)

    def totals(frame):
        orders = frame["orders"].sum()
        return [frame["revenue"].sum(), orders, frame["units"].sum(), frame["gross_revenue"].sum() / max(orders, 1)]

    now, past = totals(view), totals(before) if before is not None else [None] * 4
    sparks = [weekly["revenue"], weekly["orders"], weekly["units"], weekly["gross_revenue"] / weekly["orders"].clip(lower=1)]
    texts = [money(now[0]), f"{int(now[1]):,}", f"{int(now[2]):,}", f"{CUR}{now[3]:,.0f}"]
    names = ["Net revenue", "Orders", "Units sold", "Average order value"]
    ui.cards([ui.card(name, text, ui.change(value, old), accent, spark.tolist())
              for name, text, value, old, accent, spark in zip(names, texts, now, past, ACCENTS, sparks)])

    end = last.date()
    with db.connect_readonly() as conn:
        lines = metrics.week_lines(conn, end)
    countries = summary.contributions(lines, end, "country")
    products = summary.contributions(lines, end, "description")
    st.html(f'<div class="insight">✦ &nbsp;<b>This week.</b> {summary.sentence(countries, products, end, CUR)}</div>')

    with ui.panel("trend", "Revenue momentum", "Line is the 7-day average, dots are single trading days."):
        st.altair_chart(charts.trend(view, CUR), width="stretch", theme=None)

    since = view.index[0].date()
    regions = load_table(
        "SELECT country AS name, sum(revenue)::float AS value FROM reporting.sales_lines "
        "WHERE sale_date >= %s GROUP BY 1 ORDER BY 2 DESC", (since,))
    top = load_table(
        "SELECT coalesce(description, stock_code) AS name, sum(revenue)::float AS value "
        "FROM reporting.sales_lines WHERE sale_date >= %s GROUP BY 1 ORDER BY 2 DESC LIMIT 6", (since,))
    home = regions[regions["name"] == "United Kingdom"]["value"].sum()
    split = pd.DataFrame({"name": ["United Kingdom", "Rest of the world"], "value": [home, regions["value"].sum() - home]})
    abroad = regions[regions["name"] != "United Kingdom"].head(6)

    a, b, c = st.columns([1, 1.15, 1.35])
    with a, ui.panel("split", "Home and abroad", "Share of net revenue"):
        share = f"{home / max(regions['value'].sum(), 1):.0%}"
        st.altair_chart(charts.donut(split, share, "United Kingdom"), width="stretch", theme=None)
    with b, ui.panel("abroad", "Top export markets", "Outside the United Kingdom"):
        ui.ranking([(r.name, r.value, money(r.value)) for r in abroad.itertuples(index=False)])
    with c, ui.panel("products", "Best sellers", "Products by net revenue"):
        ui.ranking([(r.name.title(), r.value, money(r.value)) for r in top.itertuples(index=False)])

    with ui.panel("calendar", "Sales calendar", "One square per day over the last year. Brighter means more revenue."):
        st.altair_chart(charts.heatmap(daily.iloc[-365:]), width="stretch", theme=None)


def anomalies() -> None:
    ui.hero("Monitoring", "Unusual days", "Compared with the same weekday in recent weeks, with UK holidays allowed for.")
    scores = load_table("SELECT * FROM reporting.anomalies ORDER BY day")
    if scores.empty:
        st.info("No scores yet. Run: python -m salespulse.cli detect")
        return
    scores["day"] = pd.to_datetime(scores["day"])
    scores[["revenue", "expected"]] = scores[["revenue", "expected"]].astype(float)
    flagged = scores[scores["is_anomaly"]].sort_values("day", ascending=False)
    spikes, drops = flagged[flagged["direction"] == "spike"], flagged[flagged["direction"] == "drop"]
    gap = flagged["revenue"] - flagged["expected"]
    ui.cards([
        ui.card("Days checked", f"{len(scores):,}", "every day with enough history", ACCENTS[0]),
        ui.card("▲ Spikes", str(len(spikes)), "far above normal", charts.GOOD),
        ui.card("▼ Drops", str(len(drops)), "far below normal", charts.CRITICAL),
        ui.card("Biggest surprise", money(gap.max() if len(gap) else 0), "above the expected revenue", ACCENTS[1]),
    ])
    with ui.panel("timeline", "Timeline", "Blue is actual, dashed is expected, closed days are skipped. Scroll to zoom, drag to move."):
        st.altair_chart(charts.anomalies(scores, CUR), width="stretch", theme=None)

    with ui.panel("flagged", "Flagged days", "Newest first"):
        kind = st.segmented_control("Show", ["All", "Spikes", "Drops"], default="All", label_visibility="collapsed")
        rows = {"Spikes": spikes, "Drops": drops}.get(kind, flagged)
        table = rows.assign(type=rows["direction"].map({"spike": "▲ Spike", "drop": "▼ Drop"}),
                            change=rows["revenue"] - rows["expected"])[["day", "type", "revenue", "expected", "change"]]
        st.dataframe(table, hide_index=True, width="stretch", column_config={
            "day": st.column_config.DateColumn("Date", format="ddd, DD MMM YYYY"),
            "type": "Type",
            "revenue": st.column_config.NumberColumn(f"Actual ({CUR})", format="localized"),
            "expected": st.column_config.NumberColumn(f"Expected ({CUR})", format="localized"),
            "change": st.column_config.NumberColumn(f"Difference ({CUR})", format="localized"),
        })
        st.download_button("Download as CSV", table.to_csv(index=False), "unusual_days.csv", icon=":material/download:")


def forecast() -> None:
    daily = load_daily()
    ui.hero("Planning", "The next 7 days", "A machine-learning model, shown next to the simple rules it has to beat.",
            f"Forecast made from data to {daily.index[-1]:%d %b %Y}")
    ahead = load_table(
        "SELECT target_date AS day, model, revenue::float AS value FROM reporting.forecasts "
        "WHERE made_on = (SELECT max(made_on) FROM reporting.forecasts) ORDER BY 1")
    if ahead.empty:
        st.info("No forecast yet. Run: python -m salespulse.cli forecast")
        return
    ahead["day"] = pd.to_datetime(ahead["day"])
    totals = ahead.groupby("model")["value"].sum()
    recent = daily["revenue"].iloc[-7:].sum()
    results = config.EVAL_DIR / f"{PREFIX}forecast_results.csv"
    accuracy = pd.read_csv(results).set_index("model")["wape"].to_dict() if results.exists() else {}
    items = [ui.card("Last 7 days", money(recent), "actual revenue", "#93a0bd")]
    for (key, name), accent in zip(MODEL_NAMES.items(), ["#338ced", "#00a888", "#e76624"]):
        note = f"past error {accuracy[key]:.1%}" if key in accuracy else ""
        items.append(ui.card(name, money(totals.get(key, 0)), note, accent))
    ui.cards(items)

    model = ahead[ahead["model"] == "lightgbm"]
    st.html('<div class="ptitle">Day by day</div><div class="psub">LightGBM forecast</div>')
    st.html('<div class="days">' + "".join(
        f'<div class="day {"off" if r.value < 100 else ""}"><div class="d">{r.day:%a %d}</div>'
        f'<div class="v">{"Closed" if r.value < 100 else money(r.value)}</div></div>'
        for r in model.itertuples()) + "</div>")

    history = daily["revenue"].iloc[-28:].reset_index().set_axis(["day", "value"], axis=1)
    long = pd.concat([history.assign(series="Actual"),
                      ahead.assign(series=ahead["model"].map(MODEL_NAMES))[["day", "value", "series"]]])
    names = ["Actual", *MODEL_NAMES.values()]
    with ui.panel("ahead", "Four weeks back, one week ahead", "The shaded area is the forecast."):
        st.altair_chart(charts.ahead(long, CUR, names), width="stretch", theme=None)

    detail = config.EVAL_DIR / f"{PREFIX}forecast_backtest.csv"
    if detail.exists():
        past = pd.read_csv(detail, parse_dates=["target_date", "made_on"])
        past["week"] = (past["made_on"] + pd.Timedelta(days=1)).dt.strftime("%d %b")
        predicted = past.groupby(["week", "made_on", "model"], as_index=False)["predicted"].sum()
        predicted = predicted.assign(series=predicted["model"].map(MODEL_NAMES), value=predicted["predicted"])
        actual = past.drop_duplicates("target_date").groupby(["week", "made_on"], as_index=False)["actual"].sum()
        actual = actual.assign(series="Actual", value=actual["actual"])
        weekly = pd.concat([actual, predicted]).sort_values("made_on")[["week", "series", "value"]]
        with ui.panel("backtest", "Track record: weekly totals",
                      "Each week was forecast using only earlier data. Error on the cards is daily WAPE, lower is better."):
            st.altair_chart(charts.weekly_backtest(weekly, CUR, names), width="stretch", theme=None)


EXAMPLES = [
    ("🌍", "Top 5 countries by revenue"),
    ("📅", "Which month had the highest revenue?"),
    ("🏆", "10 best selling products by units"),
    ("⚠️", "List the 5 latest unusual days"),
]


def show_answer(question: str) -> None:
    st.chat_message("user").write(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Writing and checking the SQL..."):
                query = assistant.generate_sql(question)
            if query.upper().startswith("CANNOT_ANSWER"):
                st.warning("This cannot be answered from the sales data.")
                return
            with db.connect_readonly() as conn:
                result = assistant.run_query(conn, query)
            if len(result.columns) == 2 and 1 < len(result) <= 25:
                chart = result.copy()
                label, value = chart.columns
                numbers = pd.to_numeric(chart[value], errors="coerce")
                if numbers.notna().all():
                    chart[value], chart[label] = numbers.astype(float), chart[label].astype(str)
                    st.altair_chart(charts.answer_bars(chart, label, value), width="stretch", theme=None)
            st.dataframe(result, hide_index=True, width="stretch")
            with st.expander("SQL used"):
                st.code(query, language="sql")
        except Exception as error:
            st.error(f"Could not answer: {error}")


def ask() -> None:
    ui.hero("Assistant", "Ask your data", "Plain English in, checked SQL and an answer out.", "Read-only access")
    config.load_env()
    import os
    ready = bool(os.environ.get("GEMINI_API_KEY"))
    if not ready:
        st.html('<div class="insight"><b>One step left to switch this on.</b> Get a free key at aistudio.google.com, '
                'add it after GEMINI_API_KEY= in the .env file, then restart the dashboard.</div>')
    used = st.session_state.setdefault("questions_used", 0)
    closed = not ready or used >= QUESTION_LIMIT
    picked = None
    for column, (number, (icon, text)) in zip(st.columns(len(EXAMPLES)), enumerate(EXAMPLES)):
        if column.button(f"{icon}  {text}", key=f"example_{number}", width="stretch", disabled=closed):
            picked = text
    typed = st.chat_input("Ask a question about the sales", max_chars=300, disabled=closed) or picked
    st.caption(f"{used} of {QUESTION_LIMIT} questions used. Always check the SQL before trusting an answer.")
    if typed and st.session_state["questions_used"] < QUESTION_LIMIT:
        st.session_state["questions_used"] += 1
        show_answer(typed)
    a, b, c = st.columns(3)
    for column, key, title, text in (
        (a, "how1", "1 · Write", "Gemini turns your question into a single SQL query."),
        (b, "how2", "2 · Check", "Only a read-only SELECT on approved views is allowed through."),
        (c, "how3", "3 · Run", "A restricted database role runs it with a time and row limit."),
    ):
        with column, ui.panel(key, title, text):
            pass


st.logo(str(config.ROOT / "app" / "logo.svg"), size="large")
page = st.navigation([
    st.Page(overview, title="Overview", icon=":material/dashboard:", default=True),
    st.Page(anomalies, title="Anomalies", icon=":material/notification_important:"),
    st.Page(forecast, title="Forecast", icon=":material/insights:"),
    st.Page(ask, title="Assistant", icon=":material/auto_awesome:"),
])
with st.sidebar:
    info = load_table("SELECT count(*) AS lines, min(sale_date) AS first, max(sale_date) AS last FROM reporting.sales_lines")
    first, lines = info["first"].iloc[0], info["lines"].iloc[0]
    st.html(f'<div class="side"><b><span class="dot"></span>Pipeline data loaded</b>{LABEL}<br>{lines:,} sales lines<br>'
            f'{first:%b %Y} to {info["last"].iloc[0]:%b %Y}<br>UCI Online Retail II</div>')
page.run()
