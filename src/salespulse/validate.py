"""Cleaning rules (see docs/data_notes.md) and a Pandera contract for accepted rows."""
import pandas as pd
import pandera.pandas as pa

# Stock codes that are fees, postage or bookkeeping entries rather than products.
NON_PRODUCT_CODES = {
    "POST", "DOT", "M", "C2", "C3", "D", "S", "B", "BANK CHARGES", "ADJUST", "ADJUST2",
    "AMAZONFEE", "CRUK", "TEST001", "TEST002",
}

SALES_COLUMNS = [
    "invoice", "stock_code", "description", "quantity", "invoice_ts",
    "sale_date", "price", "customer_id", "country", "is_cancellation",
]
REJECTED_COLUMNS = [
    "invoice", "stock_code", "description", "quantity", "invoice_ts",
    "sale_date", "price", "country", "reason",
]

SALES_SCHEMA = pa.DataFrameSchema(
    {
        "invoice": pa.Column(str, pa.Check.str_matches(r"^C?\d+$")),
        "stock_code": pa.Column(str, pa.Check.str_length(min_value=1)),
        "quantity": pa.Column(int, pa.Check.ne(0)),
        "price": pa.Column(float, pa.Check.gt(0)),
        "country": pa.Column(str),
        "is_cancellation": pa.Column(bool),
    },
    # A cancellation takes stock back, a sale sends it out.
    checks=pa.Check(lambda d: d["is_cancellation"] == (d["quantity"] < 0), name="sign_matches_type"),
)


def clean(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split raw rows into accepted rows and rejected rows with the first failing reason."""
    d = raw.copy().reset_index(drop=True)
    d["invoice"] = d["invoice"].astype(str).str.strip()
    d["stock_code"] = d["stock_code"].astype(str).str.strip()
    d["sale_date"] = d["invoice_ts"].dt.date
    d["is_cancellation"] = d["invoice"].str.startswith("C")

    rules = [
        ("duplicate_row", d.duplicated(subset=list(raw.columns))),
        ("invalid_invoice", ~d["invoice"].str.match(r"^C?\d+$")),
        ("non_product_code", d["stock_code"].str.upper().isin(NON_PRODUCT_CODES)),
        ("non_positive_price", ~(d["price"] > 0)),
        ("zero_quantity", d["quantity"] == 0),
        ("negative_quantity_without_cancellation", (d["quantity"] < 0) & ~d["is_cancellation"]),
        ("positive_quantity_on_cancellation", (d["quantity"] > 0) & d["is_cancellation"]),
    ]
    reason = pd.Series(pd.NA, index=d.index, dtype="object")
    for name, failed in rules:
        reason[failed & reason.isna()] = name

    good = d[reason.isna()].copy()
    good["customer_id"] = good["customer_id"].astype("Int64")
    good = good[SALES_COLUMNS]
    if not good.empty:
        SALES_SCHEMA.validate(good, lazy=True)

    rejected = d[reason.notna()].copy()
    rejected["reason"] = reason[reason.notna()]
    return good, rejected[REJECTED_COLUMNS]
