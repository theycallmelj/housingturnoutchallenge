# Zoning atlas sources by state: licenses

Every source of state zoning-atlas data that the team considered, with the license we could find and whether the submission may use it. Checked 2026-12-02; Vermont, Washington, the Massachusetts 3A atlas and the live New Hampshire layers added 2026-12-10. The Challenge Team's 2026-11-24 guidance applies to every row. If a source states no license or terms, record that, never pull from zoningatlas.org, and make sure no restriction lands on people who adopt the tool. Where a state team publishes its data directly under a license, prefer that copy.

**How each license was checked.** For GitHub repos: the `LICENSE` file and GitHub's detected SPDX id (`gh api repos/<repo>`). For websites: the page text, read for license, terms-of-use or copyright language. For the Mercatus zips: the zip contents, which contain no license files. The Hawaii and Montana Mercatus files were compared with the licensed repo copies by git blob hash (`git hash-object`).

## Summary

| State | Best source | License | Use it? | Coverage |
| --- | --- | --- | --- | --- |
| Hawaii | [CodeWithAloha/Hawaii-Zoning-Atlas](https://github.com/CodeWithAloha/Hawaii-Zoning-Atlas) `data/final.geojson` | **MIT** | **In use** ([zoning-atlas-hi.md](zoning-atlas-hi.md)) | Statewide: all 4 counties (Hawaii, Honolulu, Kauai, Maui), 262 districts |
| Montana | [National-Zoning-Atlas/MontanaAtlas](https://github.com/National-Zoning-Atlas/MontanaAtlas) `web-map/data/final.geojson`, `Zoning Atlas Montana.xlsx` | **MIT** | **In use, with a note** (see Montana below; [zoning-atlas-mt.md](zoning-atlas-mt.md)) | **Not statewide:** 62 jurisdictions (major cities, some unincorporated county areas, special districts), 535 districts |
| Vermont | [VERSO-UVM/Vermont-Zoning-Atlas](https://github.com/VERSO-UVM/Vermont-Zoning-Atlas) `data/Vermont_Statewide.geojson` | **MIT** | **In use** ([zoning-atlas-vt.md](zoning-atlas-vt.md)) | 200 of 256 towns, 90% of population |
| Washington | [Washington State Zoning Atlas](https://www.arcgis.com/home/item.html?id=743c0f2e1c1b4a438452c4d40ff53d74) (Department of Commerce) | **No license stated**; terms of use with disclaimers and an indemnity | Not yet. Ask Commerce for written reuse terms first. | 278 of 320 jurisdictions have zones, 99.3% of population |
| New Hampshire | [Saint Anselm College NH Zoning Atlas](https://www.anselm.edu/about/offices-centers-institutes/centers-institutes/center-ethics-society/nh-zoning-atlas/nhza-datasets-and-resources) (newer, frozen 2025-06-01) or the Mercatus 2023 zip | **No license stated.** The site has "Terms of Use": "informational only", a liability disclaimer, "© Saint Anselm College" | Only by team decision under the Challenge Team's conditions, as for MA. Ask zoningatlas@anselm.edu for terms first. | 264 jurisdictions in all 10 counties, 1,724 districts (2023 file) |
| Massachusetts | Mercatus 2023 zip (Suffolk Law team) | **No license or terms of use stated** | **In use by team decision**, aggregates only ([zoning-atlas-ma.md](zoning-atlas-ma.md)) | 245 of 351 towns, 74% of population; no Boston |

## Every source checked

| Source | What it holds | License found | Evidence | Verdict |
| --- | --- | --- | --- | --- |
| [CodeWithAloha/Hawaii-Zoning-Atlas](https://github.com/CodeWithAloha/Hawaii-Zoning-Atlas) @ `31b1d21` | Hawaii atlas: `data/final.geojson`, source county zoning GIS in `data-pipeline/gis/` | MIT ("Copyright (c) 2022 Hawaii Zoning Atlas") | `LICENSE` at repo root; GitHub SPDX `MIT`. `data/final.geojson` (git blob `aee7861`, last changed 2024-03-14 in `eb55a80`) is **byte-identical** to `HI_Zoning_Atlas_2023.geojson` in the Mercatus zip | Usable. MIT is OSI-approved and permissive. The repo has no separate data license, so the repo-wide MIT grant is the license for the file. |
| [National-Zoning-Atlas/MontanaAtlas](https://github.com/National-Zoning-Atlas/MontanaAtlas) @ `f1bc68b` | Montana atlas: `web-map/data/final.geojson`, `Zoning Atlas Montana.xlsx` | MIT ("Copyright (c) 2022 National Zoning Atlas") | `LICENSE` at repo root and in `web-map/`; GitHub SPDX `MIT`. `final.geojson` (blob `da35616`) and the xlsx (blob `c4c18e2`) are **byte-identical** to the two files in the Mercatus MT zip | Usable, **but flag to the team.** The repo belongs to the National Zoning Atlas, whose *website* terms forbid downloading. This MIT grant covers the GitHub repo, a separate channel, and fetching from github.com is not pulling from zoningatlas.org. Worth one line in the disclosure. |
| [mtfreepress/montana-atlas](https://github.com/mtfreepress/montana-atlas) | Montana Free Press map pipeline: roads, waterways, precincts, legislative districts | **None** (no `LICENSE`; GitHub reports no license) | No zoning files in the repo tree | **Not a zoning source.** This is the Montana link the team was first given. Use the MontanaAtlas repo above instead. |
| [MercatusUrbanity/ZoningAtlas](https://github.com/MercatusUrbanity/ZoningAtlas) | `MT_zoning.geojson`, `Central_TN_zoning.geojson` | **None** | No `LICENSE`; GitHub reports no license | Don't use. The MontanaAtlas repo has the same Montana data under MIT. |
| [Mercatus page](https://mercatus.org/economic-insights/features/state-and-regional-zoning-atlas-datasets) zips (HI, MT, NH 2023; MA 2023) | Same data as the state teams' files | **None stated** | No license text on the page; no license files in any zip | HI and MT: use the licensed GitHub copies instead. MA: in use by team decision. NH: see Saint Anselm. |
| [Saint Anselm NH Zoning Atlas](https://www.anselm.edu/about/offices-centers-institutes/centers-institutes/center-ethics-society/nh-zoning-atlas/nhza-datasets-and-resources) | NH districts (ArcGIS), attribute CSV and sheets (Google Drive); 2022 and 2025 vintages | **None stated** | "Terms of Use" section: data "should be considered as informational only"; the team "shall assume no liability…"; footer "© Saint Anselm College". No CC/OSI license, no DOI | Not open-licensed. The disclaimer restricts reliance, not reuse, but reuse isn't granted. Email zoningatlas@anselm.edu for written terms. |
| [MAPC Zoning Atlas](https://zoningatlas.mapc.org/) (Greater Boston) | 101 municipalities, **including Boston**, Cambridge, Somerville | **None found** | The site's "Where can I download the data?" and "Disclaimer" sections came back empty in our fetch. Exports are SharePoint links. The [MAPC/zoning-atlas](https://github.com/MAPC/zoning-atlas) repo is website code only (0BSD Gatsby template plus a CDDL-1.0 text file), with no data | Not usable as is. **Worth asking MAPC**, since it fills the Boston gap in the MA file. |
| [zoningatlas.org](https://www.zoningatlas.org) (National Zoning Atlas website) | All atlases, live | Website terms prohibit downloading, reproducing or scraping without written permission (Challenge Team, 2026-11-24) | The site returns HTTP 403 to automated requests; no data has ever been downloaded from it | **Never pull from it.** |

## Checked 2026-12-10, not in use

Figures come from the publishers' live ArcGIS services. No data from these sources is committed.

| Source | What it holds | Coverage | License found | Verdict |
| --- | --- | --- | --- | --- |
| [Washington State Zoning Atlas](https://www.arcgis.com/home/item.html?id=743c0f2e1c1b4a438452c4d40ff53d74) | Number of ADUs allowed, ADU owner-occupancy, units per lot (44% of residential zones filled in), density, parking (43% for single-unit, 55% for apartments) | 278 of 320 jurisdictions; the other 42 are small rural places with 0.7% of population | None. Terms of use disclaim accuracy, require holding Commerce harmless and can change at any time | Ask Commerce. Near-statewide and official. |
| [New Hampshire atlas, 2025 layers](https://www.arcgis.com/home/item.html?id=2c222435fb544f4b982be2e7f9aed3d2) | Treatment of 1 to 5+ units and ADUs (100% filled in), ADU limits, parking | Statewide: 269 jurisdictions, 20 without zoning; frozen 2025-06-01 | None ("informational only") | Ask Saint Anselm. The most complete of these. |
| [MBTA Communities (3A) District Atlas](https://www.arcgis.com/home/item.html?id=8ba86e99e59d4f20a75e3860e46a8ed8) (MassGIS) | Density, parking, height and unit capacity for 3A multifamily districts; half-mile station areas | 494 districts in 159 of 351 towns; no Boston; no ADU data | "Data are public"; no formal license | Ask MassGIS. Supplements the MA atlas for TOD. **Its parcel layer has an owner-name field: never download that field (PII).** |
| [WSDOT transit stops](https://data.wsdot.wa.gov/arcgis/rest/services/Shared/TransitData/MapServer/2) | 21,980 stops with service-frequency levels 1-6 | Washington, 2024-08-15 | None; liability disclaimer only | Ask WSDOT. The only stop layer found with frequency. |

## Open asks

1. **Saint Anselm** (zoningatlas@anselm.edu): written reuse terms for the NH atlas data, ideally CC BY 4.0 or CC0.
2. **Suffolk Law team / Mercatus**: written reuse terms for the MA file (already asked of Suffolk), and whether a newer statewide extract exists (the live atlas reports over 5,500 districts; the 2023 file has 2,291).
3. **MAPC**: license for the Greater Boston atlas export (covers Boston).
4. **Washington Commerce, WSDOT and MassGIS**: written reuse terms for the sources above.
5. **BTS or the organizers**: confirm the National Transit Map license (CC BY 3.0 on the BTS item, "Public Domain" in its agency table).
6. **Team**: confirm that the GitHub MIT grant from the National Zoning Atlas org is acceptable for Montana (see the Montana row).
