"""Altair charts for a dark surface. Colours are colour-blind checked and follow the entity."""
import altair as alt
import pandas as pd

BLUE, ORANGE, AQUA, VIOLET = "#338ced", "#e76624", "#00a888", "#9887ef"
CRITICAL, GOOD = "#ff6b6b", "#2fbf71"
ACTUAL, MUTED, GRID, INK = "#e8edf7", "#5b6785", "#1d2745", "#93a0bd"
RAMP = ["#16213f", "#1d3a73", "#2458ab", "#338ced", "#8cc4ff"]


def _style(chart, height: int):
    return (
        chart.properties(height=height, background="transparent")
        .configure_view(strokeWidth=0)
        .configure_axis(gridColor=GRID, domain=False, ticks=False, labelColor=INK, titleColor=INK,
                        labelFontSize=12, labelPadding=8)
        .configure_legend(orient="top", title=None, labelColor="#c8d2ea", labelFontSize=12, symbolStrokeWidth=3)
    )


def _money(currency: str) -> str:
    if currency == "₹":
        return ("'₹' + (datum.value >= 1e7 ? format(datum.value/1e7, '.1f') + ' Cr' : "
                "datum.value >= 1e5 ? format(datum.value/1e5, '.1f') + ' L' : format(datum.value, ','))")
    return f"'{currency}' + format(datum.value, '~s')"


def _fade(colour: str, strength: float = 0.45) -> alt.Gradient:
    rgb = ",".join(str(int(colour[i: i + 2], 16)) for i in (1, 3, 5))
    return alt.Gradient(gradient="linear", x1=1, x2=1, y1=1, y2=0, stops=[
        alt.GradientStop(color=f"rgba({rgb},0)", offset=0), alt.GradientStop(color=f"rgba({rgb},{strength})", offset=1)])


def trend(daily: pd.DataFrame, currency: str) -> alt.LayerChart:
    d = daily.reset_index()[["day", "revenue"]].copy()
    d["average"] = d["revenue"].rolling(7, min_periods=1).mean()
    hover = alt.selection_point(fields=["day"], nearest=True, on="pointerover", empty=False, clear="pointerout")
    base = alt.Chart(d)
    x = alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%d %b"))
    y = alt.Y("average:Q", title=None, axis=alt.Axis(labelExpr=_money(currency), tickCount=5))
    area = base.mark_area(interpolate="monotone", color=_fade(BLUE), line={"color": BLUE, "strokeWidth": 2.5}).encode(x=x, y=y)
    dots = base.transform_filter("datum.revenue > 0").mark_circle(size=22, color="#8cc4ff", opacity=0.45).encode(x=x, y="revenue:Q")
    rule = base.mark_rule(color=MUTED).encode(
        x=x, opacity=alt.condition(hover, alt.value(1), alt.value(0)),
        tooltip=[alt.Tooltip("day:T", title="Date", format="%a %d %b %Y"),
                 alt.Tooltip("revenue:Q", title="That day", format=",.0f"),
                 alt.Tooltip("average:Q", title="7-day average", format=",.0f")]).add_params(hover)
    point = base.mark_point(filled=True, size=110, color="#ffffff", stroke=BLUE, strokeWidth=3).encode(
        x=x, y=y).transform_filter(hover)
    return _style(alt.layer(area, dots, rule, point), 330)


def donut(frame: pd.DataFrame, centre: str, caption: str) -> alt.LayerChart:
    """Two or three slices: `name`, `value`."""
    names = frame["name"].tolist()
    arc = alt.Chart(frame).mark_arc(innerRadius=78, outerRadius=108, cornerRadius=6, padAngle=0.025).encode(
        theta=alt.Theta("value:Q", stack=True),
        color=alt.Color("name:N", scale=alt.Scale(domain=names, range=[BLUE, ORANGE, AQUA][: len(names)]),
                        legend=alt.Legend(orient="bottom")),
        tooltip=["name:N", alt.Tooltip("value:Q", title="Revenue", format=",.0f")])
    big = alt.Chart(pd.DataFrame({"t": [centre]})).mark_text(fontSize=28, fontWeight=800, color="#f4f7ff", dy=-6).encode(text="t:N")
    small = alt.Chart(pd.DataFrame({"t": [caption]})).mark_text(fontSize=12, color=INK, dy=18).encode(text="t:N")
    return _style(alt.layer(arc, big, small), 290)


def heatmap(daily: pd.DataFrame) -> alt.Chart:
    """A calendar: one square per day, weeks across, weekdays down."""
    d = daily.reset_index()[["day", "revenue"]].copy()
    d["week"] = d["day"] - pd.to_timedelta(d["day"].dt.dayofweek, unit="D")
    d["weekday"] = d["day"].dt.strftime("%a")
    chart = alt.Chart(d).mark_rect(cornerRadius=3, stroke="#0f172b", strokeWidth=3).encode(
        x=alt.X("yearmonthdate(week):O", title=None,
                axis=alt.Axis(labelExpr="date(datum.value) <= 7 ? timeFormat(datum.value, '%b') : ''", labelAngle=0)),
        y=alt.Y("weekday:O", title=None, sort=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                axis=alt.Axis(labelOverlap=False)),
        color=alt.Color("revenue:Q", scale=alt.Scale(range=RAMP),
                        legend=alt.Legend(format="~s", orient="top", gradientLength=220)),
        tooltip=[alt.Tooltip("day:T", title="Date", format="%a %d %b %Y"),
                 alt.Tooltip("revenue:Q", title="Revenue", format=",.0f")])
    return _style(chart, 230)


