# IndoData Pipeline — Daily Analytics & Quality Report

> Generated automatically at **2026-12-08 11:32:27 UTC** (`backend=duckdb`)

## 1. Pipeline Run Summary

| Metric | Value |
| :--- | :--- |
| **Run ID** | `run_20261208T113226Z_bf3065` |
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

Reference Date: **2026-12-07**

| Currency | Name | IDR / Unit | Prev Day (IDR) | Daily Change | 7D MA (IDR) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `AUD` | Australian Dollar | Rp 12,112.55 | Rp 12,090.14 | +0.19% | Rp 12,171.92 |
| `EUR` | Euro | Rp 19,964.06 | Rp 19,881.11 | +0.42% | Rp 19,994.58 |
| `JPY` | Japanese Yen | Rp 114.53 | Rp 114.29 | +0.21% | Rp 114.71 |
| `MYR` | Malaysian Ringgit | Rp 4,413.84 | Rp 4,395.02 | +0.43% | Rp 4,429.51 |
| `SGD` | Singapore Dollar | Rp 14,208.18 | Rp 14,198.70 | +0.07% | Rp 14,223.30 |
| `USD` | US Dollar | Rp 18,374.58 | Rp 18,406.71 | -0.17% | Rp 18,390.24 |

## 4. Recent BMKG Earthquake Events (Top 10)

| Time (UTC) | Mag | Depth (km) | Category | Region | Tsunami | Felt / MMI |
| :--- | ---: | ---: | :--- | :--- | :--- | :--- |
| `2026-12-08 05:56:01` | **5.4** | 150 | `intermediate` | Malukubrtdaya | No | - |
| `2026-12-08 04:06:51` | **3.7** | 11 | `shallow` | Pulau Panjang | No | MMI 3 |
| `2026-12-08 01:03:46` | **5.3** | 10 | `shallow` | Pulaupanjang, NTB | No | MMI 3 |
| `2026-12-07 14:51:13` | **4.5** | 7 | `shallow` | Ruteng, Manggarai | No | MMI 3 |
| `2026-12-07 07:10:25` | **4.7** | 95 | `intermediate` | Pusat Gempa Berada Di 77 Km Selatan Bone Bolango | No | MMI 2 |
| `2026-12-07 00:49:06` | **4.3** | 11 | `shallow` | Pulaunumfor | No | MMI 2 |
| `2026-12-06 17:33:58` | **5.3** | 28 | `shallow` | Rotendao, NTT | No | - |
| `2026-12-06 06:03:18` | **5.1** | 595 | `deep` | Bangkalan, Jatim | No | MMI 3 |
| `2026-12-05 11:50:26` | **3.9** | 3 | `shallow` | Ruteng, Manggarai | No | MMI 2 |
| `2026-12-04 10:07:59` | **4.4** | 25 | `shallow` | Seluma | No | MMI 3 |
