# BTS National Transit Map: stops

| Field | Value |
| --- | --- |
| **Name** | National Transit Map Stops (National Transportation Atlas Database) |
| **Source URL** | ArcGIS item https://www.arcgis.com/home/item.html?id=959b4adc3ff94bc6a46f2c1d515d09aa; service `https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/NTAD_National_Transit_Map_Stops/FeatureServer/0` |
| **Publisher** | U.S. Department of Transportation, Bureau of Transportation Statistics (BTS), compiled from transit agencies' GTFS feeds |
| **Access method** | ArcGIS REST query by [`scripts/fetch_transit_access.py`](../../scripts/fetch_transit_access.py): only stops whose `stop_type_text` mentions Rail, Subway, Tram, Cable tram or Ferry, and only `OBJECTID`, `stop_lat`, `stop_lon`, `stop_type_text`. Cached in `research/data/raw/transit_access/` with its SHA-256. |
| **Version / vintage used** | Layer last edited 2026-10 (`editingInfo.lastEditDate` 1792186544387) |
| **Access date** | 2026-12-20. SHA-256 of the query response `cc00797c4381aa809305e6bcd086f7c38a3650e9c194ce9782b1aaee466c823f` |
| **License / terms** | **Creative Commons Attribution 3.0 United States (CC BY 3.0 US)**, as stated on the BTS item; the layer's agency table marks 1,237 of 1,239 agencies "Public Domain". Either passes the repository's license rule; the conflict is why it was held back. Used on the `max-data` branch behind the cargo feature `transit-stops`; written confirmation was requested ([README](README.md)). **Attribution: "Source: U.S. Department of Transportation, Bureau of Transportation Statistics, National Transit Map."** |
| **Restrictions** | Attribution (CC BY 3.0 US). No personal data. |
| **Geography & time coverage** | All U.S. transit agencies that publish GTFS to BTS; 673,251 stops, of which 12,828 are rail, subway or metro, light rail, streetcar or cable car, or ferry |
| **Size** | 12,828 records read |
| **Used for (scenarios)** | Transit-oriented density (measured access replaces the placeholder share of permits near transit) |

## Cleaning & transformation steps

In [`scripts/fetch_transit_access.py`](../../scripts/fetch_transit_access.py), with [Census centers of population](census-centers-of-population.md):

1. Query the major-stop subset (filter above); drop stops without valid coordinates (none in this pull).
2. Index stops on a 0.01-degree grid.
3. For each 2020 Census block group, mark it "near transit" if its center of population is within half a mile (804.67 m, great-circle distance) of a major stop.
4. Sum block-group population by county and state: total, near a major stop, and the share.

Outputs (committed): [`data/derived/transit_access_counties.csv`](../../data/derived/transit_access_counties.csv), [`transit_access_states.csv`](../../data/derived/transit_access_states.csv). The model reads them in [`agents/src/transit.rs`](../../agents/src/transit.rs).

U.S. share of residents within half a mile of a major stop: 6.2% (DC 53.9%, New York 36.9%, Massachusetts 17.8%; 0% in states with no local rail or ferry service).

## Known limitations

- **No service frequency** in the map, so frequent bus and bus rapid transit can't be separated from infrequent bus and aren't counted. Places served mainly by frequent bus get no transit-oriented density effect.
- **Amtrak isn't in it** (BTS publishes Amtrak stations separately), so Amtrak-only towns count as having no major stop.
- A block group's center of population stands in for all its residents; a half-mile buffer around a stop doesn't follow walking routes.
- It measures residents near transit, not where new permits are issued. The model's permits-to-residents ratio (0.75 / 1.0 / 1.5) bridges the two.
- Agencies that don't publish GTFS to BTS are missing.
