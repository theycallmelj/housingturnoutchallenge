#!/usr/bin/env python3
"""Measured access to major transit: the share of each county's residents who
live within half a mile of a major transit stop.

Replaces the transit-oriented density placeholder (the same 12% "share of
permits near major transit" in every state) on the max-data branch, behind
the cargo feature `transit-stops`.

Sources:

* Stops: BTS National Transit Map Stops (NTAD), ArcGIS FeatureServer. License:
  the BTS item states Creative Commons Attribution 3.0 United States (CC BY 3.0
  US); its agency table marks 1,237 of 1,239 agencies "Public Domain". Written
  confirmation was requested (research/data/README.md). Attribution: "Source:
  Bureau of Transportation Statistics, National Transit Map." Only stops served
  by rail, subway or metro, light rail, streetcar or cable car, or ferry are
  read: the map has no service frequency, so frequent bus can't be told apart
  from infrequent bus. Provenance: research/data/national-transit-map.md.
* Where people live: Census 2020 centers of population by block group
  (public domain). Provenance: research/data/census-centers-of-population.md.

A block group counts as near transit when its center of population is within
0.5 mile (804.67 m) of a major stop. Outputs (committed):

* data/derived/transit_access_counties.csv  per county: 2020 population, population near a major stop, share
* data/derived/transit_access_states.csv    the same per state

    python3 scripts/fetch_transit_access.py

Standard library only.
"""

import csv
import io
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under python3 -I too
from zoning_atlas import DERIVED, ROOT, Fetcher, arcgis_layer_info, arcgis_records, write_csv  # noqa: E402

RAW = ROOT / "research" / "data" / "raw" / "transit_access"
STOPS = ("https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/"
         "NTAD_National_Transit_Map_Stops/FeatureServer/0")
CENPOP_URL = "https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG.txt"
MAJOR = ("Rail", "Subway", "Tram", "Cable tram", "Ferry")
WHERE = " OR ".join(f"stop_type_text LIKE '%{m}%'" for m in MAJOR)
RADIUS_M = 804.672  # half a mile
EARTH_M = 6371008.8
CELL = 0.01  # degrees; a half-mile radius spans at most two cells either way
STATE_ABBR = {  # 50 states and DC, as in data/derived/state_baseline.csv
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE", "11": "DC",
    "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
    "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT",
    "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
    "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT",
    "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI", "56": "WY"}

fetch = Fetcher(RAW)


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in meters (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(a))


class StopIndex:
    """Stops bucketed on a lat/lon grid, for "any stop within r meters?" queries."""

    def __init__(self, points: list[tuple[float, float]]):
        self.cells: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for lat, lon in points:
            self.cells.setdefault((math.floor(lat / CELL), math.floor(lon / CELL)), []).append((lat, lon))

    def near(self, lat: float, lon: float, r: float = RADIUS_M) -> bool:
        dlat = r / 111_000 / CELL
        dlon = dlat / max(math.cos(math.radians(lat)), 0.05)
        ci, cj = math.floor(lat / CELL), math.floor(lon / CELL)
        for i in range(ci - math.ceil(dlat), ci + math.ceil(dlat) + 1):
            for j in range(cj - math.ceil(dlon), cj + math.ceil(dlon) + 1):
                for slat, slon in self.cells.get((i, j), ()):
                    if distance_m(lat, lon, slat, slon) <= r:
                        return True
        return False


def block_groups(path: Path):
    """(state FIPS, county FIPS, population, lat, lon) per 2020 block group."""
    text = path.read_text(encoding="utf-8-sig")
    for r in csv.DictReader(io.StringIO(text)):
        yield r["STATEFP"], r["COUNTYFP"], int(r["POPULATION"]), float(r["LATITUDE"]), float(r["LONGITUDE"])


def main() -> int:
    edited = arcgis_layer_info(STOPS).get("editingInfo", {}).get("lastEditDate")
    stops, digest = arcgis_records(STOPS, ["OBJECTID", "stop_lat", "stop_lon", "stop_type_text"],
                                   RAW / "ntm_major_stops.json", where=WHERE)
    points = [(s["stop_lat"], s["stop_lon"]) for s in stops
              if s.get("stop_lat") is not None and s.get("stop_lon") is not None
              and -90 <= s["stop_lat"] <= 90 and -180 <= s["stop_lon"] <= 180 and (s["stop_lat"], s["stop_lon"]) != (0, 0)]
    index = StopIndex(points)

    counties: dict[tuple[str, str], list[int]] = {}
    for st, co, pop, lat, lon in block_groups(fetch(CENPOP_URL, "CenPop2020_Mean_BG.txt")):
        if st not in STATE_ABBR:
            continue  # Puerto Rico
        c = counties.setdefault((st, co), [0, 0])
        c[0] += pop
        if pop and index.near(lat, lon):
            c[1] += pop

    county_rows = [{"state_fips": st, "county_fips": co, "abbr": STATE_ABBR[st], "pop_2020": p,
                    "pop_near_major_stop": n, "share_near_major_stop": round(n / p, 4) if p else 0}
                   for (st, co), (p, n) in sorted(counties.items())]
    state_rows = []
    for st, ab in sorted(STATE_ABBR.items()):
        p = sum(r["pop_2020"] for r in county_rows if r["state_fips"] == st)
        n = sum(r["pop_near_major_stop"] for r in county_rows if r["state_fips"] == st)
        state_rows.append({"state_fips": st, "abbr": ab, "pop_2020": p, "pop_near_major_stop": n,
                           "share_near_major_stop": round(n / p, 4)})
    write_csv(DERIVED / "transit_access_counties.csv", county_rows)
    write_csv(DERIVED / "transit_access_states.csv", state_rows)
    fetch.checksums.append((f"ntm_major_stops.json (ArcGIS query: {WHERE}; lastEditDate {edited})", digest))
    fetch.write_checksums()
    us_p = sum(r["pop_2020"] for r in state_rows)
    us_n = sum(r["pop_near_major_stop"] for r in state_rows)
    print(f"{len(stops)} major stops ({len(points)} with coordinates); {len(county_rows)} counties; "
          f"U.S. share of residents within half a mile: {us_n / us_p:.1%}; sha256 {digest[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
