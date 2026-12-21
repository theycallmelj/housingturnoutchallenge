#!/usr/bin/env python3
"""Vermont Zoning Atlas: coverage and status-quo summary.

LICENSE: MIT (Copyright (c) 2023 Yoshi Bird, Kendall Fortney and the University
of Vermont), VERSO-UVM/Vermont-Zoning-Atlas on GitHub. Fetched from github.com
at a pinned commit and SHA-256, never from zoningatlas.org. Provenance:
research/data/zoning-atlas-vt.md.

Census inputs (public domain): 2024 Gazetteer county-subdivision land area and
vintage 2024 town population.

Outputs (committed; the team's own aggregates, no district rows):

* data/derived/vt_zoning_state.csv     coverage and area-weighted status quo
* data/derived/vt_zoning_counties.csv  the same per county
* data/derived/vt_zoning_towns.csv     which towns the atlas covers

    python3 scripts/fetch_zoning_atlas_vt.py

Standard library only.
"""

import csv
import io
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under python3 -I too
from zoning_atlas import (  # noqa: E402
    ACRES_PER_SQM, DERIVED, ROOT, Fetcher, geometry_acres, iter_features, num, summarize, write_csv)

RAW = ROOT / "research" / "data" / "raw" / "zoning_atlas_vt"
ATLAS_URL = ("https://raw.githubusercontent.com/VERSO-UVM/Vermont-Zoning-Atlas/"
             "9ea3076cca46c7632115b50d050303e2677b62dc/data/Vermont_Statewide.geojson")
ATLAS_SHA256 = "27fc8caf660085fb43d0c9a9e6b5fb76ed574c3a82f82ff9615ba476f954a385"
GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cousubs_national.zip"
PEP_SUB_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_50.csv"

# The atlas's own data documentation: "Allowed/Conditional" means allowed
# without a public hearing (administrative permit or site plan review).
TREATMENT = {"AP": "allowed", "SP": "allowed", "Allowed/Conditional": "allowed", "CU": "hearing",
             "PR": "prohibited", "Not Mentioned": "nomention", "Overlay": "overlay"}

# Entries that repeat land another entry already maps in full.
DUPLICATES = {"Morristown_Morrisville", "Sandgate F2"}

# Villages, district fragments and one spelling variant -> the town (Census county
# subdivision) they belong to.
PART_OF = {
    "Enosburghfalls": "Enosburgh", "HydeParkVillage": "HydeParkTown",
    "JohnsonTownJohnsonVillage": "JohnsonTown", "Ludlow Village": "Ludlow Town",
    "ManchesterVillage": "Manchester", "North Bennington": "Bennington", "Old Bennington": "Bennington",
    "Stowe Village": "Stowe Town", "Warren_Flood": "Warren", "Warren_Meadow": "Warren",
    "WoodstockVillage": "Woodstock Town",
    "Warren Gore": "Warrens Gore",  # Census: "Warren's gore"
}

# More mapped land than this, relative to Census land area, means duplicated districts
# (a full duplicate is about 2). St. Albans city is 1.29 from a boundary mismatch, not duplicates.
MAX_MAP_RATIO = 1.5

fetch = Fetcher(RAW)


def name_key(name: str) -> tuple[str, str]:
    """(base name, kind) for an atlas or Census name: "RutlandCity" and
    "Rutland city" -> ("rutland", "city"). Kind is "" when the name has none."""
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).replace("_", " ").lower()
    s = re.sub(r"[^a-z ]", "", s)
    s = re.sub(r"^st ", "saint ", re.sub(r"\s+", " ", s).strip())
    m = re.match(r"(.+) (town|city|gore|grant|township|location|purchase)$", s)
    return (m.group(1), m.group(2)) if m else (s, "")


def match_town(jurisdiction: str, county: str, towns: list[dict]) -> dict | None:
    """The Census town for an atlas jurisdiction, by county and name. The file's
    own GEOIDs aren't used: several cities carry the neighboring town's code."""
    base, kind = name_key(PART_OF.get(jurisdiction, jurisdiction))
    same = [t for t in towns if t["county"] == f"{county} County" and t["key"][0] == base]
    if kind:
        same = [t for t in same if t["key"][1] == kind]
    return same[0] if len(same) == 1 else None


def district_row(p: dict, acres: float) -> dict:
    """One district in the shared row format (see zoning_atlas.summarize)."""
    def treat(field):
        return TREATMENT.get(p.get(field), "blank")

    return {
        "jurisdiction": p["JXTN"], "name": p.get("DIST_NAME") or "", "acres": acres, "extinct": 0,
        "overlay": int(p.get("OVER") == "Yes" or p.get("District_Type") == "Overlay"),
        # No single-family treatment recorded: an unflagged overlay or an empty row.
        "skip": int(p.get("UT1") is None or p["JXTN"] in DUPLICATES),
        "f1_treatment": treat("UT1"), "f2_treatment": treat("UT2"), "f3_treatment": treat("UT3"),
        "f4_treatment": treat("UT4"), "adu_treatment": treat("ADUDP"),
        "adu_owner_required": {"Yes": 1, "No": 0}.get(p.get("ADU_Owner_Occupancy_Required")),
        "f1_minlotacres": num(p.get("MIN_LOT_1U")),
        "f1_minparking": num(p.get("F1F_Min_Parking_Spaces")),
        "f4_minparking_2br": num(p.get("F4F_Min_Parking_Spaces_per_mult_BR")),
        "f4_transit_required": {"Yes": 1, "No": 0}.get(p.get("F4F_Proximity_to_Public_Transit_Required")),
    }


