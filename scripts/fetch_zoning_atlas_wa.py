#!/usr/bin/env python3
"""Washington State Zoning Atlas (WAZA): coverage and status-quo summary.

LICENSE: NONE STATED. The Department of Commerce's ArcGIS item ("Washington
State Zoning Atlas", WAZA_Prototype_Layers) carries terms of use that
disclaim accuracy, require users to hold Commerce harmless and may change at
any time; it grants no license. Used on the max-data branch by team decision
(2026-12-20) with this disclosure, behind the cargo feature
`wa-zoning-atlas`; written terms have been requested
(research/data/zoning-atlas-sources.md, open ask 4). commerce.wa.gov blocks
automated requests and is not contacted. Provenance:
research/data/zoning-atlas-wa.md.

The Zones layer holds about 470,000 polygons, so nothing is downloaded row
by row: the ArcGIS server sums zone area for each combination of
jurisdiction, county, residential use, ADUs allowed and primary units per
lot, and only those totals are read. Census inputs (public domain): vintage
2024 place-within-county population.

Outputs (committed; the team's own aggregates):

* data/derived/wa_zoning_state.csv     coverage and area-weighted status quo
* data/derived/wa_zoning_counties.csv  the same per county

    python3 scripts/fetch_zoning_atlas_wa.py

Standard library only.
"""

import csv
import io
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under python3 -I too
from zoning_atlas import (  # noqa: E402
    ACRES_PER_SQM, DERIVED, ROOT, Fetcher, arcgis_group_sums, arcgis_layer_info, summarize, write_csv)

RAW = ROOT / "research" / "data" / "raw" / "zoning_atlas_wa"
LAYER = ("https://services6.arcgis.com/tboeqGwETr5ppr5Q/arcgis/rest/services/"
         "WAZA_Prototype_Layers/FeatureServer/0")
PEP_SUB_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_53.csv"
GROUP_BY = ["GEOID", "COUNTYNAME", "UseResidential", "DenNumAdusAllowed", "DenMaxPrimaryUnitsPerLot"]
# Shape__Area is in Web Mercator square meters, which overstate true area by
# 1/cos^2(latitude). Shares within a county don't depend on it; for the acre
# totals we scale by cos^2 of Washington's central latitude (47.3 degrees).
MERCATOR_TO_TRUE = math.cos(math.radians(47.3)) ** 2

fetch = Fetcher(RAW)


def residential(use: str | None) -> str:
    """WAZA residential-use code -> treatment. P permitted, C conditional;
    LA (limited or accessory, e.g. a caretaker unit) and X don't allow a
    single-family home in its own right; U and blank are unknown."""
    return {"P": "allowed", "C": "hearing", "LA": "prohibited", "X": "prohibited"}.get(use or "", "blank")


def at_least(value, n: int) -> str:
    """Units allowed on a lot -> treatment for an n-unit rule. Negative codes
    (-9999, -1) and blanks are unknown, not zero."""
    if value is None or value < 0:
        return "nomention" if n == 0 else "blank"
    return "allowed" if value >= n else "prohibited"


def group_row(g: dict, counties: dict[str, str]) -> dict:
    """One server-side group in the shared row format (see zoning_atlas.summarize).
    WAZA records how many ADUs and primary units a zone allows, not whether a
    hearing is needed, so "allowed" here means allowed by the zone's rules."""
    adus = g.get("DenNumAdusAllowed")
    units = g.get("DenMaxPrimaryUnitsPerLot")
    return {
        "geoid": g.get("GEOID") or "", "county": counties.get((g.get("COUNTYNAME") or "").split(" ")[0], ""),
        "acres": (g.get("area") or 0.0) * ACRES_PER_SQM * MERCATOR_TO_TRUE,
        "extinct": 0, "overlay": 0, "skip": 0,
        "f1_treatment": residential(g.get("UseResidential")),
        "f2_treatment": at_least(units, 2), "f3_treatment": at_least(units, 3), "f4_treatment": at_least(units, 4),
        "adu_treatment": "nomention" if adus is None or adus < 0 else ("allowed" if adus >= 1 else "prohibited"),
        "adu_owner_required": None,
        "f1_minlotacres": None, "f1_minparking": None, "f4_minparking_2br": None, "f4_transit_required": None,
    }


