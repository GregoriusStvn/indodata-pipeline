"""Command-line interface for IndoData Pipeline."""

from __future__ import annotations

import argparse
import json
import sys

import uvicorn

from indodata.api.app import create_app
from indodata.config import Settings
from indodata.pipeline import IndoDataPipeline
from indodata.quality.checks import DataQualityError, evaluate_quality_checks
from indodata.report.generator import generate_daily_report
from indodata.warehouse.base import create_warehouse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="indodata",
        description="IndoData Pipeline: Indonesian public data ETL & mini data warehouse CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_cmd = subparsers.add_parser("run", help="Run the end-to-end ETL pipeline.")
    run_cmd.add_argument(
        "--backfill-days",
        type=int,
        default=None,
        help="Override incremental FX watermark and backfill the last N days.",
    )

    subparsers.add_parser("quality", help="Run data quality checks against existing warehouse.")
    subparsers.add_parser("report", help="Regenerate reports/DAILY_REPORT.md from warehouse.")

    serve_cmd = subparsers.add_parser("serve", help="Start the FastAPI analytics server.")
    serve_cmd.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    serve_cmd.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "run":
        pipeline = IndoDataPipeline(settings=settings)
        try:
            summary = pipeline.run(backfill_days=args.backfill_days)
        except DataQualityError as exc:
            print(f"[QUALITY GATE FAILED] {exc}", file=sys.stderr)
            return 2
        print(summary.model_dump_json(indent=2))
        return 0

    if args.command == "quality":
        warehouse = create_warehouse(settings)
        try:
            warehouse.init_schema()
            earthquakes = warehouse.get_all_clean_earthquakes()
            fx_rates = warehouse.get_all_clean_fx_rates()
            checks = evaluate_quality_checks("manual_quality_check", earthquakes, fx_rates)
            print(json.dumps([c.model_dump(mode="json") for c in checks], indent=2))
            return 0 if all(c.passed for c in checks) else 2
        finally:
            warehouse.close()

    if args.command == "report":
        warehouse = create_warehouse(settings)
        try:
            warehouse.init_schema()
            output = generate_daily_report(warehouse, settings.report_path)
            print(f"Report written to {output}")
            return 0
        finally:
            warehouse.close()

    if args.command == "serve":
        app = create_app(settings=settings)
        uvicorn.run(app, host=args.host, port=args.port)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
