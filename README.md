# Palmetto Farm Data Atlas — GIS, USDA SSURGO & Variable-Rate Irrigation Pipeline

**Author:** Jennifer Ellen Jones, M.S.  
**Stack:** Python · USDA NRCS Soil Data Access (SSURGO REST API) · RFC 7946 GeoJSON · PostGIS / QGIS Ready

## Overview

`palmetto-farm-atlas` connects federal soil-survey properties with in-field soil-moisture telemetry to build variable-rate irrigation (VRI) prescriptions and conservation summaries for South Carolina row-crop operations (corn, soybean, cotton, and peanut across Coastal Plain and Piedmont soils).

The pipeline performs three automated geospatial and agronomic steps:
1. **Live USDA NRCS Soil Data Access (SDA) Ingestion:** Queries `SDMDataAccess.sc.egov.usda.gov` using T-SQL over SSURGO `legend`, `mapunit`, `muaggatt`, and `component` tables for South Carolina soil series (*Norfolk*, *Goldsboro*, *Orangeburg*, *Rains*, *Cecil*, *Fuquay*), extracting weighted root-zone Available Water Storage (`aws0100wta`) and natural drainage classes.
2. **Root-Zone Depletion & VRI Scheduling:** Pairs SSURGO water-holding capacity with LoRa/ESP32 volumetric water content ($\theta_v$, $\text{m}^3/\text{m}^3$) readings to calculate Management Allowed Depletion ($\text{MAD}$) and prescribe zone-specific center-pivot application depths (inches), quantifying gallons conserved relative to a uniform irrigation pass.
3. **Interactive GeoJSON & GIS Layer Export:** Emits an RFC 7946 `FeatureCollection` (`output/palmetto_farm_zones.geojson`) that renders as an interactive map directly inside GitHub, QGIS, ArcGIS Pro, or Leaflet dashboards.

---

## Quick Start

```bash
git clone [https://github.com/jenniferellenjones/palmetto-farm-atlas.git](https://github.com/jenniferellenjones/palmetto-farm-atlas.git)
cd palmetto-farm-atlas
pip install -r requirements.txt
python palmetto_atlas_pipeline.py
```

### Generated GIS & Agronomic Artifacts (`./output/`)
- `sc_usda_ssurgo_mapunits.csv` — USDA NRCS SSURGO map-unit symbols, drainage classes, farmland classifications, and 0–100 cm available water storage.
- `palmetto_vri_prescriptions.csv` — Zone-by-zone soil moisture, percent root-zone depletion, prescribed VRI application depth (in), and estimated water savings (gallons).
- `palmetto_farm_zones.geojson` — Polygon GIS layer with full agronomic attributes for QGIS / PostGIS / Leaflet.
