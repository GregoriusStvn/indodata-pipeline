"""Abstract warehouse interface, shared dimension builders, and backend factory."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, datetime
from pathlib import Path
from typing import Any

from indodata.config import Settings
from indodata.models import (
    CleanEarthquake,
    CleanFxRate,
    EtlRunSummary,
    QualityCheckResult,
    RawBmkgEarthquake,
    RawFxRate,
)


def resolve_sql_path(relative_path: str) -> Path:
    """Locate SQL DDL files across editable installs, packages, and Docker."""
    repo_candidate = Path(__file__).resolve().parents[3] / "sql" / relative_path
    if repo_candidate.exists():
        return repo_candidate
    cwd_candidate = Path("sql") / relative_path
    if cwd_candidate.exists():
        return cwd_candidate
    raise FileNotFoundError(f"Could not locate SQL file: sql/{relative_path}")


def build_dim_date_tuple(
    target_date: date,
) -> tuple[int, date, int, int, int, str, int, int, bool]:
    """Build deterministic ``analytics.dim_date`` row values for a date."""
    date_key = int(target_date.strftime("%Y%m%d"))
    quarter = ((target_date.month - 1) // 3) + 1
    iso_dow = target_date.isoweekday()
    return (
        date_key,
        target_date,
        target_date.year,
        quarter,
        target_date.month,
        target_date.strftime("%B"),
        target_date.day,
        iso_dow,
        iso_dow >= 6,
    )


class WarehouseStore(ABC):
    """Contract implemented by DuckDB and PostgreSQL warehouse backends."""

    backend_name: str

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def init_schema(self) -> None: ...

    @abstractmethod
    def start_run(self, run_id: str, started_at: datetime) -> None: ...

    @abstractmethod
    def finish_run(self, summary: EtlRunSummary) -> None: ...

    @abstractmethod
    def get_watermark(self, source_name: str) -> str | None: ...

    @abstractmethod
    def set_watermark(
        self, source_name: str, watermark_value: str, updated_at: datetime
    ) -> None: ...

    @abstractmethod
    def load_raw_earthquakes(self, records: list[RawBmkgEarthquake]) -> int: ...

    @abstractmethod
    def load_raw_fx_rates(self, records: list[RawFxRate]) -> int: ...

    @abstractmethod
    def load_clean_earthquakes(self, records: list[CleanEarthquake]) -> int: ...

    @abstractmethod
    def load_clean_fx_rates(self, records: list[CleanFxRate]) -> int: ...

    @abstractmethod
    def save_quality_checks(self, checks: list[QualityCheckResult]) -> None: ...

    @abstractmethod
    def get_all_clean_earthquakes(self) -> list[CleanEarthquake]: ...

    @abstractmethod
    def get_all_clean_fx_rates(self) -> list[CleanFxRate]: ...

    @abstractmethod
    def get_recent_runs(self, limit: int = 10) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_latest_quality_checks(
        self, run_id: str | None = None
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def query_earthquakes(
        self,
        min_magnitude: float | None = None,
        region: str | None = None,
        depth_category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_earthquake_region_summary(self, limit: int = 25) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_latest_fx_trends(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_fx_history(
        self, currency_code: str, limit: int = 30
    ) -> list[dict[str, Any]]: ...

    @abstractmethod
    def get_warehouse_counts(self) -> dict[str, int]: ...

    def export_parquet(self, export_dir: Path) -> list[Path]:
        """Export analytics fact tables to Parquet when supported by the engine."""
        return []


def create_warehouse(settings: Settings) -> WarehouseStore:
    """Instantiate the configured warehouse backend."""
    if settings.warehouse_backend == "postgres":
        from indodata.warehouse.postgres_store import PostgresWarehouse

        return PostgresWarehouse(settings.database_url)
    from indodata.warehouse.duckdb_store import DuckDBWarehouse

    return DuckDBWarehouse(settings.duckdb_path)
