# Vermont Zoning Atlas

| Field | Value |
| --- | --- |
| **Name** | Vermont Zoning Atlas, `data/Vermont_Statewide.geojson` |
| **Source URL** | https://github.com/VERSO-UVM/Vermont-Zoning-Atlas, pinned at commit `9ea3076cca46c7632115b50d050303e2677b62dc` (raw file: `https://raw.githubusercontent.com/VERSO-UVM/Vermont-Zoning-Atlas/9ea3076cca46c7632115b50d050303e2677b62dc/data/Vermont_Statewide.geojson`) |
| **Publisher** | Vermont Zoning Atlas team, Vermont Open Source Research Office (VERSO), University of Vermont |
| **Access method** | Raw GitHub download, fetched by [`scripts/fetch_zoning_atlas_vt.py`](../../scripts/fetch_zoning_atlas_vt.py) with the SHA-256 pinned. **Never downloaded from zoningatlas.org.** |
| **Version / vintage used** | Repository state of 2026-10-29. Bylaws were read in 2023-24. |
| **Access date** | 2026-12-10. SHA-256 `27fc8caf660085fb43d0c9a9e6b5fb76ed574c3a82f82ff9615ba476f954a385` |
| **License / terms** | **MIT** ("Copyright (c) 2023 Yoshi Bird, Kendall Fortney and the University of Vermont"), the repository's [`LICENSE`](https://github.com/VERSO-UVM/Vermont-Zoning-Atlas/blob/main/LICENSE). The repo has no separate data license, so the repo-wide MIT grant is the license for the file. |
| **Geography & time coverage** | 200 of 256 Census county subdivisions, with 89.8% of the state's 2024 population, in all 14 counties. Rules as of 2023-24. |
| **Size** | 77 MB GeoJSON, 1,760 districts, 113 fields |
| **Used for (scenarios)** | ADUs and missing middle (an input to the scenario engine); parking (descriptive tables) |

## Description

One polygon per zoning district, coded with National Zoning Atlas methods and renamed in 2026 to match the Vermont Zoning GIS Data Standard. Treatment fields are `UT1`-`UT5` (1 to 5+ units; the atlas collected 4+ as one category) and `ADUDP` (ADUs). Codes, from the [atlas documentation](https://verso-uvm.github.io/Vermont-Zoning-Atlas/data.html):

| Code | Meaning | Our value |
| --- | --- | --- |
| `AP` | Administrative permit | allowed |
| `SP` | Site plan (not used in this version) | allowed |
| `Allowed/Conditional` | "Allowed without a public hearing": administrative permit or site plan review | allowed |
| `CU` | Conditional use (converted from "Public Hearing") | hearing |
| `PR` | Prohibited | prohibited |
| `Not Mentioned` | The bylaw doesn't address the use | nomention |

## Variables for the five scenarios

| Scenario | Fields | Missing |
| --- | --- | --- |
| ADUs | `ADUDP`; `ADU_Owner_Occupancy_Required`, `ADU_Max_Size_in_sq_ft`, `ADU_Min_Parking_Spaces` and others | Size and parking are blank for roughly 40% of residential districts |
| Missing middle | `UT2`-`UT5`, `MIN_LOT_*`, `MAX_DEN_*`, heights, setbacks, coverage | 5+ units separately from 4+; parcels |
| TOD | `F3F_`/`F4F_Proximity_to_Public_Transit_Required` (6 districts) | Stop locations |
| Parking | `F1F_Min_Parking_Spaces`, `F2F_`-`F4F_Min_Parking_Spaces_per_*` | 26% of single-family land has no 1-family minimum recorded |
| Fees | None | All |

## Cleaning & transformation steps

In [`scripts/fetch_zoning_atlas_vt.py`](../../scripts/fetch_zoning_atlas_vt.py) and [`scripts/zoning_atlas.py`](../../scripts/zoning_atlas.py), tested in [`scripts/tests/test_zoning_atlas.py`](../../scripts/tests/test_zoning_atlas.py):

1. Download at the pinned commit and stop if the SHA-256 differs.
2. Map treatment codes as in the table above.
3. Leave out overlays (`OVER` = Yes or `District_Type` = Overlay) and rows with no single-family treatment, which are unflagged overlays or empty rows.
4. Leave out two entries that repeat land another entry maps in full: `Morristown_Morrisville` (a copy of Morristown) and `Sandgate F2`.
5. Match each jurisdiction to its Census town by county and name ("RutlandCity" → "Rutland city"). Villages count toward the town they lie in. The file's own `GEOID` isn't used, because Rutland, Barre, St. Albans and Newport cities carry the neighboring town's code. The script stops if a name is ambiguous or unmatched.
6. Compute acres from the geometry (cylindrical equal-area projection); the file has no acres field.
7. Stop if any town's mapped area exceeds 1.5 times its Census land area, which would mean duplicate districts. The highest is St. Albans city, at 1.29.
8. Weight by area, by county and for the state. Coverage is the population and land of towns with at least one usable district.

Outputs (committed; aggregates only): [`data/derived/vt_zoning_state.csv`](../../data/derived/vt_zoning_state.csv), [`vt_zoning_counties.csv`](../../data/derived/vt_zoning_counties.csv), [`vt_zoning_towns.csv`](../../data/derived/vt_zoning_towns.csv).

## How the scenario model uses this

`agents/src/zoning.rs` reads the county table (`data/derived/vt_zoning_counties.csv`) into the ADU and missing-middle scenarios. Per county, the already-allowed share is `pop_share_in_atlas` × `adu_allowed_of_sf` (ADUs) or × `f2_allowed_of_sf` (missing middle), and the county's base is cut by that share × (1 − residual), with the residual at 0% / 25% / 50%. See [MODEL.md](../../MODEL.md), "Step 1b".

## Known limitations

- **Not every town.** 56 towns have no usable districts. Some probably have no zoning at all, but the file doesn't say which. The largest are Rutland town, Cambridge, Williamstown, Hartland and Johnson. The model treats them as not already allowing anything, the old assumption.
- **State law goes further than these bylaws.** [Act 47 of 2023](https://legislature.vermont.gov/Documents/2024/Docs/ACTS/ACT047/ACT047%20Act%20Summary.pdf) requires towns to allow duplexes wherever single-family homes are allowed, but the atlas shows them by right on 67% of single-family land. The missing-middle estimate is therefore probably still too high.
- **Community-built.** Students and volunteers coded the bylaws, and the publisher says some entries are already out of date.
- **Partly mapped towns.** Ripton, Goshen, Buels gore and Rupert have under half their land mapped.
- Area shares, not parcels.
