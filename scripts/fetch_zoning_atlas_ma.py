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
import hashlib
import io
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "research" / "data" / "raw" / "zoning_atlas_ma"
OUT = RAW / "derived"  # district-level table, gitignored
DERIVED = ROOT / "data" / "derived"  # committed aggregates

# Mercatus "State and Regional Zoning Atlas Datasets" page links this file via
# https://bit.ly/4mEoNH9, which redirects here (checked 2026-12-02).
ATLAS_URL = "https://www.mercatus.org/sites/default/files/2025-09/ma_zoning_atlas_2023_1.zip"
ATLAS_SHA256 = "d70bac9d5e7a79d55746407347f20b2f1858c89cac831e842b958bcd4255caed"
ATLAS_MEMBER = "MA_Zoning_Atlas_2023.geojson"
GAZ_URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cousubs_national.zip"
PEP_SUB_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_25.csv"

ACRES_PER_SQM = 1 / 4046.8564224
TREATMENTS = ("allowed", "hearing", "prohibited", "nomention")

checksums = []


def fetch(url: str, name: str, sha256: str | None = None) -> Path:
    """Download once into RAW, record (and optionally verify) its checksum."""
    RAW.mkdir(parents=True, exist_ok=True)
    path = RAW / name
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "housing-challenge-zoning/1.0"})
        with urllib.request.urlopen(req, timeout=600) as resp, open(path, "wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    digest = h.hexdigest()
    if sha256 and digest != sha256:
        raise SystemExit(f"{name}: SHA-256 {digest} does not match the pinned {sha256}")
    checksums.append((name, digest))
    return path


def iter_features(fh, chunk: int = 1 << 22):
    """Yield each feature of a GeoJSON FeatureCollection without loading the
    whole file. `fh` is a text stream."""
    dec = json.JSONDecoder()
    buf = fh.read(chunk)
    while '"features"' not in buf:
        more = fh.read(chunk)
        if not more:
            return
        buf += more
    start = buf.index('"features"')
    while "[" not in buf[start:]:
        buf += fh.read(chunk)
    buf = buf[buf.index("[", start) + 1:]
    while True:
        buf = buf.lstrip().lstrip(",").lstrip()
        if buf.startswith("]"):
            return
        try:
            obj, end = dec.raw_decode(buf)
        except json.JSONDecodeError:
            more = fh.read(chunk)
            if not more:
                if not buf.strip():
                    return
                raise
            buf += more
            continue
        yield obj
        buf = buf[end:]


def num(value) -> float | None:
    """A plain number, or None. The atlas stores numbers as strings and uses free
    text where a rule has no single value ("see 5.2", "1 per 3,000 sf"); those
    return None rather than a guess."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace(",", "")
    if re.fullmatch(r"-?\d+(\.\d+)?|-?\.\d+", s):
        return float(s)
    return None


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


def allows(treatment: str) -> bool:
    """Allowed by right or with a public hearing (special permit)."""
    return treatment in ("allowed", "hearing")


def summarize(rows: list[dict]) -> dict:
    """Acreage-weighted status quo for a set of (live, base) districts.

    Shares of all zoned acres unless the name says otherwise. "sf" = acres where
    single-family homes may be built (by right or by hearing), the land where an
    ADU or a lot-level missing-middle reform would apply."""
    live = [r for r in rows if not r["extinct"] and not r["overlay"]]
    total = sum(r["acres"] for r in live)
    sf = [r for r in live if allows(r["f1_treatment"])]
    sf_acres = sum(r["acres"] for r in sf)

    def share(pred, among=live, denom=None):
        d = total if denom is None else denom
        return round(sum(r["acres"] for r in among if pred(r)) / d, 4) if d else None

    out = {
        "districts": len(live),
        "zoned_acres": round(total),
        "sf_acres": round(sf_acres),
        "share_sf": share(lambda r: True, sf),
    }
    for k in TREATMENTS:
        out[f"adu_{k}"] = share(lambda r, k=k: r["adu_treatment"] == k)
        out[f"adu_{k}_of_sf"] = share(lambda r, k=k: r["adu_treatment"] == k, sf, sf_acres)
    adu_ok = [r for r in live if allows(r["adu_treatment"])]
    adu_acres = sum(r["acres"] for r in adu_ok)
    out["adu_owner_required_of_adu"] = share(lambda r: r["adu_owner_required"] == 1, adu_ok, adu_acres)
    for n in (1, 2, 3, 4):
        out[f"f{n}_allowed"] = share(lambda r, n=n: r[f"f{n}_treatment"] == "allowed")
        out[f"f{n}_hearing"] = share(lambda r, n=n: r[f"f{n}_treatment"] == "hearing")
    out["f2_allowed_of_sf"] = share(lambda r: r["f2_treatment"] == "allowed", sf, sf_acres)
    out["f4_allowed_of_sf"] = share(lambda r: r["f4_treatment"] == "allowed", sf, sf_acres)
    out["sf_only_by_right"] = share(
        lambda r: r["f1_treatment"] == "allowed" and r["f2_treatment"] != "allowed"
        and r["f3_treatment"] != "allowed" and r["f4_treatment"] != "allowed")
    out["minlot_ge_1ac_of_sf"] = share(lambda r: (r["f1_minlotacres"] or 0) >= 1, sf, sf_acres)
    out["minlot_unparsed_of_sf"] = share(lambda r: r["f1_minlotacres"] is None, sf, sf_acres)
    f4 = [r for r in live if allows(r["f4_treatment"])]
    f4_acres = sum(r["acres"] for r in f4)
    out["f4_park_ge2_per_2br_of_f4"] = share(lambda r: (r["f4_minparking_2br"] or 0) >= 2, f4, f4_acres)
    out["f4_park_unparsed_of_f4"] = share(lambda r: r["f4_minparking_2br"] is None, f4, f4_acres)
    out["f4_transit_required_of_f4"] = share(lambda r: r["f4_transit_required"] == 1, f4, f4_acres)
    out["f1_park_ge2_of_sf"] = share(lambda r: (r["f1_minparking"] or 0) >= 2, sf, sf_acres)
    return out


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


def write_csv(path: Path, rows: list[dict]):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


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
    with open(RAW / "CHECKSUMS.txt", "w") as f:
        for name, digest in checksums:
            f.write(f"{digest}  {name}\n")

    print(json.dumps(state_row, indent=1))
    print(f"\nWrote {len(county_rows)} counties and {len(town_rows)} towns to data/derived/ma_zoning_*.csv; "
          f"{len(rows)} districts to {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
