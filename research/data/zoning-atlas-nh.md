# New Hampshire Zoning Atlas

| Field | Value |
| --- | --- |
| **Name** | NH Zoning Atlas Full Districts (layer `Zoning_Full_State_w_Attributes`) |
| **Source URL** | ArcGIS item https://www.arcgis.com/home/item.html?id=2c222435fb544f4b982be2e7f9aed3d2; service `https://services1.arcgis.com/aguSsLS841Hp3EC4/arcgis/rest/services/NH_Zoning_Atlas_Full_Districts/FeatureServer/0` |
| **Publisher** | Center for Ethics in Society, Saint Anselm College (New Hampshire Zoning Atlas, National Zoning Atlas methodology) |
| **Access method** | ArcGIS REST query by [`scripts/fetch_zoning_atlas_nh.py`](../../scripts/fetch_zoning_atlas_nh.py): attributes only (no geometry), the 16 fields listed in the script, paged by OBJECTID. The response is cached in `research/data/raw/zoning_atlas_nh/` with its SHA-256. **Never downloaded from zoningatlas.org.** |
| **Version / vintage used** | Layer last edited 2024-03-12 (ArcGIS `editingInfo.lastEditDate` 1710267676200) |
| **Access date** | 2026-12-20. SHA-256 of the query response `732d4e58225304c58f3af9fe4f0bca5e09bd17b8aa302cd086ec3e03fee458b8` |
| **License / terms** | **No license or terms of reuse stated.** The item's only statement is an accuracy disclaimer ("Data was compiled/created by/for the Center for Ethics in Society - Saint Anselm College. While every effort has been made to ensure the data m[atches]..."; "informational only"). This fails the repository's data license rule (AGENTS.md §2). It is used **only on the `max-data` branch, by team decision of 2026-12-20**, disclosed here, behind the cargo feature `nh-zoning-atlas`. Written terms were requested from Saint Anselm (zoningatlas@anselm.edu; [zoning-atlas-sources.md](zoning-atlas-sources.md), open ask 1). Don't merge into the submission until terms arrive. |
| **Restrictions** | No redistribution of district rows: only the team's county and state aggregates are committed. No personal data in the layer. |
| **Geography & time coverage** | All 259 Census county subdivisions (100% of the 2024 population) in all 10 counties; 3,302 districts, 2,605 usable (not overlay, extinct or empty) |
| **Size** | 3,302 records (about 19 MB cached as JSON) |
| **Used for (scenarios)** | ADUs and missing middle (zoning headroom in the scenario engine) |

## Description

One record per zoning district, coded with National Zoning Atlas methods: treatment of 1-, 2-, 3-, 4- and 5+-family housing and of ADUs, minimum lot sizes, parking and more. Treatment values are `Allowed/Conditional` (allowed without a public hearing, as in Vermont), `Public Hearing` and `Prohibited`.

## Cleaning & transformation steps

All in [`scripts/fetch_zoning_atlas_nh.py`](../../scripts/fetch_zoning_atlas_nh.py), using the shared helpers in [`scripts/zoning_atlas.py`](../../scripts/zoning_atlas.py):

1. Query the layer's attributes (no geometry), only the fields the script lists; cache the result and record its SHA-256 and the layer's last-edit date.
2. Map treatments: `Allowed/Conditional` → allowed, `Public Hearing` → hearing, `Prohibited` → prohibited.
3. Leave out overlays (`Overlay` = Yes), extinct districts (`District_Mapped_But_Extinct` = Yes) and the 69 empty rows with no single-family treatment.
4. Match each jurisdiction to its Census town (2024 county subdivisions) by county and name. Village districts and precincts with their own zoning (Rye Beach, Seabrook Beach, North Walpole, Hopkinton Village, Haverhill Corner, Mountain Lakes, Kearsarge Lighting, Lower Bartlett Water, Little Boar's Head) count toward their town. The Pease Development Authority, which spans Portsmouth and Newington, is counted with Portsmouth. The script stops if any jurisdiction is unmatched.
5. Use the layer's `Acres` field as district area. Stop if any town's mapped area exceeds 1.5 times its Census land area.
6. Weight by area per county and for the state (`summarize` in `zoning_atlas.py`). Coverage is the population of towns with at least one usable district.

Outputs (committed; aggregates only): [`data/derived/nh_zoning_state.csv`](../../data/derived/nh_zoning_state.csv), [`nh_zoning_counties.csv`](../../data/derived/nh_zoning_counties.csv), [`nh_zoning_towns.csv`](../../data/derived/nh_zoning_towns.csv).

Statewide: ADUs allowed without a hearing on 64.2% of single-family land (a hearing is needed on most of the rest); two-family homes on 57.8%.

## Known limitations

- **No license.** See above.
- The layer was last edited in March 2024. New Hampshire's later ADU and housing laws aren't reflected.
- "Allowed/Conditional" includes conditions such as owner occupancy and size caps that the ADU benchmark doesn't impose. The zoning residual assumption (0/25/50%) covers this.
- Shares are by land area, not by parcel or by housing unit.
