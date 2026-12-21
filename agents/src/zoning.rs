//! Current zoning from the state zoning atlases, by county.
//!
//! The ADU and missing-middle benchmarks legalize something on single-family
//! land. Where a county's zoning already allows it by right, the reform
//! changes less. This module reads the county aggregates that
//! `scripts/fetch_zoning_atlas_ma.py`, `scripts/fetch_zoning_atlas_hi_mt.py` and
//! `scripts/fetch_zoning_atlas_vt.py` write to `data/derived/` and gives, per county and rule, the
//! **already-allowed share**:
//!
//! ```text
//! already = coverage x share of single-family land where the rule is allowed by right
//! ```
//!
//! `coverage` is the share of the county's population in jurisdictions the
//! atlas covers; the rest of the county keeps the old assumption (nothing
//! already allowed). Shares are by land area, as the atlases report them.
//!
//! Provenance: research/data/zoning-atlas-ma.md (no license or terms stated;
//! disclosed under the Challenge Team's 2026-11-24 conditions),
//! research/data/zoning-atlas-hi.md, research/data/zoning-atlas-mt.md and
//! research/data/zoning-atlas-vt.md (MIT). Columns: `adu_allowed_of_sf`, `f2_allowed_of_sf`, and the coverage
//! column named per state below.

use std::collections::HashMap;
use std::sync::OnceLock;

/// (state, coverage column, CSV). MA and VT report towns in the atlas; HI covers its
/// counties fully where mapped; MT's coverage counts only the population of
/// covered cities, because county zoning districts cover an unknown share of
/// rural residents (a conservative choice: less of the county counts as covered).
const SOURCES: &[(&str, &str, &str)] = &[
    // Massachusetts has no license or terms stated, so it sits behind the
    // default `ma-zoning-atlas` feature. Build with `--no-default-features`
    // (and the MA CSVs can then be deleted) to use only clearly licensed data;
    // Massachusetts then falls back to the no-atlas assumption.
    #[cfg(feature = "ma-zoning-atlas")]
    (
        "MA",
        "pop_share_in_atlas",
        include_str!("../../data/derived/ma_zoning_counties.csv"),
    ),
    (
        "HI",
        "pop_share_in_atlas",
        include_str!("../../data/derived/hi_zoning_counties.csv"),
    ),
    (
        "MT",
        "pop_share_in_atlas_cities",
        include_str!("../../data/derived/mt_zoning_counties.csv"),
    ),
    (
        "VT",
        "pop_share_in_atlas",
        include_str!("../../data/derived/vt_zoning_counties.csv"),
    ),
    // New Hampshire and Washington publish no license (NH: "informational
    // only"; WA: Commerce terms of use). Each sits behind its own feature,
    // on by default on the max-data branch; see zoning-atlas-nh.md and -wa.md.
    #[cfg(feature = "nh-zoning-atlas")]
    (
        "NH",
        "pop_share_in_atlas",
        include_str!("../../data/derived/nh_zoning_counties.csv"),
    ),
    #[cfg(feature = "wa-zoning-atlas")]
    (
        "WA",
        "pop_share_in_atlas",
        include_str!("../../data/derived/wa_zoning_counties.csv"),
    ),
];

/// Which rule a scenario's benchmark changes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Rule {
    /// ADUs allowed by right (`adu_allowed_of_sf`).
    Adu,
    /// Two-family homes allowed by right (`f2_allowed_of_sf`).
    Duplex,
}

impl Rule {
    pub fn parse(s: &str) -> Option<Rule> {
        match s {
            "adu" => Some(Rule::Adu),
            "duplex" => Some(Rule::Duplex),
            _ => None,
        }
    }

    fn column(self) -> &'static str {
        match self {
            Rule::Adu => "adu_allowed_of_sf",
            Rule::Duplex => "f2_allowed_of_sf",
        }
    }

    pub fn describe(self) -> &'static str {
        match self {
            Rule::Adu => "ADUs",
            Rule::Duplex => "duplexes",
        }
    }
}

