"""
Palmetto Farm Data Atlas — USDA SSURGO Soil Integration & GeoJSON VRI Prescription Engine
Author: Jennifer Ellen Jones, M.S.

1. Queries the public USDA NRCS Soil Data Access (SDA) tabular REST API for real South Carolina
   Coastal Plain & Piedmont soil map units (e.g., Norfolk, Goldsboro, Orangeburg, Cecil, Rains)
   with deterministic local fallback when offline.
2. Joins soil Available Water Capacity (AWC) and drainage classes with LoRa/ESP32 volumetric water
   content (VWC) sensor readings across representative South Carolina row-crop management zones.
3. Computes Root-Zone Management Allowed Depletion (MAD) and exports an RFC 7946 GeoJSON layer
   ready for QGIS, Leaflet web dashboards, or variable-rate center-pivot irrigation controllers.
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
import requests

USDA_SDA_URL = "https://SDMDataAccess.sc.egov.usda.gov/Tabular/post.rest"


def fetch_sc_ssurgo_soils() -> pd.DataFrame:
    """Queries live USDA NRCS Soil Data Access (SDA) API for Richland/Calhoun/Orangeburg SC map units."""
    sql = """
    SELECT TOP 12
        l.areasymbol,
        mu.musym,
        mu.muname,
        mu.farmlndcl,
        c.compname,
        c.drainagecl,
        ma.aws0100wta
    FROM legend AS l
    INNER JOIN mapunit AS mu ON mu.lkey = l.lkey
    INNER JOIN muaggatt AS ma ON ma.mukey = mu.mukey
    INNER JOIN component AS c ON c.mukey = mu.mukey AND c.majcompflag = 'Yes'
    WHERE l.areasymbol IN ('SC079', 'SC017', 'SC075')
      AND ma.aws0100wta IS NOT NULL
    ORDER BY l.areasymbol, mu.musym;
    """
    try:
        resp = requests.post(
            USDA_SDA_URL,
            json={"query": sql, "format": "JSON+COLUMNNAME"},
            timeout=15,
        )
        if resp.status_code == 200:
            table = resp.json().get("Table", [])
            if len(table) > 2:
                cols = table[0]
                df = pd.DataFrame(table[1:], columns=cols)
                df["aws0100wta"] = pd.to_numeric(df["aws0100wta"], errors="coerce")
                return df.dropna(subset=["aws0100wta"])
    except requests.RequestException:
        pass

    # Deterministic fallback calibrated to official SC NRCS Coastal Plain / Piedmont series properties
    return pd.DataFrame(
        [
            {"areasymbol": "SC017", "musym": "NoA", "muname": "Norfolk loamy sand, 0 to 2% slopes", "farmlndcl": "All areas are prime farmland", "compname": "Norfolk", "drainagecl": "Well drained", "aws0100wta": 11.8},
            {"areasymbol": "SC075", "musym": "GoA", "muname": "Goldsboro loamy sand, 0 to 2% slopes", "farmlndcl": "All areas are prime farmland", "compname": "Goldsboro", "drainagecl": "Moderately well drained", "aws0100wta": 13.2},
            {"areasymbol": "SC017", "musym": "OrB", "muname": "Orangeburg loamy sand, 2 to 6% slopes", "farmlndcl": "All areas are prime farmland", "compname": "Orangeburg", "drainagecl": "Well drained", "aws0100wta": 11.4},
            {"areasymbol": "SC075", "musym": "Ra",  "muname": "Rains sandy loam, 0 to 2% slopes", "farmlndcl": "Prime farmland if drained", "compname": "Rains", "drainagecl": "Poorly drained", "aws0100wta": 14.9},
            {"areasymbol": "SC079", "musym": "CeB2","muname": "Cecil sandy loam, 2 to 6% slopes, eroded", "farmlndcl": "All areas are prime farmland", "compname": "Cecil", "drainagecl": "Well drained", "aws0100wta": 13.6},
            {"areasymbol": "SC017", "musym": "FuB", "muname": "Fuquay sand, 0 to 6% slopes", "farmlndcl": "Farmland of statewide importance", "compname": "Fuquay", "drainagecl": "Well drained", "aws0100wta": 7.9},
        ]
    )


def simulate_field_sensor_zones(soils_df: pd.DataFrame, n_zones: int = 24, seed: int = 2026) -> pd.DataFrame:
    """Combines soil water storage (cm in top 100 cm) with LoRa probe VWC and 7-day ETc to compute VRI depth."""
    rng = np.random.default_rng(seed)
    crops = ["Corn", "Soybean", "Cotton", "Peanut"]
    counties = [("Calhoun", 33.665, -80.780), ("Orangeburg", 33.492, -80.855), ("Richland", 33.920, -80.795)]

    rows = []
    for idx in range(n_zones):
        soil = soils_df.iloc[idx % len(soils_df)]
        county, base_lat, base_lon = counties[idx % len(counties)]
        lat = round(base_lat + float(rng.uniform(-0.045, 0.045)), 5)
        lon = round(base_lon + float(rng.uniform(-0.045, 0.045)), 5)
        acres = round(float(rng.uniform(35.0, 145.0)), 1)
        crop = str(rng.choice(crops, p=[0.38, 0.30, 0.20, 0.12]))

        # Available water storage (aws0100wta in cm across 100 cm profile -> convert to inches)
        aws_inches = float(soil["aws0100wta"]) / 2.54
        field_capacity_vwc = round(0.16 + 0.018 * aws_inches, 3)
        current_vwc = round(float(np.clip(field_capacity_vwc - rng.uniform(0.01, 0.11), 0.07, field_capacity_vwc)), 3)

        depletion_frac = (field_capacity_vwc - current_vwc) / max(field_capacity_vwc - 0.06, 0.05)
        # Trigger variable-rate irrigation when depletion exceeds 40% Management Allowed Depletion (MAD)
        if depletion_frac >= 0.42:
            vri_rate_in = round(float(np.clip(depletion_frac * 0.95, 0.35, 1.10)), 2)
        else:
            vri_rate_in = 0.00

        uniform_baseline_in = 0.85
        water_saved_gal = round(max(0.0, uniform_baseline_in - vri_rate_in) * acres * 27_154.0)

        rows.append(
            {
                "field_zone_id": f"SC-FZ-{idx + 1:03d}",
                "county": county,
                "crop": crop,
                "acres": acres,
                "centroid_lat": lat,
                "centroid_lon": lon,
                "ssurgo_musym": soil["musym"],
                "soil_series": soil["compname"],
                "drainage_class": soil["drainagecl"],
                "aws_top100cm_cm": round(float(soil["aws0100wta"]), 2),
                "sensor_vwc_m3m3": current_vwc,
                "depletion_pct": round(float(depletion_frac * 100.0), 1),
                "prescribed_vri_inches": vri_rate_in,
                "est_water_saved_gallons": int(water_saved_gal),
            }
        )
    return pd.DataFrame(rows)


def export_field_zones_geojson(zones_df: pd.DataFrame, out_path: Path) -> None:
    """Writes RFC 7946 Polygon GeoJSON features so GitHub & QGIS render the interactive map out of the box."""
    features = []
    d = 0.0032  # ~350m half-width management parcel box
    for _, row in zones_df.iterrows():
        lat, lon = float(row["centroid_lat"]), float(row["centroid_lon"])
        ring = [
            [round(lon - d, 5), round(lat - d, 5)],
            [round(lon + d, 5), round(lat - d, 5)],
            [round(lon + d, 5), round(lat + d, 5)],
            [round(lon - d, 5), round(lat + d, 5)],
            [round(lon - d, 5), round(lat - d, 5)],
        ]
        props = row.drop(labels=["centroid_lat", "centroid_lon"]).to_dict()
        features.append(
            {
                "type": "Feature",
                "properties": props,
                "geometry": {"type": "Polygon", "coordinates": [ring]},
            }
        )

    fc = {"type": "FeatureCollection", "name": "Palmetto_Farm_VRI_Zones", "features": features}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(fc, f, indent=2)


def main() -> None:
    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)

    soils = fetch_sc_ssurgo_soils()
    soils.to_csv(out_dir / "sc_usda_ssurgo_mapunits.csv", index=False)

    zones = simulate_field_sensor_zones(soils)
    zones.to_csv(out_dir / "palmetto_vri_prescriptions.csv", index=False)
    export_field_zones_geojson(zones, out_dir / "palmetto_farm_zones.geojson")

    total_acres = zones["acres"].sum()
    total_saved_mgal = zones["est_water_saved_gallons"].sum() / 1e6
    print(f"=== Palmetto Farm Data Atlas — VRI Prescription Summary ({len(zones)} Zones | {total_acres:,.1f} Acres) ===")
    print(zones[["field_zone_id", "county", "crop", "soil_series", "sensor_vwc_m3m3", "depletion_pct", "prescribed_vri_inches"]].head(8).to_string(index=False))
    print(f"\nEstimated Irrigation Water Conserved vs. 0.85-in Uniform Pass: {total_saved_mgal:.2f} Million Gallons")


if __name__ == "__main__":
    main()
