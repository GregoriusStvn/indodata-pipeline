"""FastAPI application exposing Gold Star Schema analytics & pipeline metadata."""

from collections.abc import Callable, Generator
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query

from indodata import __version__
from indodata.config import Settings
from indodata.warehouse.base import WarehouseStore, create_warehouse


def create_app(
    settings: Settings | None = None,
    warehouse_factory: Callable[[Settings], WarehouseStore] | None = None,
) -> FastAPI:
    """Create configured FastAPI app with per-request warehouse sessions."""
    cfg = settings or Settings.from_env()
    factory = warehouse_factory or create_warehouse

    app = FastAPI(
        title="IndoData Analytics API",
        description=(
            "Analytical REST API over Indonesian public earthquake (BMKG) "
            "and daily IDR exchange rate (Frankfurter) Star Schema warehouse."
        ),
        version=__version__,
    )

    def get_store() -> Generator[WarehouseStore, None, None]:
        store = factory(cfg)
        store.init_schema()
        try:
            yield store
        finally:
            store.close()

    StoreDep = Annotated[WarehouseStore, Depends(get_store)]

    @app.get("/")
    def root() -> dict[str, Any]:
        return {
            "service": "IndoData Analytics API",
            "version": __version__,
            "docs": "/docs",
            "endpoints": [
                "/health",
                "/api/v1/runs",
                "/api/v1/earthquakes",
                "/api/v1/earthquakes/summary",
                "/api/v1/fx/latest",
                "/api/v1/fx/history/{currency}",
            ],
        }

    @app.get("/health")
    def health(store: StoreDep) -> dict[str, Any]:
        return {
            "status": "ok",
            "version": __version__,
            "backend": store.backend_name,
            "counts": store.get_warehouse_counts(),
        }

    @app.get("/api/v1/runs")
    def list_runs(
        store: StoreDep,
        limit: int = Query(default=10, ge=1, le=100),
    ) -> dict[str, Any]:
        runs = store.get_recent_runs(limit=limit)
        return {"count": len(runs), "runs": runs}

    @app.get("/api/v1/earthquakes")
    def list_earthquakes(
        store: StoreDep,
        min_magnitude: float | None = Query(default=None, ge=0.0, le=10.0),
        region: str | None = Query(default=None),
        depth_category: str | None = Query(default=None),
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        if depth_category and depth_category not in {"shallow", "intermediate", "deep"}:
            raise HTTPException(
                status_code=400,
                detail="depth_category must be one of: shallow, intermediate, deep",
            )
        rows = store.query_earthquakes(
            min_magnitude=min_magnitude,
            region=region,
            depth_category=depth_category,
            limit=limit,
        )
        return {"count": len(rows), "items": rows}

    @app.get("/api/v1/earthquakes/summary")
    def earthquake_summary(
        store: StoreDep,
        limit: int = Query(default=25, ge=1, le=100),
    ) -> dict[str, Any]:
        rows = store.get_earthquake_region_summary(limit=limit)
        return {"count": len(rows), "regions": rows}

    @app.get("/api/v1/fx/latest")
    def fx_latest(store: StoreDep) -> dict[str, Any]:
        rows = store.get_latest_fx_trends()
        return {"count": len(rows), "rates": rows}

    @app.get("/api/v1/fx/history/{currency}")
    def fx_history(
        currency: str,
        store: StoreDep,
        limit: int = Query(default=30, ge=1, le=365),
    ) -> dict[str, Any]:
        rows = store.get_fx_history(currency_code=currency, limit=limit)
        if not rows:
            raise HTTPException(
                status_code=404,
                detail=f"No FX history found for currency {currency.upper()}",
            )
        return {"currency": currency.upper(), "count": len(rows), "history": rows}

    return app
