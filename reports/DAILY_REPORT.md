# IndoData Pipeline — Daily Analytics & Quality Report

> Generated automatically at **2026-12-09 12:14:26 UTC** (`backend=duckdb`)

## 1. Pipeline Run Summary

| Metric | Value |
| :--- | :--- |
| **Run ID** | `run_20261209T121424Z_35738e` |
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

Reference Date: **2026-12-08**

| Currency | Name | IDR / Unit | Prev Day (IDR) | Daily Change | 7D MA (IDR) |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `AUD` | Australian Dollar | Rp 12,102.73 | Rp 12,112.55 | -0.08% | Rp 12,150.09 |
| `EUR` | Euro | Rp 19,954.90 | Rp 19,964.06 | -0.05% | Rp 19,968.58 |
| `JPY` | Japanese Yen | Rp 114.52 | Rp 114.53 | -0.01% | Rp 114.61 |
| `MYR` | Malaysian Ringgit | Rp 4,441.29 | Rp 4,413.84 | +0.62% | Rp 4,427.11 |
| `SGD` | Singapore Dollar | Rp 14,225.16 | Rp 14,208.18 | +0.12% | Rp 14,219.85 |
| `USD` | US Dollar | Rp 18,398.59 | Rp 18,374.58 | +0.13% | Rp 18,393.14 |

## 4. Recent BMKG Earthquake Events (Top 10)

| Time (UTC) | Mag | Depth (km) | Category | Region | Tsunami | Felt / MMI |
| :--- | ---: | ---: | :--- | :--- | :--- | :--- |
| `2026-12-09 11:07:17` | **5.3** | 534 | `deep` | Tahuna, Kep.sangihe, Sulut | No | - |
| `2026-12-09 09:54:58` | **5.2** | 111 | `intermediate` | Malukutenggara | No | - |
| `2026-12-08 16:27:39` | **2.6** | 14 | `shallow` | Lombok Barat | No | MMI 2 |
| `2026-12-08 16:16:33` | **2.6** | 5 | `shallow` | Kendari | No | MMI 3 |
| `2026-12-08 05:56:01` | **5.4** | 150 | `intermediate` | Malukubrtdaya | No | - |
| `2026-12-08 04:06:51` | **3.7** | 11 | `shallow` | Pulau Panjang | No | MMI 3 |
| `2026-12-08 01:03:46` | **5.3** | 10 | `shallow` | Pulaupanjang, NTB | No | MMI 3 |
| `2026-12-07 14:51:13` | **4.5** | 7 | `shallow` | Ruteng, Manggarai | No | MMI 3 |
| `2026-12-07 07:10:25` | **4.7** | 95 | `intermediate` | Pusat Gempa Berada Di 77 Km Selatan Bone Bolango | No | MMI 2 |
| `2026-12-07 00:49:06` | **4.3** | 11 | `shallow` | Pulaunumfor | No | MMI 2 |
