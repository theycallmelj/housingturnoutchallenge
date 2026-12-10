# Census TIGER/Line Shapefiles

| Field | Value |
| --- | --- |
| **Name** | TIGER/Line Shapefiles and Cartographic Boundary Files |
| **Source URL** | https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html |
| **Publisher** | U.S. Census Bureau |
| **Access method** | Bulk download (https://www2.census.gov/geo/tiger/) |
| **Version / vintage used** | TBD. Match it to the ACS vintage. |
| **Access date** | Not yet accessed |
| **License / terms** | U.S. government work, public domain |
| **Geography & time coverage** | All Census geographies (state, county, place, tract, block group, block), annual |
| **Size** | Large nationally (GBs). Download per state. |
| **Used for (scenarios)** | Joining ACS/BPS to maps, transit buffers (TOD), and rolling sub-state results up to state |

## Description

Boundary geometries for Census statistical and legal geographies, plus roads and water features.

## Cleaning & transformation steps

1. **Gazetteer, county subdivisions 2024** (`https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cousubs_national.zip`, accessed 2026-12-02, fetched by [`scripts/fetch_zoning_atlas_ma.py`](../../scripts/fetch_zoning_atlas_ma.py), checksum in `research/data/raw/zoning_atlas_ma/CHECKSUMS.txt`). Keep Massachusetts rows and convert `ALAND` (square meters) to acres (÷ 4,046.856) to compare each town's land with its mapped zoning acres (see [zoning-atlas-ma.md](zoning-atlas-ma.md)). Also used for Vermont by [`scripts/fetch_zoning_atlas_vt.py`](../../scripts/fetch_zoning_atlas_vt.py) (accessed 2026-12-10).
2. **Cartographic boundary counties, 2024, 1:500k** (`https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip`, accessed 2026-12-02, fetched by [`scripts/fetch_zoning_atlas_hi_mt.py`](../../scripts/fetch_zoning_atlas_hi_mt.py), checksum in `research/data/raw/zoning_atlas_hi_mt/CHECKSUMS.txt`). The .shp/.dbf pair is read with the standard library ([`scripts/zoning_atlas.py`](../../scripts/zoning_atlas.py)), keeping Hawaii (15) and Montana (30). Each zoning district goes to the county holding most of its sampled vertices. The 1:500k generalization can misplace a vertex near a county line, and the majority vote absorbs that.
3. **Gazetteer, counties 2024** (`https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_counties_national.zip`, same script and access date). `ALAND` (square meters) is converted to acres, giving each county's land area for the mapped-share columns.

## Known limitations

- Place boundaries are not zoning jurisdictions. Unincorporated county areas and special districts may follow different rules.
- Boundaries change annually, so use the vintage that matches the data being joined.
