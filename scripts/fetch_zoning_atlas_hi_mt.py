#!/usr/bin/env python3
"""Hawaii and Montana Zoning Atlases: coverage and status-quo summary.

LICENSES: both atlases are MIT-licensed on GitHub, and each file here is
byte-identical to the one in the Mercatus zip (SHA-256 pinned below; see
research/data/zoning-atlas-sources.md):

* Hawaii: CodeWithAloha/Hawaii-Zoning-Atlas, data/final.geojson
  (MIT, Copyright (c) 2022 Hawaii Zoning Atlas)
* Montana: National-Zoning-Atlas/MontanaAtlas, web-map/data/final.geojson
  (MIT, Copyright (c) 2022 National Zoning Atlas). Fetched from github.com,
  never from zoningatlas.org.

Census inputs (public domain): 2024 cartographic county boundaries (to place
each district in a county; neither atlas has a county field), 2024 Gazetteer
county land area, and vintage 2024 county and place population.

Outputs (committed; the team's own aggregates. District rows are not
committed, per AGENTS.md "no third-party content"):

* data/derived/{hi,mt}_zoning_state.csv     coverage and area-weighted status quo
* data/derived/{hi,mt}_zoning_counties.csv  the same per county
* data/derived/mt_zoning_jurisdictions.csv  Montana's 62 atlas jurisdictions:
  kind (city, county unincorporated area, county zoning district), county, acres

    python3 scripts/fetch_zoning_atlas_hi_mt.py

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
    ACRES_PER_SQM, DERIVED, ROOT, Fetcher, allows, county_of, iter_features, read_counties_shp,
    summarize, write_csv)

RAW = ROOT / "research" / "data" / "raw" / "zoning_atlas_hi_mt"

STATES = {
    "HI": {
        "fips": "15",
        "url": "https://raw.githubusercontent.com/CodeWithAloha/Hawaii-Zoning-Atlas/"
               "31b1d214ee85fcd67d6995cd2176473026e1dce8/data/final.geojson",
        "sha256": "d1b7d4d0b9d052114efff306198b3738c3b21962429d3e1619791f3605f1e255",
        "pep_sub": "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_15.csv",
        # Minimum-lot-size letter codes (data dictionary, HI/TN): lower bound of each bucket, acres.
        "lot_codes": {"A": 0.0, "B": 0.1, "C": 0.47, "D": 0.92, "E": 1.84},
        "large_lot": 0.92,
    },
    "MT": {
        "fips": "30",
        "url": "https://raw.githubusercontent.com/National-Zoning-Atlas/MontanaAtlas/"
               "f1bc68b23b98c79237e815f1f7f0ceb0da3da0d3/web-map/data/final.geojson",
        "sha256": "16fbd4024aabc89b4635cacf910d6d358f1c59ee9ffc4d3982f8301ad3b19e8d",
        "pep_sub": "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_30.csv",
        "lot_codes": {"A": 0.0, "B": 0.01, "C": 0.062, "D": 0.125, "E": 0.25, "F": 0.5},
        "large_lot": 0.5,
    },
}
COUNTY_SHP = "https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip"
GAZ_COUNTIES = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip"
PEP_COUNTY = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/co-est2024-alldata.csv"

# Treatment codes in the abbreviated (HI/MT) files -> the text values the MA file uses.
TREATMENT = {"A": "allowed", "AH": "hearing", "Public Hearing": "hearing", "N": "prohibited",
             "O": "overlay", "IR": "income_restricted"}
# Atlas jurisdiction -> Census place, where plain name matching can't work.
PLACE_ALIAS = {"butte-silver bow (county/city)": "butte-silver bow (balance)"}

fetch = Fetcher(RAW)


def treatment(code, missing: str) -> str:
    if code is None or code == "":
        return missing
    return TREATMENT.get(code, f"other:{code}")


def f1_parking(text) -> float | None:
    """Single-family minimum from Montana's free-text PK field ("1.0 for 1-family; ...").
    Blank means the atlas didn't record a rule, not that there is none."""
    m = re.search(r"(\d+(?:\.\d+)?) for 1-family", text or "")
    return float(m.group(1)) if m else None


