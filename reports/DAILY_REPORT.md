# IndoData Pipeline — Daily Analytics & Quality Report

> Generated automatically at **2026-12-07 09:18:19 UTC** (`backend=duckdb`)

## 1. Pipeline Run Summary

| Metric | Value |
| :--- | :--- |
| **Run ID** | `run_20261207T091817Z_ffbce2` |
| **Status** | `success` |
| **Quality Gate** | `PASS` |
| **Earthquakes Fact Rows** | `27` |
| **FX Rate Fact Rows** | `60` |
| **Tracked Regions** | `19` |

## 2. Automated Data Quality Gate

| Check Name | Dataset | Status | Failed Rows | Details |
| :--- | :--- | :--- | ---: | :--- |
| `fx_no_extreme_spike` | `fx_rates` | **PASS** | 0 | Day-over-day FX rate change must not exceed 25%. |
| `no_duplicate_earthquakes` | `earthquakes` | **PASS** | 0 | Earthquake event_key values must be unique across merged feeds. |
| `no_null_earthquake_keys` | `earthquakes` | **PASS** | 0 | Checked 27 earthquake rows for non-empty event_key & region_name. |
| `valid_depth_positive` | `earthquakes` | **PASS** | 0 | Earthquake hypocenter depth_km must be >= 0. |
| `valid_fx_positive_rates` | `fx_rates` | **PASS** | 0 | Checked 60 FX rows for strictly positive rates. |
| `valid_indonesia_bbox` | `earthquakes` | **PASS** | 0 | Coordinates must lie within Indonesia bounding box (lat -15..10, lon 90..145). |
| `valid_magnitude_range` | `earthquakes` | **PASS** | 0 | Earthquake magnitude must be within (0, 10]. |

## 3. Latest IDR Exchange Rates (with 7-Day Moving Average)

Reference Date: **2026-12-04**

| Currency | Name | IDR / Unit | Prev Day (IDR) | Daily Change | 7D MA (IDR) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `AUD` | Australian Dollar | Rp 12,090.14 | Rp 12,178.04 | -0.72% | Rp 12,185.12 |
| `EUR` | Euro | Rp 19,881.11 | Rp 19,927.07 | -0.23% | Rp 20,026.42 |
| `JPY` | Japanese Yen | Rp 114.29 | Rp 114.78 | -0.43% | Rp 114.85 |
| `MYR` | Malaysian Ringgit | Rp 4,395.02 | Rp 4,415.21 | -0.46% | Rp 4,437.12 |
| `SGD` | Singapore Dollar | Rp 14,198.70 | Rp 14,226.37 | -0.19% | Rp 14,229.75 |
| `USD` | US Dollar | Rp 18,406.71 | Rp 18,405.02 | +0.01% | Rp 18,392.95 |

## 4. Recent BMKG Earthquake Events (Top 10)

| Time (UTC) | Mag | Depth (km) | Category | Region | Tsunami | Felt / MMI |
| :--- | ---: | ---: | :--- | :--- | :--- | :--- |
| `2026-12-07 07:10:25` | **4.7** | 95 | `intermediate` | Pusat Gempa Berada Di 77 Km Selatan Bone Bolango | No | MMI 2 |
| `2026-12-07 00:49:06` | **4.3** | 11 | `shallow` | Pulaunumfor | No | MMI 2 |
| `2026-12-06 17:33:58` | **5.3** | 28 | `shallow` | Rotendao, NTT | No | - |
| `2026-12-06 06:03:18` | **5.1** | 595 | `deep` | Bangkalan, Jatim | No | MMI 3 |
| `2026-12-05 11:50:26` | **3.9** | 3 | `shallow` | Ruteng, Manggarai | No | MMI 2 |
| `2026-12-04 10:07:59` | **4.4** | 25 | `shallow` | Seluma | No | MMI 3 |
| `2026-12-04 10:00:59` | **4.1** | 5 | `shallow` | Ruteng, Manggarai | No | MMI 3 |
| `2026-12-04 02:18:12` | **3.0** | 14 | `shallow` | Lombok Barat | No | MMI 3 |
| `2026-12-04 01:32:59` | **3.2** | 11 | `shallow` | Lombok Barat | No | MMI 3 |
| `2026-12-03 12:03:16` | **4.4** | 20 | `shallow` | Kuta Selatan | No | MMI 2 |
