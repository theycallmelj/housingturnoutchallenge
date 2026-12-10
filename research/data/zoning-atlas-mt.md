# Montana Zoning Atlas

| Field | Value |
| --- | --- |
| **Name** | Montana Zoning Atlas, `web-map/data/final.geojson` (the repo also has `Zoning Atlas Montana.xlsx`, not used) |
| **Source URL** | https://github.com/National-Zoning-Atlas/MontanaAtlas, pinned at commit `f1bc68b23b98c79237e815f1f7f0ceb0da3da0d3` (raw file: `https://raw.githubusercontent.com/National-Zoning-Atlas/MontanaAtlas/f1bc68b23b98c79237e815f1f7f0ceb0da3da0d3/web-map/data/final.geojson`) |
| **Publisher** | National Zoning Atlas and the Frontier Institute (Montana team) |
| **Access method** | Raw GitHub download, fetched by [`scripts/fetch_zoning_atlas_hi_mt.py`](../../scripts/fetch_zoning_atlas_hi_mt.py) with the SHA-256 pinned. **Never downloaded from zoningatlas.org.** |
| **Version / vintage used** | GeoJSON last changed 2023-01-14 (commit `b38022f`); xlsx 2023-05-01. Mercatus lists the same files as "Montana Zoning Atlas 2023". |
| **Access date** | 2026-12-02. SHA-256 `16fbd4024aabc89b4635cacf910d6d358f1c59ee9ffc4d3982f8301ad3b19e8d` |
| **License / terms** | **MIT** ("Copyright (c) 2022 National Zoning Atlas"), the repository's [`LICENSE`](https://github.com/National-Zoning-Atlas/MontanaAtlas/blob/main/LICENSE). It is byte-identical to the Mercatus `MT_Zoning_Atlas_2023.geojson`, which states no license; we use the MIT copy. **Team review:** the repo belongs to the National Zoning Atlas, whose *website* terms forbid downloading without permission (Challenge Team, 2026-11-24). This MIT grant covers the GitHub repository, a separate channel, and we never fetch from zoningatlas.org. |
| **Geography & time coverage** | **Not statewide.** 62 jurisdictions in 13 of 56 counties: 25 cities and towns, 8 county unincorporated areas, 29 county zoning districts (22 in Missoula County, 7 in Gallatin). The covered cities hold 43% of the state's population. |
| **Size** | 9.7 MB GeoJSON, 535 districts, 40 abbreviated fields |
| **Used for (scenarios)** | Montana status-quo zoning for ADUs, missing middle and single-family parking (descriptive tables; not yet an input to the scenario engine) |

## Description

Same abbreviated National Zoning Atlas fields as Hawaii (see [zoning-atlas-hi.md](zoning-atlas-hi.md)), plus `O` overlay, `PK` parking text, `1MH`-`4MH` maximum height in stories, `AHT` affordable treatment, `PRD` planned residential, `MHP` manufactured home parks. Treatments use `A` allowed, `AH` public hearing, `N` prohibited, `O` overlay, `IR` income-restricted only. Montana's minimum-lot letter codes are finer than Hawaii's: A none, B 0.01-0.062, C 0.062-0.125, D 0.125-0.25, E 0.25-0.5, F 0.5+ acres.

## Variables for the five scenarios

| Scenario | Fields | Missing |
| --- | --- | --- |
| ADUs | `AD`, `AOwn`, `AEld`, `ASize` | ADU size and parking values |
| Missing middle | `1F`-`4F` (with `IR`), `1MLS`-`4MLS` (buckets), `1MH`-`4MH`, `2AHO`-`4AHO` | Exact lot sizes, density; parcels |
| TOD | None | Stop locations |
| Parking | `PK` free text, e.g. "1.0 for 1-family; 2.0 for 2-family (total); …". The single-family minimum is parsed; the rest is kept as text | 33% of single-family land has no `PK` entry |
| Fees | None | All |

## Cleaning & transformation steps

In [`scripts/fetch_zoning_atlas_hi_mt.py`](../../scripts/fetch_zoning_atlas_hi_mt.py) and [`scripts/zoning_atlas.py`](../../scripts/zoning_atlas.py), tested in [`scripts/tests/test_zoning_atlas.py`](../../scripts/tests/test_zoning_atlas.py):

1. Download at the pinned commit and stop if the SHA-256 differs.
2. Map treatment codes to text. `IR` (income-restricted only, 6 districts) counts as neither allowed nor hearing. An empty ADU treatment means "not mentioned".
3. Leave out the 27 overlay districts (`O` = Yes) and the 5 rows with no district type.
4. Single-family parking: parse "<n> for 1-family" from `PK`. A blank `PK` is "not recorded" (reported as `f1_park_unparsed_of_sf`), not zero.
5. County: majority vote of district vertices against the 2024 Census county boundaries (no county field in the file). A jurisdiction's county is the one holding most of its acreage, written to [`data/derived/mt_zoning_jurisdictions.csv`](../../data/derived/mt_zoning_jurisdictions.csv).
6. Jurisdiction kind: matched to a Census incorporated place by name ("Missoula (City)", "KALISPELL" and "Butte-Silver Bow (County/City)" → "Butte-Silver Bow (balance)" handled) is a city. Names with "County … Unincorporated" are county unincorporated areas. All others are county zoning districts.
7. Weight by area, as for Hawaii. Minimum lot is reported as the share of single-family land at ≥0.5 acre (code F).
8. Coverage: mapped acres ÷ Gazetteer land; population of covered incorporated places (PEP vintage 2024 place-within-county rows) ÷ county or state population. This is a **lower bound**: residents of zoned unincorporated areas aren't counted, and `has_county_zoning` marks the counties that have them.

Outputs (committed; aggregates only): [`data/derived/mt_zoning_state.csv`](../../data/derived/mt_zoning_state.csv), [`mt_zoning_counties.csv`](../../data/derived/mt_zoning_counties.csv), [`mt_zoning_jurisdictions.csv`](../../data/derived/mt_zoning_jurisdictions.csv).

## How the scenario model uses this

`agents/src/zoning.rs` reads the county table (`data/derived/mt_zoning_counties.csv`) into the ADU and missing-middle scenarios. Per county, the already-allowed share is `pop_share_in_atlas_cities` × `adu_allowed_of_sf` (ADUs) or × `f2_allowed_of_sf` (missing middle), and the county's base is cut by that share × (1 − residual), with the residual at 0% / 25% / 50%. See [MODEL.md](../../MODEL.md), "Step 1b". Only the population of covered cities counts as covered, because county zoning districts cover an unknown share of rural residents.

## Known limitations

- **Not statewide**, as the team suspected: 13 of 56 counties and 3.5% of land. Cascade and Stillwater counties carry whole-county zoning, so 86% and 84% of their land is mapped, and they dominate statewide acreage shares. Read the county rows, not the state row, when comparing places.
- **Rules as of early 2023**, before Montana's 2023 housing laws (ADUs and duplexes in cities, among others) took effect. These figures are the pre-reform baseline.
- Parking is free text, and 33% of single-family land has none recorded.
- Minimum lot is a bucket, not a number, and the buckets differ from Hawaii's.
- Area shares, not parcels.
