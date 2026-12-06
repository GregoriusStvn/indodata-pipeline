"""Generates a Markdown summary report from warehouse analytics & metadata."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from indodata.warehouse.base import WarehouseStore


def _fmt_num(value: Any, decimals: int = 2) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.{decimals}f}"


def generate_daily_report(warehouse: WarehouseStore, output_path: Path) -> Path:
    """Query the latest warehouse state and write ``DAILY_REPORT.md``."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    now_utc = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
    runs = warehouse.get_recent_runs(limit=1)
    latest_run = runs[0] if runs else None
    counts = warehouse.get_warehouse_counts()
    quality_checks = warehouse.get_latest_quality_checks(
        latest_run["run_id"] if latest_run else None
    )
    earthquakes = warehouse.query_earthquakes(limit=10)
    fx_latest = warehouse.get_latest_fx_trends()

    lines: list[str] = [
        "# IndoData Pipeline — Daily Analytics & Quality Report",
        "",
        f"> Generated automatically at **{now_utc}** (`backend={warehouse.backend_name}`)",
        "",
        "## 1. Pipeline Run Summary",
        "",
    ]

    if latest_run:
        lines.extend(
            [
                "| Metric | Value |",
                "| :--- | :--- |",
                f"| **Run ID** | `{latest_run['run_id']}` |",
                f"| **Status** | `{latest_run['status']}` |",
                f"| **Quality Gate** | `{'PASS' if latest_run['quality_passed'] else 'FAIL'}` |",
                f"| **Earthquakes Fact Rows** | `{counts.get('fact_earthquakes', 0)}` |",
                f"| **FX Rate Fact Rows** | `{counts.get('fact_fx_rates', 0)}` |",
                f"| **Tracked Regions** | `{counts.get('dim_regions', 0)}` |",
                "",
            ]
        )
    else:
        lines.extend(["No pipeline runs recorded yet.", ""])

    lines.extend(["## 2. Automated Data Quality Gate", ""])
    if quality_checks:
        lines.extend(
            [
                "| Check Name | Dataset | Status | Failed Rows | Details |",
                "| :--- | :--- | :--- | ---: | :--- |",
            ]
        )
        for chk in quality_checks:
            status_badge = "PASS" if chk["passed"] else "FAIL"
            lines.append(
                f"| `{chk['check_name']}` | `{chk['dataset']}` | **{status_badge}** | "
                f"{chk['failed_count']} | {chk['details']} |"
            )
        lines.append("")
    else:
        lines.extend(["No quality check results available.", ""])

    lines.extend(["## 3. Latest IDR Exchange Rates (with 7-Day Moving Average)", ""])
    if fx_latest:
        fx_date = fx_latest[0]["rate_date"]
        lines.extend(
            [
                f"Reference Date: **{fx_date}**",
                "",
                "| Currency | Name | IDR / Unit | Prev Day (IDR) | Daily Change | 7D MA (IDR) |",
                "| :--- | :--- | ---: | ---: | ---: | ---: |",
            ]
        )
        for fx in fx_latest:
            change = fx["daily_change_pct"]
            change_str = f"{float(change):+.2f}%" if change is not None else "-"
            lines.append(
                f"| `{fx['currency_code']}` | {fx['currency_name']} | "
                f"Rp {_fmt_num(fx['idr_per_unit'], 2)} | "
                f"Rp {_fmt_num(fx['prev_day_idr'], 2)} | "
                f"{change_str} | "
                f"Rp {_fmt_num(fx['ma_7d_idr'], 2)} |"
            )
        lines.append("")
    else:
        lines.extend(["No FX rate data available.", ""])

    lines.extend(["## 4. Recent BMKG Earthquake Events (Top 10)", ""])
    if earthquakes:
        lines.extend(
            [
                "| Time (UTC) | Mag | Depth (km) | Category | Region | Tsunami | Felt / MMI |",
                "| :--- | ---: | ---: | :--- | :--- | :--- | :--- |",
            ]
        )
        for eq in earthquakes:
            tsunami = "ALERT" if eq["tsunami_potential"] else "No"
            mmi = f"MMI {eq['max_mmi']}" if eq["max_mmi"] else "-"
            raw_dt = eq["occurred_at_utc"]
            if isinstance(raw_dt, datetime):
                dt_utc = (
                    raw_dt.replace(tzinfo=UTC)
                    if raw_dt.tzinfo is None
                    else raw_dt.astimezone(UTC)
                )
                occurred = dt_utc.strftime("%Y-%m-%d %H:%M:%S")
            else:
                occurred = str(raw_dt)[:19]
            lines.append(
                f"| `{occurred}` | **{float(eq['magnitude']):.1f}** | "
                f"{float(eq['depth_km']):.0f} | `{eq['depth_category']}` | "
                f"{eq['region_name']} | {tsunami} | {mmi} |"
            )
        lines.append("")
    else:
        lines.extend(["No earthquake records available.", ""])

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path
