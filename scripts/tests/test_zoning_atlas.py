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


if __name__ == "__main__":
    unittest.main()