/// One county's atlas summary.
#[derive(Debug, Clone)]
pub struct CountyZoning {
    /// Share of the county's population in covered jurisdictions (0-1).
    pub coverage: f64,
    pub adu_allowed: f64,
    pub duplex_allowed: f64,
}

impl CountyZoning {
    /// Share of the county where the rule is already allowed by right.
    pub fn already(&self, rule: Rule) -> f64 {
        let allowed = match rule {
            Rule::Adu => self.adu_allowed,
            Rule::Duplex => self.duplex_allowed,
        };
        (self.coverage * allowed).clamp(0.0, 1.0)
    }
}

/// Atlas year, for explanations.
pub fn vintage(state: &str) -> Option<&'static str> {
    match state {
        "MA" => Some("Massachusetts Zoning Atlas, 2023 rules (Mercatus compilation; no license or terms of use stated)"),
        "HI" => Some("Hawaii Zoning Atlas, 2023-24 rules (MIT)"),
        "MT" => Some("Montana Zoning Atlas, 2023 rules (MIT)"),
        "VT" => Some("Vermont Zoning Atlas, 2023-24 rules (MIT)"),
        "NH" => Some("New Hampshire Zoning Atlas, 2024 layer (Saint Anselm College; no license stated)"),
        "WA" => Some("Washington State Zoning Atlas, 2025 layer (WA Commerce; terms of use, no license)"),
        _ => None,
    }
}

fn parse(coverage_col: &str, csv: &str) -> HashMap<String, CountyZoning> {
    let mut lines = csv.lines();
    let header: Vec<&str> = lines.next().unwrap_or_default().split(',').collect();
    let col = |name: &str| header.iter().position(|h| *h == name);
    let (county, cov, adu, f2) = (
        col("county").expect("zoning CSV has county"),
        col(coverage_col).expect("zoning CSV has its coverage column"),
        col(Rule::Adu.column()).expect("zoning CSV has adu_allowed_of_sf"),
        col(Rule::Duplex.column()).expect("zoning CSV has f2_allowed_of_sf"),
    );
    let mut out = HashMap::new();
    for line in lines {
        // County names contain no commas, so a plain split is safe here.
        let f: Vec<&str> = line.split(',').collect();
        let num = |i: usize| f.get(i).and_then(|v| v.parse::<f64>().ok());
        // A county the atlas doesn't describe keeps the old assumption.
        let (Some(c), Some(a), Some(d)) = (num(cov), num(adu), num(f2)) else {
            continue;
        };
        out.insert(
            f[county].to_string(),
            CountyZoning {
                coverage: c,
                adu_allowed: a,
                duplex_allowed: d,
            },
        );
    }
    out
}

fn all() -> &'static HashMap<(String, String), CountyZoning> {
    static Z: OnceLock<HashMap<(String, String), CountyZoning>> = OnceLock::new();
    Z.get_or_init(|| {
        let mut out = HashMap::new();
        for (state, cov, csv) in SOURCES.iter().copied() {
            for (name, z) in parse(cov, csv) {
                out.insert((state.to_string(), name), z);
            }
        }
        out
    })
}

