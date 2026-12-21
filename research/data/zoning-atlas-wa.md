# Washington State Zoning Atlas (WAZA)

| Field | Value |
| --- | --- |
| **Name** | Washington State Zoning Atlas, `WAZA_Prototype_Layers`, layer 0 (Zones) |
| **Source URL** | ArcGIS item https://www.arcgis.com/home/item.html?id=743c0f2e1c1b4a438452c4d40ff53d74; service `https://services6.arcgis.com/tboeqGwETr5ppr5Q/arcgis/rest/services/WAZA_Prototype_Layers/FeatureServer/0` |
| **Publisher** | Washington State Department of Commerce (developed with MAKERS architecture and urban design and the University of Washington) |
| **Access method** | ArcGIS REST **statistics query** by [`scripts/fetch_zoning_atlas_wa.py`](../../scripts/fetch_zoning_atlas_wa.py): the server returns the count and summed area of zones for each combination of `GEOID`, `COUNTYNAME`, `UseResidential`, `DenNumAdusAllowed` and `DenMaxPrimaryUnitsPerLot`. No zone rows or geometry are downloaded. Cached in `research/data/raw/zoning_atlas_wa/` with its SHA-256. commerce.wa.gov blocks automated requests and is not contacted. |
| **Version / vintage used** | Layer last edited 2025-10-21 (`editingInfo.lastEditDate` 1761064488889) |
| **Access date** | 2026-12-20. SHA-256 of the query response `cc60a9c5b32fc4889d7e79fbc3e3ed8b6556430ceefffd211c932b4349170f16` |
| **License / terms** | **No license.** The item's terms of use say Commerce provides the data "as-is", disclaim accuracy, require users to hold Commerce harmless, and may change at any time. They neither grant nor forbid reuse. This fails the repository's data license rule (AGENTS.md §2). It is used **only on the `max-data` branch, by team decision of 2026-12-20**, disclosed here, behind the cargo feature `wa-zoning-atlas`. Written terms were requested from Commerce ([zoning-atlas-sources.md](zoning-atlas-sources.md), open ask 4). Don't merge into the submission until terms arrive. |
| **Restrictions** | As-is, hold-harmless terms; no redistribution of zone rows (only county and state aggregates are committed). No personal data in the fields read. |
| **Geography & time coverage** | 278 of 320 jurisdictions (99.3% of the 2024 population) in 38 of 39 counties; Ferry County has no zones in the layer |
| **Size** | 470,130 zone polygons on the server; 1,502 aggregated groups downloaded |
| **Used for (scenarios)** | ADUs and missing middle (zoning headroom in the scenario engine) |

## Description

Washington's own zoning atlas, normalizing each jurisdiction's zoning into common fields: uses allowed (`UseResidential`: P permitted, C conditional, LA limited or accessory, X prohibited, U unknown), dimensions, density, primary units per lot, number of ADUs allowed, ADU owner occupancy and parking minimums.

## Cleaning & transformation steps

All in [`scripts/fetch_zoning_atlas_wa.py`](../../scripts/fetch_zoning_atlas_wa.py):

1. Server-side statistics query (count and sum of `Shape__Area`) grouped by the five fields above, paged; cache and hash the result.
2. Treatments: single-family homes allowed where `UseResidential` is P (allowed) or C (hearing); LA and X don't allow a stand-alone home; U and blank are unknown. ADUs allowed where `DenNumAdusAllowed` ≥ 1; 0 is prohibited; blank and negative codes (-9999, -1) are unknown. Two-, three- and four-unit rules use `DenMaxPrimaryUnitsPerLot` ≥ 2, 3, 4. WAZA doesn't record whether a hearing is needed, so "allowed" means allowed by the zone's rules.
3. County: the layer keeps only the first word of two-word county names ("Grays", "Pend", "San", "Walla"); each is matched to the one Washington county starting with that word (the script stops if that is ambiguous).
4. Area: `Shape__Area` is in Web Mercator square meters. Shares within a county don't depend on the projection; acre totals are scaled by cos²(47.3°), Washington's central latitude, and are approximate.
5. Coverage: a jurisdiction is covered if it has zones. Its population is the Census vintage 2024 population of the place within each county (SUMLEV 157); unincorporated county jurisdictions use the county's "Balance of" row.
6. Weight by area per county and for the state (`summarize` in `zoning_atlas.py`).

Outputs (committed; aggregates only): [`data/derived/wa_zoning_state.csv`](../../data/derived/wa_zoning_state.csv), [`wa_zoning_counties.csv`](../../data/derived/wa_zoning_counties.csv). In these files `districts` counts aggregated groups, not districts.

Statewide: ADUs allowed on 84.8% of single-family land; two or more primary units per lot on 31.9%.

## Known limitations

- **No license.** See above.
- No by-right versus hearing distinction.
- Units per lot is filled in for only about 44% of residential zones by count; blanks count as "not allowed" in the duplex share, so it is a lower bound.
- Rural and resource land dominates area weights; shares are by land area, not by parcel or housing unit.
- "Prototype" layer: Commerce may revise it at any time; the checksum changes when it does.
