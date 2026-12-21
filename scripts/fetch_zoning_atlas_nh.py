#!/usr/bin/env python3
"""New Hampshire Zoning Atlas: coverage and status-quo summary.

LICENSE: NONE STATED. The publisher's ArcGIS item ("NH Zoning Atlas Full
Districts", Center for Ethics in Society, Saint Anselm College) gives only an
"informational only" accuracy disclaimer, no license or terms of reuse. Used
on the max-data branch by team decision (2026-12-20) with this disclosure,
behind the cargo feature `nh-zoning-atlas`; written terms have been requested
(research/data/zoning-atlas-sources.md, open ask 1). Never fetched from
zoningatlas.org. Provenance: research/data/zoning-atlas-nh.md.

Reads attributes only (no geometry) from the publisher's ArcGIS FeatureServer,
requesting just the fields below. Census inputs (public domain): 2024 Gazetteer
county-subdivision land area and vintage 2024 town population.

Outputs (committed; the team's own aggregates, no district rows):

* data/derived/nh_zoning_state.csv     coverage and area-weighted status quo
* data/derived/nh_zoning_counties.csv  the same per county
* data/derived/nh_zoning_towns.csv     which towns the atlas covers

    python3 scripts/fetch_zoning_atlas_nh.py

Standard library only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under python3 -I too
from fetch_zoning_atlas_vt import census_towns, name_key  # noqa: E402
from zoning_atlas import (  # noqa: E402
    DERIVED, ROOT, Fetcher, arcgis_layer_info, arcgis_records, num, summarize, write_csv)

RAW = ROOT / "research" / "data" / "raw" / "zoning_atlas_nh"
LAYER = ("https://services1.arcgis.com/aguSsLS841Hp3EC4/arcgis/rest/services/"
         "NH_Zoning_Atlas_Full_Districts/FeatureServer/0")
GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cousubs_national.zip"
PEP_SUB_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_33.csv"
FIELDS = [
    "OBJECTID", "Jurisdiction", "County", "Acres", "District_Mapped_But_Extinct", "Overlay",
    "Type_of_Zoning_District", "F1_Family_Treatment", "F2_Family_Treatment", "F3_Family_Treatment",
    "F4_Family_Treatment", "Accessory_Dwelling_Unit__ADU__T", "ADU_Owner_Occupancy_Required",
    "F1_Family_Min_Lot__ACRES_", "F1_Family_Min___Parking_Spaces", "F4_Family_Min___Parking_Spaces1",
]
# National Zoning Atlas coding, as in Vermont: "Allowed/Conditional" means
# allowed without a public hearing.
TREATMENT = {"Allowed/Conditional": "allowed", "Public Hearing": "hearing", "Prohibited": "prohibited"}
# Village districts and precincts with their own zoning count toward the town
# they lie in; one name is truncated in the layer.
ALIAS: dict[str, str] = {
    "Atkinson and Gilmanton Academy Gran": "Atkinson and Gilmanton Academy grant",
    "Haverhill Corner Precinct": "Haverhill", "Mountain Lakes Village District": "Haverhill",
    "Hopkinton Village Precinct": "Hopkinton",
    "Kearsarge Lighting Precinct": "Conway",
    "Little Boar's Head": "North Hampton",
    "Lower Bartlett Water Precinct": "Bartlett",
    "North Walpole Village District": "Walpole",
    # The former Pease Air Force Base lies in Portsmouth and Newington; counted with Portsmouth.
    "Pease Development Authority": "Portsmouth",
    "Rye Beach Village District": "Rye",
    "Seabrook Beach Village District": "Seabrook",
    "Hart's Location": "Hart's Location town",  # Census: "Hart's Location town"
}
MAX_MAP_RATIO = 1.5

fetch = Fetcher(RAW)


def district_row(p: dict) -> dict:
    """One district in the shared row format (see zoning_atlas.summarize)."""
    def treat(field):
        return TREATMENT.get(p.get(field), "blank")

    return {
        "jurisdiction": p.get("Jurisdiction") or "", "acres": float(p.get("Acres") or 0.0),
        "extinct": int(p.get("District_Mapped_But_Extinct") == "Yes"),
        "overlay": int(p.get("Overlay") == "Yes"),
        # No single-family treatment: an empty row (69 in the 2024 layer).
        "skip": int(p.get("F1_Family_Treatment") is None),
        "f1_treatment": treat("F1_Family_Treatment"), "f2_treatment": treat("F2_Family_Treatment"),
        "f3_treatment": treat("F3_Family_Treatment"), "f4_treatment": treat("F4_Family_Treatment"),
        "adu_treatment": treat("Accessory_Dwelling_Unit__ADU__T"),
        "adu_owner_required": {"Yes": 1, "No": 0}.get(p.get("ADU_Owner_Occupancy_Required")),
        "f1_minlotacres": num(p.get("F1_Family_Min_Lot__ACRES_")),
        "f1_minparking": num(p.get("F1_Family_Min___Parking_Spaces")),
        "f4_minparking_2br": num(p.get("F4_Family_Min___Parking_Spaces1")),
    }


def match_town(jurisdiction: str, county: str, towns: list[dict]) -> dict | None:
    """The Census town for an atlas jurisdiction, by county and name."""
    base, kind = name_key(ALIAS.get(jurisdiction, jurisdiction))
    same = [t for t in towns if t["county"] == f"{county} County" and t["key"][0] == base]
    if kind and len(same) > 1:
        same = [t for t in same if t["key"][1] == kind]
    return same[0] if len(same) == 1 else None


def main() -> int:
    info = arcgis_layer_info(LAYER)
    edited = info.get("editingInfo", {}).get("lastEditDate")
    records, digest = arcgis_records(LAYER, FIELDS, RAW / "nh_districts.json")
    towns = census_towns(fetch(GAZ_URL, "2024_Gaz_cousubs_national.zip"), fetch(PEP_SUB_URL, "sub-est2024_33.csv"),
                         state="NH")

    rows, unmatched = [], set()
    for p in records:
        r = district_row(p)
        if not r["skip"]:
            town = match_town(r["jurisdiction"], p.get("County") or "", towns)
            if town is None:
                unmatched.add((r["jurisdiction"], p.get("County")))
                continue
            r["geoid"], r["county"] = town["geoid"], town["county"]
        rows.append(r)
    if unmatched:
        raise SystemExit(f"Atlas jurisdictions with no Census town: {sorted(unmatched)}")

    live = [r for r in rows if not r["overlay"] and not r["skip"] and not r["extinct"]]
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
    state_row = {"state": "NH", **coverage(town_rows), **summarize(live)}
    write_csv(DERIVED / "nh_zoning_towns.csv", town_rows)
    write_csv(DERIVED / "nh_zoning_counties.csv", county_rows)
    write_csv(DERIVED / "nh_zoning_state.csv", [state_row])
    fetch.checksums.append(("nh_districts.json (ArcGIS query, lastEditDate %s)" % edited, digest))
    fetch.write_checksums()
    print(f"NH: {len(live)} live districts of {len(rows)}; {state_row['towns_in_atlas']} of {len(towns)} towns, "
          f"{state_row['pop_share_in_atlas']:.1%} of population; layer last edited {edited}; sha256 {digest[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
