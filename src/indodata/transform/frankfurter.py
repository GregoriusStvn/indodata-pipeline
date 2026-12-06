"""Transformations and metadata enrichment for IDR daily exchange rates."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from indodata.models import CleanFxRate, RawFxRate

CURRENCY_METADATA: dict[str, tuple[str, str]] = {
    "USD": ("US Dollar", "$"),
    "EUR": ("Euro", "€"),
    "SGD": ("Singapore Dollar", "S$"),
    "JPY": ("Japanese Yen", "¥"),
    "MYR": ("Malaysian Ringgit", "RM"),
    "AUD": ("Australian Dollar", "A$"),
}


def transform_fx_records(raw_records: list[RawFxRate]) -> list[CleanFxRate]:
    """Deduplicate raw FX rows and compute exact ``idr_per_unit`` rates."""
    deduped: dict[tuple[object, str, str], RawFxRate] = {}
    for row in raw_records:
        key = (row.rate_date, row.base_currency.upper(), row.target_currency.upper())
        deduped[key] = row

    cleaned: list[CleanFxRate] = []
    for row in deduped.values():
        if row.rate_from_base <= 0:
            raise ValueError(
                f"Invalid FX rate <= 0 for {row.target_currency} on {row.rate_date}"
            )
        idr_per_unit = (Decimal("1") / Decimal(str(row.rate_from_base))).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        cleaned.append(
            CleanFxRate(
                date_key=int(row.rate_date.strftime("%Y%m%d")),
                rate_date=row.rate_date,
                base_currency=row.base_currency.upper(),
                target_currency=row.target_currency.upper(),
                rate_from_idr=row.rate_from_base,
                idr_per_unit=idr_per_unit,
            )
        )

    cleaned.sort(key=lambda item: (item.rate_date, item.target_currency), reverse=True)
    return cleaned
