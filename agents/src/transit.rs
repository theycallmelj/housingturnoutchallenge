//! Measured access to major transit, by county.
//!
//! The share of each county's residents (Census 2020 block-group centers of
//! population) within half a mile of a stop served by rail, subway or metro,
//! light rail, streetcar or cable car, or ferry, from the BTS National Transit
//! Map. Written by `scripts/fetch_transit_access.py` to
//! `data/derived/transit_access_counties.csv` and `transit_access_states.csv`.
//!
//! Behind the cargo feature `transit-stops`. The BTS item states CC BY 3.0 US
//! and its agency table "Public Domain"; written confirmation was requested.
//! Provenance: research/data/national-transit-map.md and
//! research/data/census-centers-of-population.md. Without the feature the
//! transit-oriented density scenario keeps its placeholder share.

use std::collections::HashMap;
use std::sync::OnceLock;

#[cfg(feature = "transit-stops")]
const COUNTIES: &str = include_str!("../../data/derived/transit_access_counties.csv");
#[cfg(feature = "transit-stops")]
const STATES: &str = include_str!("../../data/derived/transit_access_states.csv");
#[cfg(not(feature = "transit-stops"))]
const COUNTIES: &str = "";
#[cfg(not(feature = "transit-stops"))]
const STATES: &str = "";

/// Source line for explanations.
pub const SOURCE: &str = "BTS National Transit Map stops (rail, light rail, ferry; CC BY 3.0 US) \
     and Census 2020 block-group centers of population";

/// True when the measured data are built in.
pub fn enabled() -> bool {
    cfg!(feature = "transit-stops")
}

fn parse(csv: &str, key_cols: &[&str]) -> HashMap<String, f64> {
    let mut lines = csv.lines();
    let header: Vec<&str> = lines.next().unwrap_or_default().split(',').collect();
    let col = |n: &str| header.iter().position(|h| *h == n);
    let Some(share) = col("share_near_major_stop") else {
        return HashMap::new();
    };
    let keys: Vec<usize> = key_cols.iter().filter_map(|k| col(k)).collect();
    lines
        .filter_map(|l| {
            let f: Vec<&str> = l.split(',').collect();
            let key: String = keys
                .iter()
                .map(|&i| f.get(i).copied().unwrap_or(""))
                .collect();
            f.get(share).and_then(|v| v.parse().ok()).map(|v| (key, v))
        })
        .collect()
}

fn counties() -> &'static HashMap<String, f64> {
    static M: OnceLock<HashMap<String, f64>> = OnceLock::new();
    M.get_or_init(|| parse(COUNTIES, &["state_fips", "county_fips"]))
}

fn states() -> &'static HashMap<String, f64> {
    static M: OnceLock<HashMap<String, f64>> = OnceLock::new();
    M.get_or_init(|| parse(STATES, &["state_fips"]))
}

/// Share of the county's residents within half a mile of a major transit stop.
/// Counties without a 2020 row (Connecticut's planning regions, retired
/// records) use their state's share. None when the data aren't built in.
pub fn share(state_fips: &str, county_fips: &str) -> Option<f64> {
    if !enabled() {
        return None;
    }
    counties()
        .get(&format!("{state_fips}{county_fips}"))
        .or_else(|| states().get(state_fips))
        .copied()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    #[cfg(feature = "transit-stops")]
    fn shares_are_fractions_and_cover_every_state() {
        assert!(counties().len() > 3000);
        assert_eq!(states().len(), 51);
        for v in counties().values().chain(states().values()) {
            assert!((0.0..=1.0).contains(v), "{v}");
        }
        // transit_access_states.csv: DC is mostly within half a mile of Metro.
        assert!(share("11", "001").unwrap() > 0.5);
        // Connecticut's planning regions fall back to the state share.
        assert_eq!(share("09", "110"), states().get("09").copied());
    }

    #[test]
    #[cfg(not(feature = "transit-stops"))]
    fn nothing_without_the_feature() {
        assert!(share("11", "001").is_none());
    }
}
