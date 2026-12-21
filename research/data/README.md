# Data sources

One provenance file per candidate data source. Raw data is **not committed**: it goes in `research/data/raw/` (gitignored) and must be fetched by a committed script. See [`../../AGENTS.md`](../../AGENTS.md) §2.

**License rule:** only sources that are **public domain / U.S. government works** or under an **explicit, unrestricted open license** are listed. Restricted-access, share-alike (ODbL), noncommercial, and unclear-license sources were removed to satisfy Official Rules §7.b.ii, §7.b.iii, §10.4, and §10.5.

When a source is actually used, fill in its **version/vintage**, **access date**, and **cleaning steps**. For a new source, copy [`_TEMPLATE.md`](_TEMPLATE.md).

| Source | File | Main use | License | Flag |
| --- | --- | --- | --- | --- |
| Census Building Permits Survey | [census-building-permits-survey.md](census-building-permits-survey.md) | **Baseline production (core)** | Public domain | **In use** (county files 2010-2025 by building type for the baseline model; 2021-2025 reconciled to state totals); ADUs reported inconsistently; no tract detail |
| Census Population Estimates (state and county totals) | [census-population-estimates.md](census-population-estimates.md) | Per-capita scaling, state profile, baseline model (population, net migration) | Public domain | **In use** (vintages 2020 and 2025 joined at 2020) |
| Census PEP Housing Unit Estimates | [census-housing-unit-estimates.md](census-housing-unit-estimates.md) | Baseline stock | Public domain | Built from permits, so not independent |
| Census Survey of Construction | [census-survey-of-construction.md](census-survey-of-construction.md) | Permit→start→completion curves | Public domain | **In use** (starts rates 2015-2026, completion-time tables 2015-2025); region-level only |
| American Community Survey | [acs.md](acs.md) | Housing characteristics, eligible single-family stock, vacancy | Public domain | **In use** (2020-2024 5-year B25024 by county, for county weights); margins of error |
| Census TIGER/Line | [census-tiger-line.md](census-tiger-line.md) | Geography and joins | Public domain | |
| BLS construction (QCEW/CES/PPI) | [bls-construction.md](bls-construction.md) | Capacity and costs | Public domain | PPI national only |
| FHFA House Price Index | [fhfa-hpi.md](fhfa-hpi.md) | Market strength: baseline model predictor | Public domain | **In use** (annual county change 2010-2025); developmental index, gaps imputed |
| U.S. Treasury yield curve | [treasury-yield-curve.md](treasury-yield-curve.md) | Financing conditions: baseline model predictor | Public domain | **In use** (10-year, annual averages 2010-2025); national only |
| National Transit Database | [national-transit-database.md](national-transit-database.md) | TOD service levels | Public domain | No stop locations |
| USGS NLCD | [nlcd.md](nlcd.md) | Developed land screening | Public domain | 30 m; large |
| NASA land cover (MODIS) | [nasa-land-cover.md](nasa-land-cover.md) | Secondary land-cover check | NASA open data, no restrictions | 500 m; free Earthdata login |
| Hawaii Zoning Atlas (CodeWithAloha GitHub) | [zoning-atlas-hi.md](zoning-atlas-hi.md) | HI status-quo zoning: ADU, missing middle | MIT | **In use** (aggregates committed: `data/derived/hi_zoning_*.csv`); statewide county-zoned land; no parking field |
| Montana Zoning Atlas (National-Zoning-Atlas/MontanaAtlas GitHub) | [zoning-atlas-mt.md](zoning-atlas-mt.md) | MT status-quo zoning: ADU, missing middle, single-family parking | MIT (NZA-owned repo; flagged for team review) | **In use** (aggregates committed: `data/derived/mt_zoning_*.csv`); **not statewide**: 62 jurisdictions, 13 of 56 counties; rules as of early 2023 |
| Vermont Zoning Atlas (VERSO-UVM GitHub) | [zoning-atlas-vt.md](zoning-atlas-vt.md) | VT status-quo zoning: ADU, missing middle, parking | MIT | **In use** (aggregates committed: `data/derived/vt_zoning_*.csv`); 200 of 256 towns, 90% of population |
| New Hampshire Zoning Atlas (Saint Anselm College, ArcGIS) | [zoning-atlas-nh.md](zoning-atlas-nh.md) | NH status-quo zoning: ADU, missing middle | **No license stated** | **max-data branch only**, by team decision 2026-12-20, behind cargo feature `nh-zoning-atlas`; all 259 towns; written terms requested |
| Washington State Zoning Atlas (WA Commerce, ArcGIS) | [zoning-atlas-wa.md](zoning-atlas-wa.md) | WA status-quo zoning: ADU, missing middle | **Terms of use only, no license** (as-is, hold harmless) | **max-data branch only**, by team decision 2026-12-20, behind cargo feature `wa-zoning-atlas`; server-side aggregates only; 99.3% of population |
| BTS National Transit Map, stops | [national-transit-map.md](national-transit-map.md) | Measured access to major transit (TOD) | CC BY 3.0 US on the BTS item; agency table "Public Domain" (attribution required) | **max-data branch only**, behind cargo feature `transit-stops`; rail, light rail and ferry stops; written confirmation requested |
| Census 2020 centers of population (block groups) | [census-centers-of-population.md](census-centers-of-population.md) | Where residents live, for transit access | Public domain | **In use** on the max-data branch (with the transit stops) |
| Massachusetts Zoning Atlas 2023 (Suffolk Law team, Mercatus compilation) | [zoning-atlas-ma.md](zoning-atlas-ma.md) | MA status-quo zoning: ADU, missing middle, parking | **No license or terms of use stated** | **In use by team decision** under the Challenge Team's 2026-11-24 conditions (disclosed, fetched only from mercatus.org, separable). Only aggregates committed. 245 of 351 towns; rules as of 2023. Written terms requested. |
| State/local open data portals | [state-local-open-data.md](state-local-open-data.md) | Parcels, zoning, fees | **Per portal; must pass the license rule** | PII in owner fields |

