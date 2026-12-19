# 🏛️ Ganga Basin Monitoring System — System Architecture & Physics Models

This document outlines the system architecture, database schema, and scientific biogeochemical carbon evasion equations implemented in the **Ganga River Basin Monitoring System (GRBMS)**.

---

## 🏗️ 1. End-to-End System Topology

```
┌──────────────────────────────────────────────────────────────────────────┐
│                             EXTERNAL SOURCES                             │
│                                                                          │
│  CPCB Real-time API             CWC Telemetry             India-WRIS     │
└──────────┬───────────────────────────┬──────────────────────────┬────────┘
           │ (every 45m)               │ (every 50m)              │ (batch)
           ▼                           ▼                          ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                         RASPBERRY PI 5 SERVER                            │
│                                                                          │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │                     Ingestion & Pipeline Layer                     │  │
│  │   scrape_cpcb.py    scrape_cwc.py    consolidate.py   impute.py    │  │
│  └───────────────────────────────────┬────────────────────────────────┘  │
│                                      │                                   │
│                                      ▼                                   │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │                    High-Performance Local Store                    │  │
│  │                       SQLite DB (`ganga.db`)                       │  │
│  └───────────────────────────────────┬────────────────────────────────┘  │
│                                      │                                   │
│                                      ▼                                   │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │                      Site Payload Generator                        │  │
│  │                         `build_site.py`                            │  │
│  └───────────────────────────────────┬────────────────────────────────┘  │
│                                      │                                   │
│                                      ▼                                   │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │                       Embedded Web Server                          │  │
│  │           Python HTTP Server / Nginx (Port 8811)                   │  │
│  └───────────────────────────────────┬────────────────────────────────┘  │
└──────────────────────────────────────┼───────────────────────────────────┘
                                       │ HTTP / JSON
                                       ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                            CLIENT UI / BROWSER                           │
│                                                                          │
│  ┌───────────────────────────────────┬────────────────────────────────┐  │
│  │ Water Quality & CO₂ Dashboard     │ India-WRIS Hydro Explorer      │  │
│  │ (`index.html` + `app.js`)         │ (`wris.html` + `wris.js`)      │  │
│  └───────────────────────────────────┴────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## 🗄️ 2. Database Schema (`ganga.db`)

The SQLite database (`ganga.db`) acts as the single source of truth for historical telemetry, spatial metadata, and calculated carbon evasion dynamics.

### Table: `observed_readings`
| Column | Type | Description |
| :--- | :--- | :--- |
| `date` | `TEXT` | ISO Date (`YYYY-MM-DD`) |
| `time` | `TEXT` | Time in IST (`HH:MM:SS`) |
| `station_id` | `TEXT` | Unique CPCB or CWC Station ID |
| `station_name` | `TEXT` | Official Station Name |
| `DO` | `REAL` | Dissolved Oxygen ($\text{mg/L}$) |
| `BOD` | `REAL` | Biochemical Oxygen Demand ($\text{mg/L}$) |
| `COD` | `REAL` | Chemical Oxygen Demand ($\text{mg/L}$) |
| `pH` | `REAL` | Water pH |
| `Conductivity` | `REAL` | Electrical Conductivity ($\mu\text{S/cm}$) |
| `Nitrate` | `REAL` | Nitrate Concentration ($\text{mg/L}$) |
| `Turbidity` | `REAL` | Water Turbidity ($\text{NTU}$) |
| `Water Temp` | `REAL` | Water Temperature ($\text{°C}$) |
| `Water Level` | `REAL` | River Stage / Gauge ($\text{m}$) |
| `pCO2_uatm` | `REAL` | Dissolved $p\text{CO}_2$ ($\mu\text{atm}$) |
| `FCO2_mmol_m2_d` | `REAL` | Air-Water $\text{CO}_2$ Evasion Flux ($\text{mmol m}^{-2}\text{d}^{-1}$) |

### Table: `stations`
| Column | Type | Description |
| :--- | :--- | :--- |
| `station_id` | `TEXT` | Primary Key |
| `station_code` | `TEXT` | CPCB/CWC Short Code |
| `station_name` | `TEXT` | Name of Station |
| `latitude` | `REAL` | Latitude (WGS 84) |
| `longitude` | `REAL` | Longitude (WGS 84) |
| `state` | `TEXT` | State Name |
| `river_basin` | `TEXT` | Basin/Sub-basin |

---

## 🧪 3. Biogeochemical Carbon Evasion Equations

The core scientific innovation of GRBMS is calculating real-time carbon dioxide ($\text{CO}_2$) evasion fluxes across the air-water interface of the Ganga River.

### A. Partial Pressure of Dissolved $\text{CO}_2$ ($p\text{CO}_2$)
Using carbonic acid thermodynamic equilibrium derived from $\text{pH}$, Total Alkalinity ($\text{TA}$), and Water Temperature ($T$):

\[
p\text{CO}_2 = \frac{[\text{H}^+] \cdot [\text{HCO}_3^-]}{K_1 \cdot K_0}
\]

where:
* $K_0$: Henry's Law solubility constant for $\text{CO}_2$ in water at temperature $T$.
* $K_1$: First dissociation constant of carbonic acid ($\text{H}_2\text{CO}_3$).

---

### B. Air-Water $\text{CO}_2$ Flux ($F\text{CO}_2$)
The gas transfer flux across the river surface is calculated using Fick's Law of Diffusion:

\[
F\text{CO}_2 = k_{600} \cdot K_0 \cdot \Delta p\text{CO}_2
\]

where:
* $\Delta p\text{CO}_2 = p\text{CO}_{2,\text{water}} - p\text{CO}_{2,\text{atm}}$ ($\mu\text{atm}$) is the concentration gradient between water and atmosphere.
* $k_{600}$ ($\text{m/d}$) is the gas transfer velocity normalized to a Schmidt number of 600 (typical for fresh water at $20^\circ\text{C}$).
* $F\text{CO}_2$ is expressed in $\text{mmol m}^{-2}\text{d}^{-1}$. Positive values indicate $\text{CO}_2$ evasion (degassing into the atmosphere).

---

## 💻 4. Client-Side Web Application (`site/`)

The frontend is built as a zero-dependency, ultra-fast client-side application:
* **HTML5 & Vanilla CSS3**: Custom dark mode glassmorphism UI tokens.
* **Leaflet.js**: Spatial map rendering with custom tile layers, station status markers, and interactive popups.
* **Chart.js**: Dynamic time-series plots with multi-parameter toggles, smoothing algorithm selection, and imputed data points (red markers).