def anomalies(scores: pd.DataFrame, currency: str) -> alt.LayerChart:
    x = alt.X("day:T", title=None, axis=alt.Axis(grid=False))
    y_axis = alt.Axis(labelExpr=_money(currency), tickCount=5)
    # Closed days would turn the lines into a comb, so only trading or flagged days are drawn.
    base = alt.Chart(scores[(scores["revenue"] > 0) | scores["is_anomaly"]])
    actual = base.mark_area(color=_fade(BLUE, 0.35), line={"color": BLUE, "strokeWidth": 1.4}).encode(
        x=x, y=alt.Y("revenue:Q", title=None, axis=y_axis))
    expected = base.mark_line(color="#aab6d4", strokeWidth=1.2, strokeDash=[4, 4], opacity=0.7).encode(x=x, y="expected:Q")
    flagged = scores[scores["is_anomaly"]].assign(kind=lambda d: d["direction"].str.title())
    colour = alt.Scale(domain=["Spike", "Drop"], range=[GOOD, CRITICAL])
    glow = alt.Chart(flagged).mark_circle(size=520, opacity=0.22).encode(x=x, y="revenue:Q", color=alt.Color("kind:N", scale=colour))
    marks = alt.Chart(flagged).mark_point(size=130, filled=True, opacity=1, stroke="#0a0f1e", strokeWidth=1.5).encode(
        x=x, y="revenue:Q", color=alt.Color("kind:N", scale=colour),
        shape=alt.Shape("kind:N", scale=alt.Scale(domain=["Spike", "Drop"], range=["triangle-up", "triangle-down"]), legend=None),
        tooltip=[alt.Tooltip("day:T", title="Date", format="%a %d %b %Y"), alt.Tooltip("kind:N", title="Type"),
                 alt.Tooltip("revenue:Q", format=",.0f"), alt.Tooltip("expected:Q", format=",.0f")])
    return _style(alt.layer(actual, expected, glow, marks), 380).interactive(bind_y=False)


def ahead(long: pd.DataFrame, currency: str, names: list[str]) -> alt.LayerChart:
    """Recent actuals followed by the forecasts. `long` has day, series, value."""
    colours = alt.Scale(domain=names, range=[ACTUAL, BLUE, AQUA, ORANGE][: len(names)])
    x = alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%d %b"))
    future = long[long["series"] != "Actual"]
    window = pd.DataFrame({"start": [future["day"].min() - pd.Timedelta(hours=12)],
                           "end": [future["day"].max() + pd.Timedelta(hours=12)]})
    shade = alt.Chart(window).mark_rect(color=VIOLET, opacity=0.10).encode(x="start:T", x2="end:T")
    lines = alt.Chart(long).mark_line(interpolate="monotone", strokeWidth=2.5,
                                      point=alt.OverlayMarkDef(size=45, filled=True)).encode(
        x=x, y=alt.Y("value:Q", title=None, axis=alt.Axis(labelExpr=_money(currency), tickCount=5)),
        color=alt.Color("series:N", scale=colours),
        tooltip=[alt.Tooltip("day:T", format="%a %d %b %Y"), "series:N", alt.Tooltip("value:Q", format=",.0f")])
    return _style(alt.layer(shade, lines), 340)


def weekly_backtest(weekly: pd.DataFrame, currency: str, names: list[str]) -> alt.Chart:
    """Grouped bars: weekly actual against each model."""
    colours = alt.Scale(domain=names, range=[ACTUAL, BLUE, AQUA, ORANGE][: len(names)])
    chart = alt.Chart(weekly).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
        x=alt.X("week:N", title=None, sort=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("series:N", sort=names),
        y=alt.Y("value:Q", title=None, axis=alt.Axis(labelExpr=_money(currency), tickCount=5)),
        color=alt.Color("series:N", scale=colours),
        tooltip=["week:N", "series:N", alt.Tooltip("value:Q", format=",.0f")])
    return _style(chart, 300)


def answer_bars(frame: pd.DataFrame, label: str, value: str) -> alt.Chart:
    chart = alt.Chart(frame).mark_bar(color=BLUE, cornerRadiusEnd=5, height=18).encode(
        y=alt.Y(f"{label}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=240)),
        x=alt.X(f"{value}:Q", title=None),
        tooltip=[f"{label}:N", alt.Tooltip(f"{value}:Q", format=",.2f")])
    return _style(chart, max(150, 32 * len(frame)))
