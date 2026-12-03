import json
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GNGGA:
    time_utc: str
    lat: float
    lon: float
    altitude: float


def nmea_to_decimal_degrees(raw_val: str, direction: str) -> float:
    """Convert NMEA DDMM.MMMM format to decimal degrees."""
    val = float(raw_val)
    degrees = int(val // 100)
    minutes = val - (degrees * 100)
    decimal_deg = degrees + (minutes / 60.0)
    if direction in ("S", "W"):
        decimal_deg = -decimal_deg
    return decimal_deg


def parse_gngga(nmea_path: str) -> list[GNGGA]:
    """Extract valid GNGGA fixes in decimal degrees (WGS84)."""
    fixes: list[GNGGA] = []

    with open(nmea_path, "r", encoding="utf-8") as file:
        for line in file:
            # Handle both 'NMEA,$GNGGA...' and raw '$GNGGA...' lines
            clean_line = line.strip().split("*")[0]
            if clean_line.startswith("NMEA,"):
                clean_line = clean_line[5:]

            if not clean_line.startswith(("$GNGGA", "$GPGGA")):
                continue

            parts = clean_line.split(",")
            # Skip epochs with missing coordinates or invalid fix quality (0 = no fix)
            if len(parts) < 10 or not parts[2] or not parts[4] or parts[6] == "0":
                continue

            time_utc = parts[1]
            lat = nmea_to_decimal_degrees(parts[2], parts[3])
            lon = nmea_to_decimal_degrees(parts[4], parts[5])
            altitude = float(parts[9]) if parts[9] else 0.0

            fixes.append(GNGGA(time_utc=time_utc, lat=lat, lon=lon, altitude=altitude))

    return fixes


def extract_part1_geojson(
    nmea_path: str = "C:/Users/maart/EigenMappen/Studie/geomatics/Q2-2026/GEO1003/assignment-position-and-location-awereness/assignemnt1a/RTK_measurements/part1_mobile_data.nmea",
    output_path: str = "part1_bk_building.geojson",
) -> dict:
    """Build and save a WGS84 GeoJSON containing the closed polygon and individual track points."""
    fixes = parse_gngga(nmea_path)

    if len(fixes) < 3:
        raise ValueError(f"Not enough valid fixes ({len(fixes)}) to form a polygon.")

    # GeoJSON requires [longitude, latitude] order
    ring = [[fix.lon, fix.lat] for fix in fixes]

    # Close the polygon ring by repeating the first coordinate at the end
    if ring[0] != ring[-1]:
        ring.append(ring[0])

    features = [
        {
            "type": "Feature",
            "properties": {
                "name": "Faculty of Architecture and the Built Environment",
                "num_epochs": len(fixes),
            },
            "geometry": {
                "type": "Polygon",
                "coordinates": [ring],
            },
        }
    ]

    # Also include individual points so you can inspect outliers/vertices in QGIS
    for idx, fix in enumerate(fixes):
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "epoch_idx": idx,
                    "time_utc": fix.time_utc,
                    "altitude_msl": fix.altitude,
                },
                "geometry": {
                    "type": "Point",
                    "coordinates": [fix.lon, fix.lat],
                },
            }
        )

    geojson_data = {
        "type": "FeatureCollection",
        "crs": {
            "type": "name",
            "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"},
        },
        "features": features,
    }

    Path(output_path).write_text(json.dumps(geojson_data, indent=2), encoding="utf-8")
    return geojson_data


if __name__ == "__main__":
    extract_part1_geojson()