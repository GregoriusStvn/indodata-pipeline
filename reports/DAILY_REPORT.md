# IndoData Pipeline — Daily Analytics & Quality Report

> Generated automatically at **2026-12-10 14:59:05 UTC** (`backend=duckdb`)

## 1. Pipeline Run Summary

| Metric | Value |
| :--- | :--- |
| **Run ID** | `run_20261210T145904Z_c60800` |
| **Status** | `success` |
| **Quality Gate** | `PASS` |
| **Earthquakes Fact Rows** | `27` |
| **FX Rate Fact Rows** | `60` |
| **Tracked Regions** | `21` |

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

Reference Date: **2026-12-09**

| Currency | Name | IDR / Unit | Prev Day (IDR) | Daily Change | 7D MA (IDR) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `AUD` | Australian Dollar | Rp 12,111.23 | Rp 12,102.73 | +0.07% | Rp 12,143.09 |
| `EUR` | Euro | Rp 19,992.00 | Rp 19,954.90 | +0.19% | Rp 19,961.88 |
| `JPY` | Japanese Yen | Rp 113.99 | Rp 114.52 | -0.46% | Rp 114.44 |
| `MYR` | Malaysian Ringgit | Rp 4,445.43 | Rp 4,441.29 | +0.09% | Rp 4,425.13 |
| `SGD` | Singapore Dollar | Rp 14,215.05 | Rp 14,225.16 | -0.07% | Rp 14,216.09 |
| `USD` | US Dollar | Rp 18,374.92 | Rp 18,398.59 | -0.13% | Rp 18,390.34 |

## 4. Recent BMKG Earthquake Events (Top 10)

| Time (UTC) | Mag | Depth (km) | Category | Region | Tsunami | Felt / MMI |
| :--- | ---: | ---: | :--- | :--- | :--- | :--- |
| `2026-12-10 11:55:11` | **3.5** | 2 | `shallow` | Tanggamus | No | MMI 3 |
| `2026-12-10 10:53:29` | **3.6** | 7 | `shallow` | Lombok Barat | No | MMI 3 |
| `2026-12-10 08:17:47` | **3.3** | 5 | `shallow` | Tanggamus | No | MMI 2 |
| `2026-12-10 02:56:47` | **4.6** | 12 | `shallow` | Jantho, Aceh Besar | No | MMI 4 |
| `2026-12-09 18:01:21` | **5.3** | 10 | `shallow` | Pacitan, Jatim | No | MMI 3 |
| `2026-12-09 12:03:12` | **4.6** | 8 | `shallow` | Tanggamus | No | MMI 2 |
| `2026-12-09 11:07:17` | **5.3** | 534 | `deep` | Tahuna, Kep.sangihe, Sulut | No | - |
| `2026-12-09 09:54:58` | **5.2** | 111 | `intermediate` | Malukutenggara | No | - |
| `2026-12-08 16:27:39` | **2.6** | 14 | `shallow` | Lombok Barat | No | MMI 2 |
| `2026-12-08 16:16:33` | **2.6** | 5 | `shallow` | Kendari | No | MMI 3 |