def census_towns(gaz_zip: Path, pep_csv: Path, state: str = "VT") -> list[dict]:
    """A state's county subdivisions (Vermont by default): county, population, land acres."""
    with zipfile.ZipFile(gaz_zip) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    land = {}
    for line in text.splitlines()[1:]:
        f = [c.strip() for c in line.split("\t")]
        if f[0] == state:
            land[f[1]] = int(f[5]) * ACRES_PER_SQM
    counties, towns = {}, []
    rows = list(csv.DictReader(io.StringIO(pep_csv.read_text(encoding="latin-1"))))
    for r in rows:
        if r["SUMLEV"] == "050":
            counties[r["COUNTY"]] = r["NAME"]
    for r in rows:
        if r["SUMLEV"] == "061":
            geoid = r["STATE"] + r["COUNTY"] + r["COUSUB"]
            towns.append({"geoid": geoid, "town": r["NAME"], "county": counties[r["COUNTY"]],
                          "pop_2024": int(r["POPESTIMATE2024"]), "land_acres": land.get(geoid, 0.0),
                          "key": name_key(r["NAME"])})
    return towns


def main() -> int:
    src = fetch(ATLAS_URL, "Vermont_Statewide.geojson", ATLAS_SHA256)
    towns = census_towns(fetch(GAZ_URL, "2024_Gaz_cousubs_national.zip"), fetch(PEP_SUB_URL, "sub-est2024_50.csv"))

    rows, unmatched = [], set()
    with open(src, encoding="utf-8") as fh:
        for ft in iter_features(fh):
            p = ft["properties"]
            r = district_row(p, geometry_acres(ft["geometry"]))
            if not r["skip"]:
                town = match_town(p["JXTN"], p["COUNTY"], towns)
                if town is None:
                    unmatched.add((p["JXTN"], p["COUNTY"]))
                    continue
                r["geoid"], r["county"] = town["geoid"], town["county"]
            rows.append(r)
    if unmatched:
        raise SystemExit(f"Atlas jurisdictions with no Census town: {sorted(unmatched)}")

    live = [r for r in rows if not r["overlay"] and not r["skip"]]
    mapped: dict[str, float] = {}
    for r in live:
        mapped[r["geoid"]] = mapped.get(r["geoid"], 0.0) + r["acres"]
    town_rows = [{
        "geoid": t["geoid"], "town": t["town"], "county": t["county"], "pop_2024": t["pop_2024"],
        "land_acres": round(t["land_acres"]), "in_atlas": int(t["geoid"] in mapped),
        "atlas_acres": round(mapped.get(t["geoid"], 0)),
        "atlas_to_land": round(mapped[t["geoid"]] / t["land_acres"], 3)
        if t["geoid"] in mapped and t["land_acres"] else "",
    } for t in sorted(towns, key=lambda t: (t["county"], t["town"]))]
    over = [(t["town"], t["atlas_to_land"]) for t in town_rows
            if t["atlas_to_land"] != "" and t["atlas_to_land"] > MAX_MAP_RATIO]
    if over:
        raise SystemExit(f"Towns mapped well beyond their land area (duplicate districts?): {over}")

    def coverage(trs):
        pop, land = sum(t["pop_2024"] for t in trs), sum(t["land_acres"] for t in trs)
        cov = [t for t in trs if t["in_atlas"]]
        return {"towns": len(trs), "towns_in_atlas": len(cov), "pop_2024": pop,
                "pop_share_in_atlas": round(sum(t["pop_2024"] for t in cov) / pop, 4),
                "land_share_in_atlas": round(sum(t["land_acres"] for t in cov) / land, 4)}

    county_rows = [{"county": c, **coverage([t for t in town_rows if t["county"] == c]),
                    **summarize([r for r in live if r["county"] == c])}
                   for c in sorted({t["county"] for t in town_rows})]
    state_row = {"state": "VT", **coverage(town_rows), **summarize(live)}
    write_csv(DERIVED / "vt_zoning_towns.csv", town_rows)
    write_csv(DERIVED / "vt_zoning_counties.csv", county_rows)
    write_csv(DERIVED / "vt_zoning_state.csv", [state_row])
    fetch.write_checksums()
    print(f"VT: {len(live)} live districts of {len(rows)}; {state_row['towns_in_atlas']} of {len(towns)} towns, "
          f"{state_row['pop_share_in_atlas']:.1%} of population")
    return 0


if __name__ == "__main__":
    sys.exit(main())
