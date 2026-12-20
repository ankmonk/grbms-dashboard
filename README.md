# Ganga River Basin Monitoring System (GRBMS)

**Scientific Research Dashboard for Water Quality, Hydrology, and CO₂ Evasion Dynamics**

*Developed by Ankit Bara · IIT BHU (Department of Civil Engineering)*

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
- **Department**: Civil Engineering
- **Email**: ankitbara.rs.civ23@iitbhu.ac.in

---

## 🙏 Data sources & acknowledgements

This dashboard is built entirely on real-time public data from two Government of
India agencies, whose open monitoring networks made this work possible and to
whom I am deeply grateful:

- **Central Pollution Control Board (CPCB)** — real-time water quality data.
- **Central Water Commission (CWC)** — real-time water level and flood-forecast gauge data.

All credit for the underlying measurements belongs to CPCB and CWC.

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