/// The atlas summary for a county, matched by state and Census county name.
pub fn county(state: &str, name: &str) -> Option<&'static CountyZoning> {
    all().get(&(state.to_string(), name.to_string()))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::state;

    #[test]
    fn every_atlas_county_matches_a_census_county() {
        for (st, name) in all().keys() {
            let s = state::find(st).unwrap();
            assert!(
                s.counties().iter().any(|c| &c.name == name),
                "{st} {name} not a Census county"
            );
        }
        // Counties with mapped single-family land in each state.
        let n = |st: &str| all().keys().filter(|k| k.0 == st).count();
        assert_eq!((n("HI"), n("MT"), n("VT")), (4, 13, 14));
        let ma = if cfg!(feature = "ma-zoning-atlas") {
            13
        } else {
            0
        };
        assert_eq!(n("MA"), ma);
        let on = |f: bool, k: usize| if f { k } else { 0 };
        assert_eq!(n("NH"), on(cfg!(feature = "nh-zoning-atlas"), 10));
        assert_eq!(n("WA"), on(cfg!(feature = "wa-zoning-atlas"), 38));
    }

    #[test]
    fn nh_and_wa_atlases_load_when_their_features_are_on() {
        // nh_zoning_counties.csv, Strafford County: every town covered, ADUs
        // allowed without a hearing on 96.66% of single-family land.
        #[cfg(feature = "nh-zoning-atlas")]
        assert!(
            (county("NH", "Strafford County").unwrap().already(Rule::Adu) - 0.9666).abs() < 1e-12
        );
        #[cfg(not(feature = "nh-zoning-atlas"))]
        assert!(county("NH", "Strafford County").is_none());
        // wa_zoning_counties.csv, King County: every resident covered, ADUs
        // allowed on 93.39% of single-family land.
        #[cfg(feature = "wa-zoning-atlas")]
        assert!((county("WA", "King County").unwrap().already(Rule::Adu) - 0.9339).abs() < 1e-12);
        #[cfg(not(feature = "wa-zoning-atlas"))]
        assert!(county("WA", "King County").is_none());
    }

    #[test]
    fn shares_are_bounded_and_match_the_csv() {
        for z in all().values() {
            for v in [z.coverage, z.adu_allowed, z.duplex_allowed] {
                assert!((0.0..=1.0).contains(&v), "{v}");
            }
        }
        // hi_zoning_counties.csv, Honolulu County: fully covered, ADUs by right
        // on 93.7% of single-family land, duplexes on all of it.
        let h = county("HI", "Honolulu County").unwrap();
        assert_eq!(h.coverage, 1.0);
        assert!((h.already(Rule::Adu) - 0.937).abs() < 1e-12);
        assert!((h.already(Rule::Duplex) - 1.0).abs() < 1e-12);
        assert!(county("HI", "Kalawao County").is_none());
        // vt_zoning_counties.csv, Windsor County: 82.59% of people covered,
        // duplexes by right on 78.74% of single-family land.
        let w = county("VT", "Windsor County").unwrap();
        assert!((w.already(Rule::Duplex) - 0.8259 * 0.7874).abs() < 1e-12);
        #[cfg(feature = "ma-zoning-atlas")]
        {
            // ma_zoning_counties.csv, Bristol County: every town covered, ADUs
            // by right on 46.58% of single-family land.
            let b = county("MA", "Bristol County").unwrap();
            assert_eq!(b.coverage, 1.0);
            assert!((b.already(Rule::Adu) - 0.4658).abs() < 1e-12);
            // Partial coverage scales the share down.
            let w = county("MA", "Worcester County").unwrap();
            assert!((w.already(Rule::Duplex) - 0.7009 * 0.3753).abs() < 1e-12);
            assert!(county("MA", "Nantucket County").is_none());
        }
        #[cfg(not(feature = "ma-zoning-atlas"))]
        assert!(county("MA", "Bristol County").is_none());
        assert!(county("PA", "Allegheny County").is_none());
    }

    #[test]
    fn parser_skips_rows_without_data() {
        let csv =
            "county,cov,adu_allowed_of_sf,f2_allowed_of_sf\nA County,0.5,0.2,0.4\nB County,,,\n";
        let m = parse("cov", csv);
        assert_eq!(m.len(), 1);
        assert!((m["A County"].already(Rule::Adu) - 0.1).abs() < 1e-12);
        assert_eq!(Rule::parse("duplex"), Some(Rule::Duplex));
        assert_eq!(Rule::parse("parking"), None);
    }
}
