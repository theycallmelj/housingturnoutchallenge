"""Tests for the Massachusetts Zoning Atlas summary (standard library only).

    python3 -m unittest discover -s scripts/tests
"""

import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fetch_zoning_atlas_ma as z  # noqa: E402


def feature(**props):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [0, 0]}, "properties": props}


def district(acres, f1="allowed", f2="prohibited", f3="prohibited", f4="prohibited", adu="prohibited", **extra):
    p = {"id": 1, "jurisdiction": "Town", "county": "X County", "acres": acres, "extinct": 0, "overlay": 0,
         "family1_treatment": f1, "family2_treatment": f2, "family3_treatment": f3,
         "family4_treatment": f4, "accessory_treatment": adu}
    p.update(extra)
    return z.district_row(p)


class StreamFeatures(unittest.TestCase):
    def test_reads_every_feature_across_chunk_boundaries(self):
        fc = {"type": "FeatureCollection", "features": [feature(id=i, name="x" * 50) for i in range(25)]}
        text = json.dumps(fc)
        got = list(z.iter_features(io.StringIO(text), chunk=37))
        self.assertEqual([f["properties"]["id"] for f in got], list(range(25)))

    def test_empty_collection(self):
        self.assertEqual(list(z.iter_features(io.StringIO('{"type":"FeatureCollection","features":[]}'))), [])


class Parsing(unittest.TestCase):
    def test_num_accepts_only_plain_numbers(self):
        self.assertEqual(z.num("2"), 2.0)
        self.assertEqual(z.num(" 0.5 "), 0.5)
        self.assertEqual(z.num("1,000"), 1000.0)
        self.assertEqual(z.num(3), 3.0)
        for bad in ("", None, "see 5.2", "1 per 3,000 sf", "2-3"):
            self.assertIsNone(z.num(bad), bad)

    def test_town_key_matches_census_names(self):
        self.assertEqual(z.town_key("Agawam Town city"), z.town_key("Agawam"))
        self.assertEqual(z.town_key("Norfolk (town)"), z.town_key("Norfolk town"))
        self.assertEqual(z.town_key("Manchester-by-the-Sea town"), "manchester-by-the-sea")
        self.assertEqual(z.town_key("Boston city"), "boston")

    def test_partial_map(self):
        self.assertTrue(z.partial_map(10, 100))
        self.assertFalse(z.partial_map(72, 100))
        self.assertFalse(z.partial_map(None, 100))  # not in the atlas at all is a different flag
        self.assertFalse(z.partial_map(10, 0))


class Summary(unittest.TestCase):
    def test_acreage_weighted_shares(self):
        rows = [
            district(300, adu="allowed", f2="allowed", family1_minlotacres="2", accessory_owner_required=1),
            district(100, adu="hearing", f4="hearing", family4_minparking_2br="2"),
            district(100, f1="prohibited", adu="prohibited", f4="allowed", family4_minparking_2br="see table"),
        ]
        s = z.summarize(rows)
        self.assertEqual(s["zoned_acres"], 500)
        self.assertEqual(s["sf_acres"], 400)
        self.assertAlmostEqual(s["adu_allowed"], 0.6)
        self.assertAlmostEqual(s["adu_allowed_of_sf"], 0.75)
        self.assertAlmostEqual(s["adu_prohibited_of_sf"], 0.0)
        self.assertAlmostEqual(s["adu_owner_required_of_adu"], 0.75)
        self.assertAlmostEqual(s["f2_allowed"], 0.6)
        self.assertAlmostEqual(s["sf_only_by_right"], 0.2)  # only the 100-acre hearing-for-4 district
        self.assertAlmostEqual(s["minlot_ge_1ac_of_sf"], 0.75)
        self.assertAlmostEqual(s["f4_park_ge2_per_2br_of_f4"], 0.5)
        self.assertAlmostEqual(s["f4_park_unparsed_of_f4"], 0.5)

    def test_extinct_and_overlay_districts_are_ignored(self):
        live = district(100, adu="allowed")
        gone = district(900, adu="prohibited", extinct=1)
        over = district(900, adu="prohibited", overlay=1)
        self.assertEqual(z.summarize([live, gone, over])["adu_allowed"], 1.0)

    def test_adu_shares_sum_to_one(self):
        rows = [district(a, adu=t) for a, t in zip((1, 2, 3, 4), z.TREATMENTS)]
        s = z.summarize(rows)
        self.assertAlmostEqual(sum(s[f"adu_{t}"] for t in z.TREATMENTS), 1.0)

    def test_no_land(self):
        s = z.summarize([])
        self.assertEqual(s["zoned_acres"], 0)
        self.assertIsNone(s["adu_allowed"])



# --- Shared helpers and the Hawaii/Montana script ---------------------------

import struct  # noqa: E402
import tempfile  # noqa: E402
import zipfile  # noqa: E402

import fetch_zoning_atlas_hi_mt as hm  # noqa: E402
import zoning_atlas as za  # noqa: E402

SQUARE = [(0, 0), (0, 10), (10, 10), (10, 0), (0, 0)]