def district_row(p: dict, state: str) -> dict:
    """One district in the shared row format (see zoning_atlas.summarize)."""
    codes = STATES[state]["lot_codes"]
    row = {
        "state": state,
        "jurisdiction": " ".join((p.get("T") or "").split()),  # one MT name has a line break
        "name": " ".join((p.get("Z") or "").split()),
        "type": p.get("Ty") or "",
        "acres": max(0.0, float(p.get("MA") or 0.0)),  # tiny negative areas are GIS noise
        "extinct": 0,
        "overlay": int(p.get("O") == "Yes"),
        # No district type: the dictionary says the row is a whole jurisdiction,
        # extinct or unmapped. Leave it out of the status quo.
        "skip": int(not p.get("Ty")),
        "f1_treatment": treatment(p.get("1F"), "blank"),
        "f2_treatment": treatment(p.get("2F"), "blank"),
        "f3_treatment": treatment(p.get("3F"), "blank"),
        "f4_treatment": treatment(p.get("4F"), "blank"),
        # HI and MT encode "not mentioned" as an empty ADU treatment.
        "adu_treatment": treatment(p.get("AD"), "nomention"),
        "adu_owner_required": {"Yes": 1, "No": 0}.get(p.get("AOwn")),
        "f1_lot_code": p.get("1MLS") if p.get("1MLS") in codes else None,
    }
    if state == "MT":
        row["f1_minparking"] = f1_parking(p.get("PK"))
    return row


def lot_shares(rows: list[dict], state: str) -> dict:
    """Shares of single-family land by minimum-lot bucket. The buckets differ by
    state, so the large-lot threshold is reported with the share."""
    cfg = STATES[state]
    live = [r for r in rows if not r["overlay"] and not r["skip"]]
    sf = [r for r in live if allows(r["f1_treatment"])]
    acres = sum(r["acres"] for r in sf)

    def s(pred):
        return round(sum(r["acres"] for r in sf if pred(r)) / acres, 4) if acres else None

    return {
        "minlot_large_threshold_ac": cfg["large_lot"],
        "minlot_large_of_sf": s(lambda r: r["f1_lot_code"] is not None
                                and cfg["lot_codes"][r["f1_lot_code"]] >= cfg["large_lot"]),
        "minlot_none_of_sf": s(lambda r: r["f1_lot_code"] == "A"),
        "minlot_unknown_of_sf": s(lambda r: r["f1_lot_code"] is None),
    }


def place_key(name: str) -> str:
    s = name.lower().strip()
    s = re.sub(r"\s*\(city\)$", "", s)
    s = re.sub(r"\s+(city|town)$", "", s)
    return PLACE_ALIAS.get(s, s)


def census_tables(state: str, gaz_zip: Path, pep_county: Path, pep_sub: Path):
    """County land acres and population; incorporated-place population by county."""
    fips = STATES[state]["fips"]
    with zipfile.ZipFile(gaz_zip) as z:
        gaz = z.read(z.namelist()[0]).decode("latin-1")
    land = {}
    for line in gaz.splitlines()[1:]:
        f = [c.strip() for c in line.split("\t")]
        if f[1][:2] == fips:
            land[f[1]] = int(f[4]) * ACRES_PER_SQM
    pop = {}
    for r in csv.DictReader(io.StringIO(pep_county.read_text(encoding="latin-1"))):
        if r["STATE"] == fips and r["SUMLEV"] == "050":
            pop[fips + r["COUNTY"]] = (r["CTYNAME"], int(r["POPESTIMATE2024"]))
    places = {}  # place key -> {county geoid: population in that county}
    for r in csv.DictReader(io.StringIO(pep_sub.read_text(encoding="latin-1"))):
        if r["SUMLEV"] == "157":  # place part within a county
            places.setdefault(place_key(r["NAME"]), {})[fips + r["COUNTY"]] = int(r["POPESTIMATE2024"])
    return land, pop, places


def classify(jurisdiction: str, places: dict) -> str:
    key = place_key(jurisdiction)
    if key in places:
        return "city"
    if "county" in key and "unincorporated" in key:
        return "county_unincorporated"
    return "county_zoning_district"  # e.g. Missoula County RZD/SD/PUD, Gallatin County districts