Sources marked "Not yet accessed" have been described from publisher documentation only. Verify their details when they are first downloaded.

**Zoning atlases by state:** licenses for every Hawaii, Montana, Vermont, New Hampshire, Washington and Massachusetts source we checked, and which copy to use, are in [zoning-atlas-sources.md](zoning-atlas-sources.md). The Hawaii, Montana and Vermont atlases are used from their MIT-licensed GitHub copies. New Hampshire, like Massachusetts, states no license.

## Removed sources and open gaps

These sources were evaluated and **removed** on 2026-10-28. Don't add them back without written clarification from the organizers or the publisher.

| Source | Reason removed | Gap it leaves / candidate replacement |
| --- | --- | --- |
| HUD USPS Vacancy data | **Restricted access** (governmental entities and registered non-profits only) | Vacancy: use ACS B25004 |
| Microsoft US Building Footprints | **ODbL share-alike** (copyleft-style data license) | Building footprints for ADU/missing-middle feasibility. FEMA USA Structures is a candidate, but catalogs disagree on its license (public domain vs. CC BY 4.0), so confirm with FEMA (FEMA-RGO@fema.dhs.gov) first. |
| Google Open Buildings | CC BY 4.0 / ODbL, and **no US mainland coverage** | None needed |
| Wharton WRLURI | **License/terms unclear** | State regulatory stringency covariate: build our own from public statutes, or confirm terms with the authors |
| National Zoning Atlas (zoningatlas.org) | **Website terms prohibit downloading, reproducing or scraping without written permission** (Challenge Team, 2026-11-24); terms vary by state atlas | Baseline zoning rules: Massachusetts uses the Mercatus-hosted state file (above, disclosed). Elsewhere use portal data that passes the license rule, or statute text. **Never pull from zoningatlas.org.** |
| Transit stops (BTS National Transit Map / agency GTFS) | **License unclear**: data.gov records variously show public domain, "no license provided", and CC BY 3.0 inherited from agency feeds. **Rechecked 2026-12-10:** BTS's own [stops item](https://www.arcgis.com/home/item.html?id=959b4adc3ff94bc6a46f2c1d515d09aa) now states CC BY 3.0 US, and its agency table marks 1,237 of 1,239 agencies "Public Domain". Either would pass the license rule. Not in use until BTS or the organizers confirm in writing | **Stop locations for TOD buffers (needed for Scenario 3).** Options: a single agency's GTFS feed with an explicit public-domain/CC0 license, or ask the organizers whether NTAD is acceptable. |
