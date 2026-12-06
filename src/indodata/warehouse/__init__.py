"""Dual-engine warehouse implementations (DuckDB & PostgreSQL)."""

from indodata.warehouse.base import WarehouseStore, create_warehouse

__all__ = ["WarehouseStore", "create_warehouse"]