def run_state(state: str, county_shp: Path, gaz: Path, pep_county: Path) -> None:
    cfg = STATES[state]
    src = fetch(cfg["url"], f"{state.lower()}_final.geojson", cfg["sha256"])
    pep_sub = fetch(cfg["pep_sub"], f"sub-est2024_{cfg['fips']}.csv")
    counties = read_counties_shp(county_shp, cfg["fips"])
    land, pop, places = census_tables(state, gaz, pep_county, pep_sub)
    names = {c["geoid"]: c["name"] for c in counties}

    rows = []
    with open(src, encoding="utf-8") as fh:
        for ft in iter_features(fh):
            r = district_row(ft["properties"], state)
            r["county_geoid"] = county_of(ft.get("geometry"), counties)
            rows.append(r)

    # Each jurisdiction's county is where most of its acreage lies.
    jur_county: dict[str, dict[str, float]] = {}
    for r in rows:
        if r["county_geoid"]:
            c = jur_county.setdefault(r["jurisdiction"], {})
            c[r["county_geoid"]] = c.get(r["county_geoid"], 0) + r["acres"] + 1e-9
    jurisdictions = []
    for j in sorted(jur_county):
        geoid = max(jur_county[j], key=jur_county[j].get)
        kind = classify(j, places) if state == "MT" else "county"
        acres = sum(r["acres"] for r in rows if r["jurisdiction"] == j and not r["overlay"])
        jurisdictions.append({"jurisdiction": j, "kind": kind, "county_geoid": geoid,
                              "county": names.get(geoid, ""), "mapped_acres": round(acres)})
    if state == "HI":  # Hawaii's jurisdictions are its counties: check the geometry agrees.
        bad = [j for j in jurisdictions if not j["county"].startswith(j["jurisdiction"])]
        if bad:
            raise SystemExit(f"HI county assignment disagrees with the atlas: {bad}")

    covered_places = {place_key(j["jurisdiction"]) for j in jurisdictions if j["kind"] == "city"}

    def coverage(geoids: list[str]) -> dict:
        # Same district set as the status quo: classified base districts only.
        live = [r for r in rows if not r["overlay"] and not r["skip"]]
        mapped = sum(r["acres"] for r in live if r["county_geoid"] in geoids)
        land_acres = sum(land[g] for g in geoids)
        total_pop = sum(pop[g][1] for g in geoids)
        cov_counties = {r["county_geoid"] for r in live if r["acres"] > 0}
        out = {"counties": len(geoids), "counties_in_atlas": len(set(geoids) & cov_counties),
               "pop_2024": total_pop, "land_share_mapped": round(mapped / land_acres, 4) if land_acres else None}
        if state == "HI":
            out["pop_share_in_atlas"] = round(sum(pop[g][1] for g in geoids if g in cov_counties) / total_pop, 4)
        else:
            in_places = sum(n for k in covered_places for g, n in places[k].items() if g in geoids)
            out["pop_share_in_atlas_cities"] = round(in_places / total_pop, 4) if total_pop else None
            out["has_county_zoning"] = int(any(
                j["kind"] != "city" and j["county_geoid"] in geoids for j in jurisdictions))
        return out

    all_geoids = sorted(pop)
    state_row = {"state": state, **coverage(all_geoids), **summarize(rows), **lot_shares(rows, state)}
    county_rows = []
    for g in all_geoids:
        crow = [r for r in rows if r["county_geoid"] == g]
        county_rows.append({"county_geoid": g, "county": pop[g][0], **coverage([g]),
                            **summarize(crow), **lot_shares(crow, state)})

    write_csv(DERIVED / f"{state.lower()}_zoning_state.csv", [state_row])
    write_csv(DERIVED / f"{state.lower()}_zoning_counties.csv", county_rows)
    if state == "MT":
        write_csv(DERIVED / "mt_zoning_jurisdictions.csv", jurisdictions)
    unassigned = sum(1 for r in rows if not r["county_geoid"])
    print(f"{state}: {len(rows)} districts, {len(jurisdictions)} jurisdictions, "
          f"{state_row['counties_in_atlas']} of {state_row['counties']} counties; "
          f"{unassigned} districts with no county (no geometry)")


def main() -> int:
    county_shp = fetch(COUNTY_SHP, "cb_2024_us_county_500k.zip")
    gaz = fetch(GAZ_COUNTIES, "2024_Gaz_counties_national.zip")
    pep_county = fetch(PEP_COUNTY, "co-est2024-alldata.csv")
    for state in STATES:
        run_state(state, county_shp, gaz, pep_county)
    fetch.write_checksums()
    return 0


if __name__ == "__main__":
    sys.exit(main())
