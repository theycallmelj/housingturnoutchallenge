# Hawaii Zoning Atlas

| Field | Value |
| --- | --- |
| **Name** | Hawaii Zoning Atlas, `data/final.geojson` |
| **Source URL** | https://github.com/CodeWithAloha/Hawaii-Zoning-Atlas, pinned at commit `31b1d214ee85fcd67d6995cd2176473026e1dce8` (raw file: `https://raw.githubusercontent.com/CodeWithAloha/Hawaii-Zoning-Atlas/31b1d214ee85fcd67d6995cd2176473026e1dce8/data/final.geojson`) |
| **Publisher** | Hawaii Zoning Atlas team (Code with Aloha), using the National Zoning Atlas methodology |
| **Access method** | Raw GitHub download, fetched by [`scripts/fetch_zoning_atlas_hi_mt.py`](../../scripts/fetch_zoning_atlas_hi_mt.py) with the SHA-256 pinned. **Never downloaded from zoningatlas.org.** |
| **Version / vintage used** | File last changed 2024-03-14 (commit `eb55a80`). Mercatus lists the same file as "Hawaii Zoning Atlas 2023". |
| **Access date** | 2026-12-02. SHA-256 `d1b7d4d0b9d052114efff306198b3738c3b21962429d3e1619791f3605f1e255` |
| **License / terms** | **MIT** ("Copyright (c) 2022 Hawaii Zoning Atlas"), the repository's [`LICENSE`](https://github.com/CodeWithAloha/Hawaii-Zoning-Atlas/blob/main/LICENSE). The repo has no separate data license, so the repo-wide MIT grant covers this file. It is byte-identical to `HI_Zoning_Atlas_2023.geojson` in the Mercatus zip, which states no license; we use the MIT copy. |
| **Geography & time coverage** | **Statewide**: all four counties with zoning (Hawaii, Honolulu, Kauai, Maui). Kalawao County has no county zoning. |
| **Size** | 25.7 MB GeoJSON, 262 districts, 28 abbreviated fields |
| **Used for (scenarios)** | Hawaii status-quo zoning for ADUs and missing middle (descriptive tables; not yet an input to the scenario engine) |

## Description

One polygon per zoning district, with National Zoning Atlas fields in abbreviated form: `T` jurisdiction (the county), `Z` district name, `Ty` type (R/M/N), `MA` mapped acres, `1F`-`4F` treatment of 1- to 4+-family homes (`A` allowed, `Public Hearing`, `N` prohibited), `AD` ADU treatment, `AOwn` ADU owner occupancy, `1MLS`-`4MLS` minimum-lot-size letter codes (A none, B 0.1-0.46, C 0.47-0.91, D 0.92-1.83, E 1.84+ acres). See the [Mercatus data dictionary](https://www.mercatus.org/sites/default/files/2024-09/zoning_atlas_data_dictionary_1.pdf), Appendix A.

## Variables for the five scenarios

| Scenario | Fields | Missing |
| --- | --- | --- |
| ADUs | `AD`, `AOwn`, `AEld`, `ASize` | ADU size and parking values |
| Missing middle | `1F`-`4F`, `1MLS`-`4MLS` (buckets), `1MUS`-`4MUS` | Exact lot sizes and density; parcels |
| TOD | None (the repo has a rail line layer, `data/rail-transit-line.geojson`, not used) | Stop locations |
| Parking | **None**: the Hawaii file has no parking field | All parking rules |
| Fees | None | All |

## Cleaning & transformation steps

All in [`scripts/fetch_zoning_atlas_hi_mt.py`](../../scripts/fetch_zoning_atlas_hi_mt.py) and [`scripts/zoning_atlas.py`](../../scripts/zoning_atlas.py), tested in [`scripts/tests/test_zoning_atlas.py`](../../scripts/tests/test_zoning_atlas.py):

1. Download at the pinned commit and stop if the SHA-256 differs.
2. Map treatment codes to text: `A` allowed, `Public Hearing`/`AH` hearing, `N` prohibited. An empty ADU treatment means "not mentioned" (data dictionary §1g).
3. Leave out the 21 rows with no district type `Ty`. The dictionary says these are whole-jurisdiction, extinct or unmapped rows. Clamp tiny negative `MA` areas (GIS noise, about 1e-13) to 0.
4. Place each district in a Census county by majority vote of up to 60 of its vertices (point in polygon against the 2024 Census cartographic county boundaries; see [census-tiger-line.md](census-tiger-line.md)). The script stops if any jurisdiction's county disagrees with its `T` name. None do.
5. Weight by area per county and for the state, using the same shares as Massachusetts ([zoning-atlas-ma.md](zoning-atlas-ma.md)). Metrics Hawaii doesn't collect (parking, numeric minimum lot) are blank, not 0. Minimum lot is reported as the share of single-family land in the ≥0.92-acre buckets (D, E).
6. Coverage: mapped acres ÷ Census Gazetteer 2024 land area; population share of counties with zoned districts (PEP vintage 2024).

Outputs (committed; aggregates only): [`data/derived/hi_zoning_state.csv`](../../data/derived/hi_zoning_state.csv), [`hi_zoning_counties.csv`](../../data/derived/hi_zoning_counties.csv). District rows are not committed (third-party content, AGENTS.md); rebuild them with the script.

## How the scenario model uses this

`agents/src/zoning.rs` reads the county table (`data/derived/hi_zoning_counties.csv`) into the ADU and missing-middle scenarios. Per county, the already-allowed share is `pop_share_in_atlas` × `adu_allowed_of_sf` (ADUs) or × `f2_allowed_of_sf` (missing middle), and the county's base is cut by that share × (1 − residual), with the residual at 0% / 25% / 50%. See [MODEL.md](../../MODEL.md), "Step 1b".

## Known limitations

- **Mapped area is 46% of land.** Hawaii's State Land Use Commission puts much of the state (the Conservation district) outside county zoning. The status quo describes county-zoned land only.
- **Rules as recorded by the atlas (2023-24).** State ADU laws passed since then may not be reflected. Check current statute before using these figures as the baseline.
- Single-family homes are allowed on only 23% of zoned acres, because most zoned acreage is agricultural (`N` type). Shares "of sf" describe residential land better.
- Minimum lot is a bucket, not a number, and the buckets differ from Montana's.
- Area shares, not parcels.
