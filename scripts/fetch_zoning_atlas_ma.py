#!/usr/bin/env python3
"""Massachusetts Zoning Atlas (2023): coverage check and status-quo summary.

LICENSE: NO LICENSE OR TERMS OF USE STATED. The team chose to use this file
after the Challenge Team's 2026-11-24 guidance, on its conditions: disclose the
license status, never pull data from zoningatlas.org (this script downloads
only from mercatus.org), and keep it separable so adopters can drop it. See
research/data/zoning-atlas-ma.md. Written reuse terms have been requested.

Inputs:

* Massachusetts Zoning Atlas 2023 GeoJSON, as compiled by the Mercatus Center
  from the Suffolk University Law School team (zoning-atlas-ma.md). The SHA-256
  is pinned below; the script stops if the file changes.
* Census Gazetteer 2024, county subdivisions (land area per town;
  census-tiger-line.md). Public domain.
* Census PEP vintage 2024 sub-county totals (town population;
  census-population-estimates.md). Public domain.

Outputs:

* data/derived/ma_zoning_state.csv    the state: coverage and area-weighted status quo
* data/derived/ma_zoning_counties.csv one row per county, same columns
* data/derived/ma_zoning_towns.csv    one row per Census town: in the atlas or
  not, population, land, mapped share
* research/data/raw/zoning_atlas_ma/derived/districts.csv (gitignored): one row
  per zoning district. Not committed, because it is a near-copy of the source.

    python3 scripts/fetch_zoning_atlas_ma.py

Standard library only. The 636 MB GeoJSON is read one feature at a time.
"""

import csv
import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under python3 -I too
from zoning_atlas import (  # noqa: F401  (re-exported for the tests)
    ACRES_PER_SQM, DERIVED, ROOT, TREATMENTS, Fetcher, allows, iter_features, num, summarize, write_csv)

RAW = ROOT / "research" / "data" / "raw" / "zoning_atlas_ma"
OUT = RAW / "derived"  # district-level table, gitignored

# Mercatus "State and Regional Zoning Atlas Datasets" page links this file via
# https://bit.ly/4mEoNH9, which redirects here (checked 2026-12-02).
ATLAS_URL = "https://www.mercatus.org/sites/default/files/2025-09/ma_zoning_atlas_2023_1.zip"
ATLAS_SHA256 = "d70bac9d5e7a79d55746407347f20b2f1858c89cac831e842b958bcd4255caed"
ATLAS_MEMBER = "MA_Zoning_Atlas_2023.geojson"
GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cousubs_national.zip"
PEP_SUB_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_25.csv"

fetch = Fetcher(RAW)


def town_key(name: str) -> str:
    """Join key between atlas jurisdiction names and Census town names."""
    s = name.lower().strip()
    s = re.sub(r"\s*\((town|city)\)$", "", s)
    s = re.sub(r"\s+(town city|city|town)$", "", s)
    return re.sub(r"\s+", " ", s)


def district_row(p: dict) -> dict:
    """The fields that matter for the five scenarios, cleaned."""
    def t(k):
        v = (p.get(k) or "").strip()
        return v if v else "blank"

    return {
        "district_id": p.get("id"),
        "jurisdiction": p.get("jurisdiction", ""),
        "county": p.get("county", ""),
        "abbrvname": p.get("abbrvname", ""),
        "name": p.get("name", ""),
        "type": p.get("type", ""),  # R residential, M mixed, X nonresidential
        "acres": float(p.get("acres") or 0.0),
        "extinct": int(p.get("extinct") or 0),
        "overlay": int(p.get("overlay") or 0),
        "affordable_district": int(p.get("affordable_district") or 0),
        "elderly_district": int(p.get("elderly_district") or 0),
        "effectivedate": p.get("effectivedate") or "",
        # Missing middle
        "f1_treatment": t("family1_treatment"),
        "f2_treatment": t("family2_treatment"),
        "f3_treatment": t("family3_treatment"),
        "f4_treatment": t("family4_treatment"),
        "f1_minlotacres": num(p.get("family1_minlotacres")),
        "f2_minlotacres": num(p.get("family2_minlotacres")),
        "f3_minlotacres": num(p.get("family3_minlotacres")),
        "f4_minlotacres": num(p.get("family4_minlotacres")),
        "f4_maxunitsperacre": num(p.get("family4_maxunitsperacre")),
        "f4_maxheightft": num(p.get("family4_maxheightft")),
        # ADUs
        "adu_treatment": t("accessory_treatment"),
        "adu_owner_required": p.get("accessory_owner_required"),
        "adu_family_required": p.get("accessory_family_required"),
        "adu_maxsqft": num(p.get("accessory_maxsqft")),
        "adu_minlotacres": num(p.get("accessory_minlotacres")),
        "adu_minparking": num(p.get("accessory_minparking")),
        # Parking
        "f1_minparking": num(p.get("family1_minparking")),
        "f2_minparking_2br": num(p.get("family2_minparking_2br")),
        "f4_minparking_1br": num(p.get("family4_minparking_1br")),
        "f4_minparking_2br": num(p.get("family4_minparking_2br")),
        # TOD (the atlas only says whether transit is *required*; no stop locations)
        "f3_transit_required": p.get("family3_transit_required"),
        "f4_transit_required": p.get("family4_transit_required"),
    }


