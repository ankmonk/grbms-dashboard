# Ganga River Basin Monitoring System (GRBMS)

**Scientific Research Dashboard for Water Quality, Hydrology, and CO₂ Evasion Dynamics**

*Developed by Ankit Bara · IIT BHU (Department of Civil Engineering / Hydrological Sciences)*

---

## 🌊 Executive Overview

The **Ganga River Basin Monitoring System (GRBMS)** is an interactive, high-resolution scientific data dashboard designed to analyze hydrological parameters, water quality indices, and carbon dioxide ($\text{CO}_2$) evasion fluxes across monitoring stations along the Ganga River Basin.

The platform provides multi-dimensional data visualization, interactive spatial mapping, curve fitting algorithms (EMA, Lowess, Savitzky-Golay), and temporal trend analyses to support hydrological and biogeochemical carbon research.

---

## 📊 Modules & Features

### 1. Water Quality & CO₂ Evasion Dashboard (`index.html`)
- **Key Parameters**: Dissolved Oxygen ($\text{DO}$), $\text{pH}$, Biochemical Oxygen Demand ($\text{BOD}$), Water Surface Elevation ($\text{WSE}$), and Derived Carbon Fluxes ($\text{pCO}_2, \text{FCO}_2$).
- **Station Network**: High-precision interactive map rendering monitoring stations across major river stretches (Upper, Middle, Lower Ganga, and major tributaries).
- **Time-Series Analysis**: Multi-year temporal visualizations with customizable smoothing algorithms and red-dot imputed data indicators.

### 2. WRIS Hydro-Meteorological Explorer (`wris.html`)
- **Multi-Variable Explorer**: Comprehensive visualization of India-WRIS hydro-meteorological datasets including Groundwater Levels, Rainfall, River Stage, and Discharge.
- **Spatial Mapping**: Google Satellite Hybrid spatial coverage with station magnitude color-coding and district-level metadata.

---

## 🔬 Scientific Citation & Contact

For academic inquiries, collaboration, or data access requests regarding the Ganga Basin Carbon Evasion Research Project:

- **Researcher**: Ankit Bara
- **Institution**: Indian Institute of Technology (BHU) Varanasi
- **Department**: Civil Engineering (Hydrology & Biogeochemistry Group)

---

## 🗓️ Reporting window

The dashboard reports a single hydrological year: **1 August 2025 to 31 July 2026**.
Every time series, data table, summary tile and map value is clamped to this
window, regardless of the wider span held in the underlying payloads. The clamp
is enforced in two places:

- **Client side** (`app.js`, `wris.js`): the window is the single source of
  truth for display, so it holds in every hosting mode, including the static
  GitHub Pages build.
- **Server side** (`server/grbms_server.py`): the backend trims each payload to
  the window before sending it, so no client can widen the range and downloads
  are smaller.

To change the window, edit `WINDOW_START` / `WINDOW_END` in `app.js` and
`wris.js`, and `WINDOW_START_DT` / `WINDOW_END_DT` in `server/grbms_server.py`.

## 🖥️ Running the backend (frontend + API)

`server/grbms_server.py` is a dependency-free backend (Python 3.8+ standard
library only). It serves the front end and a windowed JSON API from one origin,
with no login, which makes it suitable for a public link in a paper.

```bash
python3 server/grbms_server.py --port 8000      # or: bash server/run_server.sh 8000
# then open http://localhost:8000/
```

API endpoints (all JSON, CORS-enabled):

| Endpoint | Returns |
|---|---|
| `/data/index.json` | station index, range set to the window |
| `/data/stations/<id>.json` | observed blocks, clamped to the window |
| `/data/stations/<id>.imp.json` | imputed sidecar, clamped |
| `/data/wris/index.json` | WRIS variable catalogue |
| `/data/wris/<slug>.json` | WRIS monthly series, clamped |
| `/data/ganga_basin.geojson` | basin outline |
| `/api/health`, `/api/window` | service status and the active window |

Optional query parameters on the station and WRIS endpoints: `?param=DO` keeps a
single parameter; `?start=YYYY-MM-DD&end=YYYY-MM-DD` narrows further inside the
window. The raw database, pipeline, archive and logs are never served.

## 🌐 Deployment options for the paper link

1. **Backend (recommended for a public paper link).** Run
   `server/grbms_server.py` on any host with Python (a small VM, the lab server,
   the Raspberry Pi, or a free tier such as Render or Railway). One public URL,
   no login, window enforced server side.
2. **Static (GitHub Pages + Cloudflare Worker).** The existing setup. Durable and
   zero-maintenance, but the Worker requires a login, so readers would need
   credentials. The window is still enforced client side.

The front end detects the backend automatically (it injects
`window.__GRBMS_BACKEND__`); append `?data=api`, `?data=local` or `?data=worker`
to force a data source.
