"""Environment-driven configuration for IndoData Pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

BackendType = Literal["duckdb", "postgres"]

DEFAULT_FX_SYMBOLS = ("USD", "EUR", "SGD", "JPY", "MYR", "AUD")


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime settings loaded from environment variables or defaults."""

    warehouse_backend: BackendType = "duckdb"
    duckdb_path: Path = Path("data/warehouse.duckdb")
    database_url: str = "postgresql://indodata:indodata@localhost:5432/indodata"
    report_path: Path = Path("reports/DAILY_REPORT.md")
    export_dir: Path = Path("data/exports")
    fx_backfill_days: int = 30
    http_timeout_seconds: float = 15.0
    fx_symbols: tuple[str, ...] = DEFAULT_FX_SYMBOLS

    @classmethod
    def from_env(cls) -> Settings:
        """Build settings from process environment variables."""
        raw_backend = os.getenv("WAREHOUSE_BACKEND", "duckdb").strip().lower()
        backend: BackendType = "postgres" if raw_backend == "postgres" else "duckdb"
        return cls(
            warehouse_backend=backend,
            duckdb_path=Path(os.getenv("DUCKDB_PATH", "data/warehouse.duckdb")),
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql://indodata:indodata@localhost:5432/indodata",
            ),
            report_path=Path(os.getenv("REPORT_PATH", "reports/DAILY_REPORT.md")),
            export_dir=Path(os.getenv("EXPORT_DIR", "data/exports")),
            fx_backfill_days=int(os.getenv("FX_BACKFILL_DAYS", "30")),
            http_timeout_seconds=float(os.getenv("HTTP_TIMEOUT_SECONDS", "15.0")),
        )
