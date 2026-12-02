# Massachusetts Zoning Atlas (2023)

> **License status: no license or terms of use stated.** Used by team decision, with the disclosure the Challenge Team requires.
>
> The Challenge Team (email to the team captain, 2026-11-24) said the Official Rules neither prohibit nor clear the Mercatus datasets, and that each team decides. If a team uses them, three conditions apply. Here is how we meet each one:
>
> 1. **Disclose the license status.** It is recorded here, in [`research/data/README.md`](README.md), in the ontology (`mercatus_zoning_atlas_ma`, status `no_terms_disclosed`) and in the root [`README.md`](../../README.md#license), as "no license or terms of use stated", with source URL, vintage and access date (table below).
> 2. **Keep the National Zoning Atlas separate.** zoningatlas.org's terms prohibit downloading, reproducing or scraping without written permission. Nothing in this repository downloads from zoningatlas.org. [`scripts/fetch_zoning_atlas_ma.py`](../../scripts/fetch_zoning_atlas_ma.py) fetches only the Mercatus-hosted file on mercatus.org. The National Zoning Atlas itself stays removed (see [README](README.md#removed-sources-and-open-gaps)).
> 3. **Account for downstream users.** With no stated terms, adopters, including commercial users, can't be assured of reuse rights. So the dataset is separable. The raw file and the district-level table are never committed (the script fetches them). Only the area-weighted aggregates are committed (`data/derived/ma_zoning_*.csv`). The baseline model and back-test don't read them. The scenario engine reads `ma_zoning_counties.csv` only through the default cargo feature `ma-zoning-atlas` (ADU and missing-middle headroom for Massachusetts). An adopter who wants only clearly licensed data builds with `--no-default-features`, can then delete those three files and the script, and gets the no-atlas Massachusetts estimates; nothing else changes.
>
> The Challenge Team strongly recommended getting written confirmation of reuse terms. The team asked the Suffolk project lead on or before 2026-12-01, and a request to Mercatus is still to send. Update this banner when either replies. If either refuses reuse, delete the committed aggregates.

| Field | Value |
| --- | --- |
| **Name** | Massachusetts Zoning Atlas 2023 (`MA_Zoning_Atlas_2023.geojson`) |
| **Source URL** | https://www.mercatus.org/sites/default/files/2025-09/ma_zoning_atlas_2023_1.zip (linked as https://bit.ly/4mEoNH9 from https://mercatus.org/economic-insights/features/state-and-regional-zoning-atlas-datasets). Project page: https://www.suffolk.edu/news-features/news/2025/07/16/16/54/zoning-atlas-event |
| **Publisher** | Suffolk University Law School team (National Zoning Atlas methodology), compiled and hosted by the Mercatus Center, George Mason University |
| **Access method** | Bulk download (zip containing one GeoJSON), fetched by [`scripts/fetch_zoning_atlas_ma.py`](../../scripts/fetch_zoning_atlas_ma.py), with the SHA-256 pinned in the script |
| **Version / vintage used** | 2023 file (district `effectivedate` is 2023 for 2,289 districts and 2024 for 2); zip member dated 2024-09-24; Mercatus upload folder 2025-09 |
| **Access date** | 2026-12-02. SHA-256 of the zip: `d70bac9d5e7a79d55746407347f20b2f1858c89cac831e842b958bcd4255caed` |
| **License / terms** | **No license or terms of use stated** (checked 2026-12-02 on the Mercatus page and in the zip). See the banner above. |
| **Geography & time coverage** | 245 of 351 Massachusetts towns, as zoning-district polygons, with rules as of 2023 |
| **Size** | 174 MB zip, 636 MB GeoJSON, 2,291 districts, 215 properties each |
| **Used for (scenarios)** | Massachusetts status-quo zoning for ADU, missing middle and parking (descriptive tables; not yet an input to the scenario engine). Partly TOD. Not fees. |

Field definitions: Mercatus [NZA Data Dictionary](https://www.mercatus.org/sites/default/files/2024-09/zoning_atlas_data_dictionary_1.pdf) (Kahn, 2024-08-12). Massachusetts uses its text encodings (`allowed` / `hearing` / `prohibited` / `nomention`; `type` R residential, M mixed, X nonresidential).

## Description

One polygon per base zoning district, for each town the atlas covers. For each housing type (1-, 2-, 3- and 4+-family; ADU; affordable; planned residential), the atlas records whether that type is allowed by right, needs a public hearing (special permit), or is prohibited, along with its lot, density, height, setback and parking rules. The `acres` field gives the district's area. The 2023 file has no overlay districts.

## Variables for the five scenarios

| Scenario | Fields in this file | What's missing |
| --- | --- | --- |
| **1. ADUs** | `accessory_treatment`; `accessory_owner_required`, `_family_required`, `_elderly_only`, `_renter_prohibited`, `_primarystructure_only`; `accessory_maxsqft`, `_maxpercent`, `_maxbedrooms`, `_minlotacres`, `_minparking` | **Out of date for the 2025 status quo.** The 2024 Affordable Homes Act (Acts of 2024, ch. 150) made ADUs of up to 900 sq ft allowed by right on single-family lots statewide from 2025-02-02. It also barred owner-occupancy requirements and capped parking at one space, with none required near transit. The 2023 atlas predates this, so it describes the *pre-reform* baseline. |
| **2. Missing middle** | `family2_treatment`, `family3_treatment`, `family4_treatment`; per type: `_minlotacres` (acres per unit), `_maxunitsperacre`, `_maxheightft`, `_maxstories`, `_floorarearatio`, `_maxlotcoverage_*`, setbacks; `family1_minlotacres` | Parcels and existing buildings: the atlas says what's allowed, not how many lots qualify. Numeric fields are often free text (for example, 19% of single-family land has an unparsed minimum lot size). |
| **3. TOD** | `family3_transit_required`, `family4_transit_required`, `affordable_transit_required` (transit *required* for the use; rarely set) | **No stop locations or station buffers**, and no MBTA Communities (Section 3A) overlay districts. Those were mostly adopted in 2024-25, after this file. A TOD analysis needs station locations from a source that passes the license rule (an open gap in the README). |
| **4. Parking** | `family1_minparking`; `family2/3/4_minparking_1br` and `_2br` (spaces per unit); `accessory_minparking`; `affordable_minparking_*` | 39% of land that allows 4+ units has an unparsed parking rule (for example, "1 per 300 sf" or "see table"). Non-residential parking is not covered. |
| **5. Fees** | None | The atlas has no impact-fee or permit-fee data. Massachusetts towns generally can't levy impact fees, so fee costs come from water/sewer connection charges and permit fees. These need another source. |

Common to all scenarios: `jurisdiction`, `county`, `type`, `acres`, `extinct`, `overlay`, `affordable_district`, `elderly_district`, `effectivedate`.

## Cleaning & transformation steps

All in [`scripts/fetch_zoning_atlas_ma.py`](../../scripts/fetch_zoning_atlas_ma.py), tested in [`scripts/tests/test_zoning_atlas.py`](../../scripts/tests/test_zoning_atlas.py):

1. Download the zip and stop if its SHA-256 differs from the pinned value.
2. Stream the GeoJSON one feature at a time and keep the `properties` (geometry is not used yet).
3. Keep the policy fields listed above. A numeric field is parsed only when it is a plain number ("2", "0.5", "1,000"). Free text such as "see 5.2" or "1 per 3,000 sf" becomes blank and is counted as *unparsed*, not guessed.
4. Drop extinct districts (16) and overlays (none in this file) from all area totals.
5. Join atlas `jurisdiction` to Census county subdivisions by name: lower-case, strip "town"/"city"/"Town city" and "(town)". The script stops if any atlas town fails to match. All 245 match.
6. Town coverage: compare the sum of district `acres` with Census Gazetteer 2024 land area (`ALAND`). Flag a town as `partial_map` when the ratio is below 0.4. The median ratio is 0.72, plausibly because roads, water and unzoned public land are left out.
7. Weight by area, by county and for the state: shares of all zoned acres, and shares of land where single-family homes may be built ("sf" acres, the land an ADU or lot-level missing-middle reform would touch). County and state rows also give the share of towns, population and land that the atlas covers.

Outputs:

- Committed: [`data/derived/ma_zoning_state.csv`](../../data/derived/ma_zoning_state.csv), [`ma_zoning_counties.csv`](../../data/derived/ma_zoning_counties.csv), [`ma_zoning_towns.csv`](../../data/derived/ma_zoning_towns.csv). These are area-weighted shares and coverage only. CI rebuilds them and fails on any difference.
- Not committed: `research/data/raw/zoning_atlas_ma/derived/districts.csv` (one row per district, a near-copy of the source; rebuild it with the script).

## How the scenario model uses this

`agents/src/zoning.rs` reads the county table (`data/derived/ma_zoning_counties.csv`) into the ADU and missing-middle scenarios. Per county, the already-allowed share is `pop_share_in_atlas` × `adu_allowed_of_sf` (ADUs) or × `f2_allowed_of_sf` (missing middle), and the county's base is cut by that share × (1 − residual), with the residual at 0% / 25% / 50%. See [MODEL.md](../../MODEL.md), "Step 1b". Because the file predates the 2025 statewide ADU law, the model understates how much of Massachusetts already allows ADUs today.

## Known limitations

- **Not statewide.** 245 of 351 towns: 74% of 2024 population and 65% of land. **Boston, Springfield and Nantucket are missing**, as is most of Hampden, Hampshire, Franklin, Berkshire and Dukes counties and half of Worcester. Barnstable, Berkshire, Dukes, Franklin, Hampden, Hampshire and Suffolk counties are under 52% covered by population. Statewide shares here describe the covered towns only. Don't read them as Massachusetts. The live atlas (launched July 2025, "over 5,500 districts") appears to be more complete than this 2,291-district file. A newer extract would close most of the gap.
- **Partly mapped towns.** Leyden (0 acres), Cheshire (0.5%), Provincetown, Truro, Wellfleet, Washington and New Salem have mapped area under 40% of their land. On the Outer Cape, the National Seashore (federal, unzoned) explains part of it.
- **Out of date.** The rules are as of 2023. The statewide ADU law (2025) and MBTA Communities districts (2024-25) are not reflected.
- **Area, not parcels.** Shares are of zoned acres, not of lots, homes or developable land. A large rural district outweighs a dense small one. Combine with parcel data (MassGIS, if it passes the license rule) before estimating units.
- `acres` is the publisher's value; we have not recomputed it from the geometry.
- Rules with conditions ("allowed" can mean "allowed under certain conditions") are simplified by the atlas methodology itself.
