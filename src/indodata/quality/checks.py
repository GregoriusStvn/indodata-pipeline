"""Deterministic data quality gate run against Silver/Gold warehouse tables."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from indodata.models import CleanEarthquake, CleanFxRate, QualityCheckResult


class DataQualityError(RuntimeError):
    """Raised when one or more critical data quality checks fail."""


def _make_check(
    run_id: str,
    check_name: str,
    dataset: str,
    failed_count: int,
    details: str,
) -> QualityCheckResult:
    now = datetime.now(UTC)
    return QualityCheckResult(
        check_id=f"{run_id}__{check_name}",
        run_id=run_id,
        check_name=check_name,
        dataset=dataset,  # type: ignore[arg-type]
        passed=failed_count == 0,
        failed_count=failed_count,
        details=details,
        checked_at=now,
    )


def evaluate_quality_checks(
    run_id: str,
    earthquakes: list[CleanEarthquake],
    fx_rates: list[CleanFxRate],
) -> list[QualityCheckResult]:
    """Run all 7 automated quality assertions and return structured results."""
    results: list[QualityCheckResult] = []

    # 1. Non-null earthquake keys & region labels
    bad_keys = sum(
        1 for eq in earthquakes if not eq.event_key.strip() or not eq.region_name.strip()
    )
    results.append(
        _make_check(
            run_id,
            "no_null_earthquake_keys",
            "earthquakes",
            bad_keys,
            f"Checked {len(earthquakes)} earthquake rows for non-empty event_key & region_name.",
        )
    )

    # 2. Coordinates within Indonesia bounding box (-15..10 lat, 90..145 lon)
    out_of_bbox = sum(
        1
        for eq in earthquakes
        if not (
            Decimal("-15.0") <= eq.latitude <= Decimal("10.0")
            and Decimal("90.0") <= eq.longitude <= Decimal("145.0")
        )
    )
    results.append(
        _make_check(
            run_id,
            "valid_indonesia_bbox",
            "earthquakes",
            out_of_bbox,
            "Coordinates must lie within Indonesia bounding box (lat -15..10, lon 90..145).",
        )
    )

    # 3. Magnitude range (0, 10]
    bad_mag = sum(
        1 for eq in earthquakes if not (Decimal("0") < eq.magnitude <= Decimal("10"))
    )
    results.append(
        _make_check(
            run_id,
            "valid_magnitude_range",
            "earthquakes",
            bad_mag,
            "Earthquake magnitude must be within (0, 10].",
        )
    )

    # 4. Depth >= 0 km
    bad_depth = sum(1 for eq in earthquakes if eq.depth_km < Decimal("0"))
    results.append(
        _make_check(
            run_id,
            "valid_depth_positive",
            "earthquakes",
            bad_depth,
            "Earthquake hypocenter depth_km must be >= 0.",
        )
    )

    # 5. No duplicate event keys
    seen_keys: set[str] = set()
    dup_count = 0
    for eq in earthquakes:
        if eq.event_key in seen_keys:
            dup_count += 1
        seen_keys.add(eq.event_key)
    results.append(
        _make_check(
            run_id,
            "no_duplicate_earthquakes",
            "earthquakes",
            dup_count,
            "Earthquake event_key values must be unique across merged feeds.",
        )
    )

    # 6. FX rates strictly positive
    bad_fx = sum(
        1
        for fx in fx_rates
        if fx.rate_from_idr <= 0 or fx.idr_per_unit <= Decimal("0")
    )
    results.append(
        _make_check(
            run_id,
            "valid_fx_positive_rates",
            "fx_rates",
            bad_fx,
            f"Checked {len(fx_rates)} FX rows for strictly positive rates.",
        )
    )

    # 7. No extreme daily FX spike (> 25% day-over-day jump)
    by_currency: dict[str, list[CleanFxRate]] = {}
    for fx in fx_rates:
        by_currency.setdefault(fx.target_currency, []).append(fx)

    spike_count = 0
    for rows in by_currency.values():
        ordered = sorted(rows, key=lambda r: r.rate_date)
        for idx in range(1, len(ordered)):
            prev_val = ordered[idx - 1].idr_per_unit
            curr_val = ordered[idx].idr_per_unit
            if prev_val > 0:
                pct_change = abs((curr_val - prev_val) / prev_val)
                if pct_change > Decimal("0.25"):
                    spike_count += 1

    results.append(
        _make_check(
            run_id,
            "fx_no_extreme_spike",
            "fx_rates",
            spike_count,
            "Day-over-day FX rate change must not exceed 25%.",
        )
    )

    return results
