"""Week-on-week change and what drove it. No LLM involved."""
from datetime import date, timedelta

import pandas as pd


def contributions(lines: pd.DataFrame, end: date, by: str, top: int = 5) -> pd.DataFrame:
    """Change in revenue per group between the week ending `end` and the week before.

    The top movers are listed and the rest are combined, so the rows add up to the total change.
    """
    this_start = end - timedelta(days=6)
    last_start = this_start - timedelta(days=7)
    d = lines[(lines["sale_date"] >= last_start) & (lines["sale_date"] <= end)]
    period = d["sale_date"].map(lambda day: "this_week" if day >= this_start else "last_week")
    table = (
        d.assign(period=period, revenue=d["revenue"].astype(float))
        .pivot_table(index=by, columns="period", values="revenue", aggfunc="sum", fill_value=0.0)
        .reindex(columns=["last_week", "this_week"], fill_value=0.0)
    )
    table["change"] = table["this_week"] - table["last_week"]
    table = table.sort_values("change", key=abs, ascending=False)
    head, tail = table.iloc[:top], table.iloc[top:]
    if not tail.empty:
        head = pd.concat([head, pd.DataFrame([tail.sum()], index=["All others"])])
    head.index.name = by
    head.columns.name = None
    return head.reset_index()


def sentence(countries: pd.DataFrame, products: pd.DataFrame, end: date, currency: str = "£") -> str:
    last, this = countries["last_week"].sum(), countries["this_week"].sum()
    change = this - last
    direction = "rose" if change > 0 else "fell" if change < 0 else "did not change"
    percent = f" ({abs(change) / abs(last):.1%})" if last and change else ""
    amount = f" by {currency}{abs(change):,.0f}{percent}" if change else ""
    text = f"In the week ending {end:%d %b %Y}, revenue {direction}{amount}, to {currency}{this:,.0f}."

    def biggest(table: pd.DataFrame, column: str) -> str | None:
        named = table[table[column] != "All others"]
        if named.empty:
            return None
        row = named.iloc[0]
        sign = "+" if row["change"] >= 0 else "-"
        return f"{str(row[column]).strip()} ({sign}{currency}{abs(row['change']):,.0f})"

    movers = [(label, biggest(t, c)) for label, t, c in
              (("country", countries, "country"), ("product", products, "description"))]
    parts = [f"the {label} with the largest change was {value}" for label, value in movers if value]
    if parts:
        joined = " and ".join(parts)
        text += f" {joined[0].upper()}{joined[1:]}."
    return text
