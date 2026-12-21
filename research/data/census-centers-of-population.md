# Census 2020 centers of population by block group

| Field | Value |
| --- | --- |
| **Name** | 2020 Census Centers of Population, block groups (`CenPop2020_Mean_BG.txt`) |
| **Source URL** | https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG.txt |
| **Publisher** | U.S. Census Bureau |
| **Access method** | Bulk download by [`scripts/fetch_transit_access.py`](../../scripts/fetch_transit_access.py); SHA-256 recorded in `research/data/raw/transit_access/CHECKSUMS.txt` |
| **Version / vintage used** | 2020 Census |
| **Access date** | 2026-12-20. SHA-256 `e4a7ebbf07a8a8d846cea9d2daeb600dea50b1ec2d7703909e40d45c013cd63a` |
| **License / terms** | U.S. government work, public domain |
| **Restrictions** | None |
| **Geography & time coverage** | Every 2020 block group in the 50 states, DC and Puerto Rico (Puerto Rico dropped) |
| **Size** | 10.6 MB CSV |
| **Used for (scenarios)** | Transit-oriented density (where residents live, for measured transit access) |

## Description

For each block group: its 2020 population and the latitude and longitude of its center of population (the average location of its residents).

## Cleaning & transformation steps

1. Read the CSV (UTF-8 with a byte-order mark); keep the 50 states and DC.
2. Use each block group's center of population as the location of all its residents, and test it against major transit stops ([national-transit-map.md](national-transit-map.md)).
3. Sum by county and state.

## Known limitations

- 2020 populations; growth since then isn't reflected.
- 2020 geography: Connecticut's eight old counties, not the planning regions the model uses since 2022, so Connecticut's counties use the statewide share.
