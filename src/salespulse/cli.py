"""Command line entry point: python -m salespulse.cli <command>"""
import argparse
from datetime import date, timedelta

from salespulse import assistant, config, db, ingest, metrics, pipeline, summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="salespulse")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="create tables, views and the read-only role")
    history = commands.add_parser("load-history", help="bulk load everything up to a date")
    history.add_argument("--until", type=date.fromisoformat, default=date(2010, 11, 30))
    commands.add_parser("run-daily", help="replay the next data day")
    replay = commands.add_parser("replay", help="replay several data days")
    group = replay.add_mutually_exclusive_group(required=True)
    group.add_argument("--days", type=int)
    group.add_argument("--all", action="store_true")
    commands.add_parser("detect", help="rescore every day")
    commands.add_parser("forecast", help="forecast the next 7 days")
    commands.add_parser("summary", help="week-on-week summary")
    commands.add_parser("status", help="show what is in the database")
    ask = commands.add_parser("ask", help="ask a question in plain English")
    ask.add_argument("question")
    args = parser.parse_args(argv)

    if args.command == "ask":
        with db.connect_readonly() as conn:
            query, result = assistant.answer(args.question, conn)
        print(query)
        if result is not None:
            print(result.to_string(index=False))
        return

    with db.connect() as conn:
        if args.command == "init-db":
            db.init_schema(conn, config.get("READONLY_PASSWORD"))
            print("Schema, views and read-only role are ready.")
        elif args.command == "load-history":
            source = ingest.read_source()
            first = source["invoice_ts"].min().date()
            with ingest.recorded_run(conn, args.until):
                loaded, rejected = ingest.load_range(conn, source, first, args.until)
                flagged = pipeline.detect(conn)
            print(f"Loaded {loaded:,} rows and rejected {rejected:,} ({first} to {args.until}).")
            print(f"Days flagged as unusual: {flagged}")
        elif args.command in ("run-daily", "replay"):
            _replay(conn, args)
        elif args.command == "detect":
            print(f"Days flagged as unusual: {pipeline.detect(conn)}")
        elif args.command == "forecast":
            print(pipeline.forecast(conn).round(2).to_string())
        elif args.command == "summary":
            end = metrics.revenue_series(conn).index[-1].date()
            lines = metrics.week_lines(conn, end)
            countries = summary.contributions(lines, end, "country")
            products = summary.contributions(lines, end, "description")
            print(summary.sentence(countries, products, end))
            print("\n" + countries.round(2).to_string(index=False))
            print("\n" + products.round(2).to_string(index=False))
        elif args.command == "status":
            for table in ("sales", "rejected_rows", "pipeline_runs", "anomalies", "forecasts"):
                print(f"{table}: {conn.execute(f'SELECT count(*) FROM {table}').fetchone()[0]:,}")
            size = conn.execute("SELECT pg_size_pretty(pg_database_size(current_database()))").fetchone()[0]
            print(f"database size: {size}")
            first, last = conn.execute("SELECT min(sale_date), max(sale_date) FROM sales").fetchone()
            print(f"sales dates: {first} to {last}")
            print(f"next data day: {pipeline.next_date(conn)}")


def _replay(conn, args) -> None:
    source = ingest.read_source()
    last = source["invoice_ts"].max().date()
    day = pipeline.next_date(conn)
    if day is None:
        raise SystemExit("Nothing is loaded yet. Run load-history first.")
    count = 1 if args.command == "run-daily" else (args.days or (last - day).days + 1)
    for _ in range(count):
        if day > last:
            print("The replay has reached the end of the dataset.")
            break
        loaded, rejected = pipeline.run_day(conn, source, day)
        print(f"{day}: loaded {loaded:,}, rejected {rejected:,}", flush=True)
        day += timedelta(days=1)


if __name__ == "__main__":
    main()
