"""Allow only a single read-only SELECT on the reporting views.

This is the first line of defence. The second is the database role, which has no
permission to do anything else even if a query slipped through here.
"""
import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

ALLOWED_VIEWS = {"daily_sales", "sales_lines", "anomalies", "forecasts"}
ROW_LIMIT = 200

_FORBIDDEN_NODES = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter,
    exp.TruncateTable, exp.Command, exp.Copy, exp.Grant, exp.Set, exp.Into, exp.Lock,
)

# Allow-list: any function not named here is refused.
_ALLOWED_FUNCTIONS = {
    "Abs", "And", "Or", "Xor", "ArrayAgg", "Avg", "Case", "Cast", "Ceil", "Coalesce", "Concat",
    "ConcatWs", "Count", "CurrentDate", "CurrentTimestamp", "Date", "DateAdd", "DateFromParts",
    "DateSub", "DateTrunc", "DenseRank", "Exists", "Exp", "Extract", "FirstValue", "Floor",
    "Greatest", "GroupConcat", "If", "Initcap", "Lag", "LastValue", "Lead", "Least", "Left",
    "Length", "Ln", "Log", "Lower", "Max", "Median", "Min", "Mod", "Nullif", "PercentileCont",
    "PercentileDisc", "Pow", "Rank", "Right", "Round", "RowNumber", "Sign", "Split", "SplitPart",
    "Sqrt", "StrPosition", "StrToDate", "Stddev", "StddevPop", "StddevSamp", "Substring", "Sum",
    "TimeToStr", "TimestampTrunc", "Trim", "Upper", "Variance", "VariancePop",
}
_ALLOWED_ANONYMOUS = {"age", "date_part", "to_date"}


class UnsafeSQL(ValueError):
    pass


def check_sql(query: str) -> str:
    """Return the query rewritten from the parsed tree, or raise UnsafeSQL."""
    try:
        statements = [s for s in sqlglot.parse(query, read="postgres") if s is not None]
    except SqlglotError as error:
        raise UnsafeSQL(f"could not parse SQL: {error}") from error
    if len(statements) != 1:
        raise UnsafeSQL("exactly one statement is allowed")
    tree = statements[0]
    if not isinstance(tree, exp.Select):
        raise UnsafeSQL("only SELECT is allowed")

    # PostgreSQL always searches pg_catalog, and a CTE's own body can still reach the real table
    # behind its name, so no table or CTE may use the system prefix.
    for named in tree.find_all(exp.Table, exp.CTE):
        name = named.alias_or_name if isinstance(named, exp.CTE) else named.name
        if name.lower().startswith("pg_"):
            raise UnsafeSQL(f"names starting with pg_ are not allowed: {name}")

    for node in tree.walk():
        if isinstance(node, _FORBIDDEN_NODES):
            raise UnsafeSQL(f"{type(node).__name__} is not allowed")
        # Casting to regclass, regrole and the like looks up system catalogs.
        if isinstance(node, (exp.DataType, exp.ObjectIdentifier)) and \
                node.sql(dialect="postgres").strip('"').lower().startswith("reg"):
            raise UnsafeSQL("system catalog types are not allowed")
        if isinstance(node, exp.Anonymous):
            if node.name.lower() not in _ALLOWED_ANONYMOUS:
                raise UnsafeSQL(f"function {node.name} is not allowed")
        elif isinstance(node, exp.Func) and type(node).__name__ not in _ALLOWED_FUNCTIONS:
            raise UnsafeSQL(f"function {node.sql(dialect='postgres')} is not allowed")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name, schema = table.name.lower(), table.db.lower()
        if table.catalog:
            raise UnsafeSQL("cross-database references are not allowed")
        if not schema and name in cte_names:
            continue
        if schema not in ("", "reporting") or name not in ALLOWED_VIEWS:
            raise UnsafeSQL(f"table {table.sql(dialect='postgres')} is not an approved view")

    return tree.sql(dialect="postgres", comments=False)


def with_row_limit(query: str, limit: int = ROW_LIMIT) -> str:
    return f"SELECT * FROM (\n{query}\n) AS answer LIMIT {int(limit)}"