# Mapped district acres are usually below Census land area (median 0.72 in the
# 2023 file), plausibly because rights-of-way, water and unzoned public land are
# left out. A town far below that is probably only partly mapped.
PARTIAL_MAP_RATIO = 0.4


def partial_map(mapped: float | None, land: float | None) -> bool:
    """True for a town in the atlas whose districts cover too little of its land."""
    return mapped is not None and bool(land) and mapped / land < PARTIAL_MAP_RATIO


def census_towns(gaz_zip: Path, pep_csv: Path) -> dict:
    """Census towns in MA keyed by town_key: county, population, land acres."""
    counties, towns = {}, {}
    for r in csv.DictReader(io.StringIO(pep_csv.read_text(encoding="latin-1"))):
        if r["STATE"] != "25":
            continue
        if r["SUMLEV"] == "050":
            counties[r["COUNTY"]] = r["NAME"]
        elif r["SUMLEV"] == "061":
            towns[r["STATE"] + r["COUNTY"] + r["COUSUB"]] = {
                "town": r["NAME"], "county_fips": r["COUNTY"],
                "pop_2024": int(r["POPESTIMATE2024"]), "land_acres": None,
            }
    with zipfile.ZipFile(gaz_zip) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    for line in text.splitlines()[1:]:
        f = [c.strip() for c in line.split("\t")]
        if f[0] == "MA" and f[1] in towns:
            towns[f[1]]["land_acres"] = int(f[5]) * ACRES_PER_SQM
    out = {}
    for geoid, t in towns.items():
        t["county"] = counties.get(t["county_fips"], "")
        t["geoid"] = geoid
        out[town_key(t["town"])] = t
    return out


def main() -> int:
    atlas_zip = fetch(ATLAS_URL, "ma_zoning_atlas_2023_1.zip", ATLAS_SHA256)
    gaz = fetch(GAZ_URL, "2024_Gaz_cousubs_national.zip")
    pep = fetch(PEP_SUB_URL, "sub-est2024_25.csv")

    with zipfile.ZipFile(atlas_zip) as z, z.open(ATLAS_MEMBER) as raw:
        rows = [district_row(ft["properties"]) for ft in iter_features(io.TextIOWrapper(raw, "utf-8"))]

    towns = census_towns(gaz, pep)
    atlas_towns = {}
    for r in rows:
        atlas_towns.setdefault(town_key(r["jurisdiction"]), 0.0)
        if not r["extinct"] and not r["overlay"]:
            atlas_towns[town_key(r["jurisdiction"])] += r["acres"]
    unmatched = sorted(set(atlas_towns) - set(towns))
    if unmatched:
        raise SystemExit(f"Atlas jurisdictions with no Census town: {unmatched}")

    town_rows = []
    for key, t in sorted(towns.items(), key=lambda kv: (kv[1]["county"], kv[1]["town"])):
        mapped = atlas_towns.get(key)
        town_rows.append({
            "geoid": t["geoid"], "town": t["town"], "county": t["county"], "pop_2024": t["pop_2024"],
            "land_acres": round(t["land_acres"] or 0), "in_atlas": int(mapped is not None),
            "atlas_acres": round(mapped or 0),
            "atlas_to_land": round(mapped / t["land_acres"], 3) if mapped and t["land_acres"] else "",
            "partial_map": int(partial_map(mapped, t["land_acres"])),
        })

    def coverage(trs):
        pop = sum(t["pop_2024"] for t in trs)
        land = sum(t["land_acres"] for t in trs)
        cov = [t for t in trs if t["in_atlas"]]
        return {
            "towns": len(trs), "towns_in_atlas": len(cov),
            "pop_2024": pop, "pop_share_in_atlas": round(sum(t["pop_2024"] for t in cov) / pop, 4),
            "land_share_in_atlas": round(sum(t["land_acres"] for t in cov) / land, 4),
        }

    county_rows = []
    for county in sorted({t["county"] for t in town_rows}):
        trs = [t for t in town_rows if t["county"] == county]
        drs = [r for r in rows if r["county"] == county]
        county_rows.append({"county": county, **coverage(trs), **summarize(drs)})
    state_row = {"state": "MA", **coverage(town_rows), **summarize(rows)}

    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "districts.csv", rows)
    write_csv(DERIVED / "ma_zoning_towns.csv", town_rows)
    write_csv(DERIVED / "ma_zoning_counties.csv", county_rows)
    write_csv(DERIVED / "ma_zoning_state.csv", [state_row])
    fetch.write_checksums()

    print(json.dumps(state_row, indent=1))
    print(f"\nWrote {len(county_rows)} counties and {len(town_rows)} towns to data/derived/ma_zoning_*.csv; "
          f"{len(rows)} districts to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
