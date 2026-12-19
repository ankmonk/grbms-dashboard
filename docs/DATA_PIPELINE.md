# 🔄 Ganga Basin Monitoring System — Data Pipeline Architecture

This document provides a comprehensive technical breakdown of the data collection, consolidation, statistical imputation, and payload generation pipeline for the **Ganga River Basin Monitoring System (GRBMS)**.

---

## 📡 1. Data Sources & Ingestion Mechanics

The system integrates four distinct data streams covering water quality, hydrology, and biogeochemical carbon parameters.

```
┌─────────────────────────┐      ┌─────────────────────────┐
│ CPCB Real-Time Snapshot │      │ CWC Water Level Telemetry│
└────────────┬────────────┘      └────────────┬────────────┘
             │                                │
             │ 45-Min Polling                 │ 50-Min Polling
             ▼                                ▼
     `scrape_cpcb.py`                 `scrape_cwc.py`
             │                                │
             └───────────────┬────────────────┘
                             ▼
                  `archive/` Raw Data Store
                             │
                             ▼
                     `consolidate.py`
                             │
                             ▼
                      SQLite `ganga.db`
                             │
              ┌──────────────┴──────────────┐
              ▼                             ▼
       `impute.py`                   `wris_build.py`
  (EMA, Lowess, Sav-Golay)           (India-WRIS Hydro)
              │                             │
              └──────────────┬──────────────┘
                             ▼
                      `build_site.py`
                             │
                             ▼
                  `site/data/*.json` Payloads
```

---

## 📡 Data Streams Overview

### A. Central Pollution Control Board (CPCB) Real-Time API
* **Script**: `pipeline/scrape_cpcb.py`
* **Endpoint**: `https://rtwqmsdb1.cpcb.gov.in/data/internet/layers/10/index.json`
* **Nature of Feed**: **Snapshot API**. The endpoint only returns *current* live readings per station. There is **no historical backfill or date-range parameter**. If a poll is missed, that snapshot is lost permanently.
* **Cadence**: Must be polled **every 45 minutes** via automated timer.
* **Mapped Parameters**:
  | CPCB Long Name | Short Name | Unit |
  | :--- | :--- | :--- |
  | `Oxygen, dissolved` | `DO` | mg/L |
  | `Biochemical Oxygen Demand` | `BOD` | mg/L |
  | `Chemical Oxygen Demand` | `COD` | mg/L |
  | `pH` | `pH` | — |
  | `Conductivity` | `Conductivity` | µS/cm |
  | `Nitrate` | `Nitrate` | mg/L |
  | `Total Organic Carbon` | `TOC` | mg/L |
  | `Water Turbidity` | `Turbidity` | NTU |
  | `Water Temperature` | `Water Temp` | °C |
  | `Chloride` | `Chloride` | mg/L |
  | `Depth` | `Depth` | m |
  | `River Stage` | `Water Level` | m |

---

### B. Central Water Commission (CWC) Flood & Stage Telemetry
* **Script**: `pipeline/scrape_cwc.py`
* **Nature of Feed**: Date-range queryable water surface elevation (WSE) and river stage telemetry.
* **Cadence**: Polled **every 50 minutes** (`run_update.sh`).
* **Parameters**: `Water Surface Elevation (WSE)`, `Discharge (Cusecs)`, `Warning Level`, `Danger Level`.

---

### C. India-WRIS (Water Resources Information System)
* **Script**: `pipeline/wris_build.py`
* **Data Sources**: Groundwater depth monitoring, regional rainfall, discharge, and reservoir storage across India-WRIS stations in the Ganga basin.

---

### D. Carbon Evasion & CO₂SYS Master Dataset
* **Source File**: `data/co2sys/Ganga_Basin_Master_Analysis_Dataset.csv`
* **Derived Biogeochemical Flux Parameters**:
  * $p\text{CO}_2$ ($\mu\text{atm}$): Partial pressure of dissolved carbon dioxide in river water.
  * $\Delta p\text{CO}_2$ ($\mu\text{atm}$): Gas gradient ($p\text{CO}_{2,\text{water}} - p\text{CO}_{2,\text{air}}$).
  * $F\text{CO}_2$ ($\text{mmol m}^{-2}\text{d}^{-1}$): Carbon dioxide evasion flux across the water-air interface.
  * $k_{600}$ ($\text{m/d}$): Gas transfer velocity normalized to Schmidt number 600.
  * $\text{Alkalinity}$ ($\text{mg/L}$): Total alkalinity derived from carbonate system calculations.

---

## ⚙️ 2. Consolidation & Database Architecture (`consolidate.py`)

1. **Ingestion Ledger**: `archive/_seen.json` maintains an atomic deduplication ledger of all previously ingested `(date, time, station_id)` keys (up to 200,000 unique records).
2. **Canonical Store**: `ganga.db` (SQLite ~1.8 GB).
   * Reads raw daily CSVs from `archive/cpcb/` and `archive/cwc/`.
   * Cleans numeric outliers, removes invalid syntax, normalizes timestamps into ISO-8601 IST (`+05:30`).
   * Writes optimized indexed tables: `observed_readings`, `stations`, `wris_stations`, `wris_telemetry`.

---

## 🧮 3. Statistical Imputation & Gap Filling (`impute.py`)

Real-time telemetry networks frequently experience missing samples due to sensor maintenance, power outages, or network dropouts. To allow continuous temporal trend analysis, `pipeline/impute.py` generates synthetic estimates:

1. **Temporal Re-Indexing**: Resamples time series at regular hourly intervals.
2. **Filtering & Smoothing Algorithms**:
   * **Exponential Moving Average (EMA)**: Short-term trend tracking with decay weighting.
   * **Lowess (Locally Weighted Scatterplot Smoothing)**: Non-parametric regression for non-linear seasonal cycles.
   * **Savitzky-Golay Filter**: Low-pass filtering using local polynomial fitting, preserving high-frequency peak amplitudes.
3. **Data Distinction**: All imputed data points are explicitly flagged with `imputed=true` and rendered as **red dots** on the web dashboard to ensure full scientific transparency.

---

## 🚀 4. Site Payload Builder (`build_site.py`)

To deliver instantaneous UI rendering without database query overhead:
* `build_site.py` queries `ganga.db` and serializes compact JSON payloads directly into `site/data/`:
  * `stations.json`: GeoJSON metadata for spatial Leaflet.js mapping.
  * `ts_<station_id>.json`: Time-series array for each monitoring station.
  * `wris_summary.json`: Multi-parameter summary array for the India-WRIS explorer.