def populations(pep_csv: Path) -> tuple[dict, dict, dict]:
    """(county name -> population, (place GEOID, county name) -> population in that county,
    county GEOID -> population of its unincorporated balance)."""
    rows = list(csv.DictReader(io.StringIO(pep_csv.read_text(encoding="latin-1"))))
    names = {r["COUNTY"]: r["NAME"] for r in rows if r["SUMLEV"] == "050"}
    county_pop = {r["NAME"]: int(r["POPESTIMATE2024"]) for r in rows if r["SUMLEV"] == "050"}
    place_pop, balance = {}, {}
    for r in rows:
        if r["SUMLEV"] != "157":
            continue
        if r["PLACE"] == "99990":
            balance["53" + r["COUNTY"]] = (names[r["COUNTY"]], int(r["POPESTIMATE2024"]))
        else:
            place_pop[("53" + r["PLACE"], names[r["COUNTY"]])] = int(r["POPESTIMATE2024"])
    return county_pop, place_pop, balance


def main() -> int:
    info = arcgis_layer_info(LAYER)
    edited = info.get("editingInfo", {}).get("lastEditDate")
    groups, digest = arcgis_group_sums(LAYER, GROUP_BY, "Shape__Area", RAW / "wa_zone_groups.json")
    county_pop, place_pop, balance = populations(fetch(PEP_SUB_URL, "sub-est2024_53.csv"))

    # The layer keeps only the first word of two-word county names ("Grays",
    # "Pend", "San", "Walla"); in Washington the first word is unique.
    first = {}
    for name in county_pop:
        word = name.split(" ")[0]
        if word in first:
            raise SystemExit(f"two Washington counties start with {word!r}")
        first[word] = name
    rows = [group_row(g, first) for g in groups]
    if any(not r["county"] for r in rows):
        raise SystemExit("zones with an unknown county name")
    known_places = {g for g, _ in place_pop}
    unknown = sorted({r["geoid"] for r in rows if r["geoid"] not in known_places and r["geoid"] not in balance})
    rows = [r for r in rows if r["geoid"] in known_places or r["geoid"] in balance]
    covered = {r["geoid"] for r in rows}

    def coverage(county: str | None) -> dict:
        pops = county_pop if county is None else {county: county_pop[county]}
        total = sum(pops.values())
        cov = sum(p for (g, c), p in place_pop.items() if g in covered and c in pops)
        cov += sum(p for g, (c, p) in balance.items() if g in covered and c in pops)
        return {"pop_2024": total, "pop_share_in_atlas": round(cov / total, 4) if total else None}

    county_rows = [{"county": c, **coverage(c), **summarize([r for r in rows if r["county"] == c])}
                   for c in sorted(county_pop) if any(r["county"] == c for r in rows)]
    state_row = {"state": "WA", "jurisdictions_in_atlas": len(covered), **coverage(None), **summarize(rows)}
    write_csv(DERIVED / "wa_zoning_counties.csv", county_rows)
    write_csv(DERIVED / "wa_zoning_state.csv", [state_row])
    fetch.checksums.append((f"wa_zone_groups.json (ArcGIS statistics query, lastEditDate {edited})", digest))
    fetch.write_checksums()
    print(f"WA: {len(groups)} zone groups; {len(covered)} jurisdictions with zones, "
          f"{state_row['pop_share_in_atlas']:.1%} of population; {len(unknown)} unmatched GEOIDs {unknown[:5]}; "
          f"layer last edited {edited}; sha256 {digest[:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