def write_county_zip(path, counties):
    """A minimal cb_*_county zip: polygon .shp and a .dbf with STATEFP, GEOID, NAMELSAD."""
    recs, shp_body = [], b""
    for i, (statefp, geoid, name, rings) in enumerate(counties, 1):
        pts = [p for ring in rings for p in ring]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        parts, k = [], 0
        for ring in rings:
            parts.append(k)
            k += len(ring)
        content = struct.pack("<i4d2i", 5, min(xs), min(ys), max(xs), max(ys), len(rings), len(pts))
        content += struct.pack(f"<{len(parts)}i", *parts) + b"".join(struct.pack("<2d", *p) for p in pts)
        shp_body += struct.pack(">ii", i, len(content) // 2) + content
        recs.append((statefp, geoid, name))
    shp = b"\0" * 100 + shp_body
    fields = [("STATEFP", 2), ("GEOID", 5), ("NAMELSAD", 20)]
    hlen, rlen = 32 + 32 * len(fields) + 1, 1 + sum(w for _, w in fields)
    dbf = bytearray(struct.pack("<4xIHH20x", len(recs), hlen, rlen))
    for name, width in fields:
        dbf += name.encode().ljust(11, b"\0") + b"C" + b"\0" * 4 + bytes([width]) + b"\0" * 15
    dbf += b"\x0d"
    for rec in recs:
        dbf += b" " + b"".join(v.encode().ljust(w) for v, (_, w) in zip(rec, fields))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("c.shp", shp)
        z.writestr("c.dbf", bytes(dbf))


class Geometry(unittest.TestCase):
    def test_point_in_rings_with_hole(self):
        hole = [(4, 4), (4, 6), (6, 6), (6, 4), (4, 4)]
        self.assertTrue(za.point_in_rings(2, 2, [SQUARE]))
        self.assertFalse(za.point_in_rings(11, 2, [SQUARE]))
        self.assertFalse(za.point_in_rings(5, 5, [SQUARE, hole]))

    def test_shapefile_reader_and_county_vote(self):
        right = [(10, 0), (10, 10), (20, 10), (20, 0), (10, 0)]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "c.zip"
            write_county_zip(path, [("30", "30001", "West County", [SQUARE]),
                                    ("30", "30003", "East County", [right]),
                                    ("15", "15001", "Elsewhere", [SQUARE])])
            counties = za.read_counties_shp(path, "30")
        self.assertEqual([c["geoid"] for c in counties], ["30001", "30003"])
        self.assertEqual(counties[1]["name"], "East County")
        self.assertEqual(counties[0]["bbox"], (0.0, 0.0, 10.0, 10.0))
        # A district mostly in the east county, with one vertex across the line.
        geom = {"type": "Polygon", "coordinates": [[[9, 1], [12, 1], [12, 3], [13, 3], [12.5, 2], [9, 1]]]}
        self.assertEqual(za.county_of(geom, counties), "30003")
        self.assertIsNone(za.county_of({"type": "Polygon", "coordinates": [[[50, 50], [51, 51], [50, 50]]]},
                                       counties))
        self.assertIsNone(za.county_of(None, counties))


class AbbreviatedAtlas(unittest.TestCase):
    def props(self, **kw):
        p = {"T": "Town", "Z": "R-1", "Ty": "R", "MA": 10.0, "1F": "A", "2F": "AH", "3F": "N",
             "4F": "IR", "AD": None, "AOwn": "Yes", "1MLS": "F", "O": "No", "PK": "1.5 for 1-family; 2.0 for 2-family (total)"}
        p.update(kw)
        return p

    def test_codes_map_to_text_treatments(self):
        r = hm.district_row(self.props(), "MT")
        self.assertEqual((r["f1_treatment"], r["f2_treatment"], r["f3_treatment"], r["f4_treatment"]),
                         ("allowed", "hearing", "prohibited", "income_restricted"))
        self.assertEqual(r["adu_treatment"], "nomention")
        self.assertEqual(r["adu_owner_required"], 1)
        self.assertEqual(r["f1_minparking"], 1.5)
        self.assertEqual(hm.district_row(self.props(**{"1F": "Public Hearing"}), "HI")["f1_treatment"], "hearing")

    def test_rows_without_type_are_skipped_and_overlays_flagged(self):
        self.assertEqual(hm.district_row(self.props(Ty=None), "MT")["skip"], 1)
        self.assertEqual(hm.district_row(self.props(O="Yes"), "MT")["overlay"], 1)
        self.assertEqual(hm.district_row(self.props(MA=-1e-13), "HI")["acres"], 0.0)

    def test_hawaii_has_no_parking_field(self):
        r = hm.district_row(self.props(), "HI")
        self.assertNotIn("f1_minparking", r)
        s = za.summarize([r])
        self.assertIsNone(s["f1_park_ge2_of_sf"])  # not collected -> None, not 0
        self.assertIsNone(s["minlot_ge_1ac_of_sf"])

    def test_parking_text(self):
        self.assertEqual(hm.f1_parking("1.0 for 1-family; 2.0 for 2-family (total)"), 1.0)
        self.assertIsNone(hm.f1_parking("2.0 for 2-family (total)"))
        self.assertIsNone(hm.f1_parking(""))
        self.assertIsNone(hm.f1_parking(None))

    def test_lot_buckets_use_each_states_threshold(self):
        mt = [hm.district_row(self.props(MA=30, **{"1MLS": "F"}), "MT"),
              hm.district_row(self.props(MA=10, **{"1MLS": "A"}), "MT")]
        s = hm.lot_shares(mt, "MT")
        self.assertEqual((s["minlot_large_threshold_ac"], s["minlot_large_of_sf"], s["minlot_none_of_sf"]),
                         (0.5, 0.75, 0.25))
        hi = [hm.district_row(self.props(MA=1, **{"1MLS": "D"}), "HI"),
              hm.district_row(self.props(MA=1, **{"1MLS": "C"}), "HI")]
        self.assertEqual(hm.lot_shares(hi, "HI")["minlot_large_of_sf"], 0.5)  # D >= 0.92 ac, C not

    def test_place_names(self):
        self.assertEqual(hm.place_key("Missoula (City)"), hm.place_key("Missoula city"))
        self.assertEqual(hm.place_key("KALISPELL"), hm.place_key("Kalispell city"))
        self.assertEqual(hm.place_key("Butte-Silver Bow (County/City)"), "butte-silver bow (balance)")
        places = {"missoula": {}}
        self.assertEqual(hm.classify("Missoula (City)", places), "city")
        self.assertEqual(hm.classify("Missoula County (Unincorporated Areas)", places), "county_unincorporated")
        self.assertEqual(hm.classify("RZD - North Lolo", places), "county_zoning_district")


# --- Vermont -----------------------------------------------------------------

import fetch_zoning_atlas_vt as vt  # noqa: E402


class Vermont(unittest.TestCase):
    def props(self, **kw):
        p = {"JXTN": "Town", "COUNTY": "Addison", "DIST_NAME": "R", "District_Type": "Primarily Residential",
             "OVER": "No", "UT1": "AP", "UT2": "CU", "UT3": "PR", "UT4": "PR", "ADUDP": "Allowed/Conditional",
             "ADU_Owner_Occupancy_Required": "Yes", "MIN_LOT_1U": 2, "F1F_Min_Parking_Spaces": None}
        p.update(kw)
        return p

    def test_treatments_follow_the_atlas_documentation(self):
        r = vt.district_row(self.props(), 10)
        self.assertEqual((r["f1_treatment"], r["f2_treatment"], r["f3_treatment"], r["adu_treatment"]),
                         ("allowed", "hearing", "prohibited", "allowed"))
        self.assertEqual(vt.district_row(self.props(ADUDP="Not Mentioned"), 1)["adu_treatment"], "nomention")
        self.assertIsNone(r["f1_minparking"])  # not recorded, not zero

    def test_overlays_duplicates_and_empty_rows_are_left_out(self):
        rows = [vt.district_row(self.props(), 10), vt.district_row(self.props(OVER="Yes"), 90),
                vt.district_row(self.props(District_Type="Overlay"), 90), vt.district_row(self.props(UT1=None), 90),
                vt.district_row(self.props(JXTN="Morristown_Morrisville"), 90)]
        self.assertEqual(za.summarize(rows)["zoned_acres"], 10)

    def test_towns_match_by_county_and_name(self):
        towns = [{"town": n, "county": c, "key": vt.name_key(n)} for n, c in (
            ("Rutland city", "Rutland County"), ("Rutland town", "Rutland County"), ("Warren town", "Washington County"),
            ("Warren's gore", "Essex County"), ("St. Albans city", "Franklin County"), ("Enosburgh town", "Franklin County"))]
        def name(j, c):
            t = vt.match_town(j, c, towns)
            return t and t["town"]
        self.assertEqual(name("RutlandCity", "Rutland"), "Rutland city")
        self.assertIsNone(name("Rutland", "Rutland"))  # ambiguous: never guessed
        self.assertEqual(name("Warren Gore", "Essex"), "Warren's gore")
        self.assertEqual(name("Warren", "Washington"), "Warren town")
        self.assertEqual(name("SaintAlbansCity", "Franklin"), "St. Albans city")
        self.assertEqual(name("Enosburghfalls", "Franklin"), "Enosburgh town")

    def test_geometry_acres(self):
        # One square minute of latitude by longitude at the equator is about 1.853 km squared.
        d = 1 / 60
        sq = [[0, 0], [d, 0], [d, d], [0, d], [0, 0]]
        full = za.geometry_acres({"type": "Polygon", "coordinates": [sq]})
        self.assertAlmostEqual(full, 1853.25 ** 2 / 4046.856, delta=1)
        h = d / 2
        hole = [[0, 0], [h, 0], [h, h], [0, h], [0, 0]]
        self.assertAlmostEqual(za.geometry_acres({"type": "MultiPolygon", "coordinates": [[sq, hole]]}) / full, 0.75, 4)
        self.assertEqual(za.geometry_acres(None), 0.0)

if __name__ == "__main__":
    unittest.main()
