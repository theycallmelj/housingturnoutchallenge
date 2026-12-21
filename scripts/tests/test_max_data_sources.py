"""Tests for the max-data branch's sources: NH and WA zoning atlases and
measured transit access (standard library only).

    python3 -m unittest discover -s scripts/tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fetch_transit_access as tr  # noqa: E402
import fetch_zoning_atlas_nh as nh  # noqa: E402
import fetch_zoning_atlas_wa as wa  # noqa: E402
from fetch_zoning_atlas_vt import name_key  # noqa: E402


class NewHampshire(unittest.TestCase):
    def test_treatments_follow_the_national_zoning_atlas_coding(self):
        r = nh.district_row({"Jurisdiction": "Dover", "Acres": 10, "F1_Family_Treatment": "Allowed/Conditional",
                             "F2_Family_Treatment": "Public Hearing", "Accessory_Dwelling_Unit__ADU__T": "Prohibited",
                             "Overlay": "No", "District_Mapped_But_Extinct": "No"})
        self.assertEqual((r["f1_treatment"], r["f2_treatment"], r["adu_treatment"]),
                         ("allowed", "hearing", "prohibited"))
        self.assertEqual((r["overlay"], r["extinct"], r["skip"]), (0, 0, 0))

    def test_overlays_extinct_and_empty_rows_are_flagged(self):
        self.assertEqual(nh.district_row({"Overlay": "Yes", "F1_Family_Treatment": "Prohibited"})["overlay"], 1)
        self.assertEqual(nh.district_row({"District_Mapped_But_Extinct": "Yes",
                                          "F1_Family_Treatment": "Prohibited"})["extinct"], 1)
        self.assertEqual(nh.district_row({})["skip"], 1)

    def test_precincts_and_townships_match_their_census_town(self):
        towns = [{"county": "Rockingham County", "key": name_key("Rye town"), "geoid": "1"},
                 {"county": "Coos County", "key": name_key("Success township"), "geoid": "2"},
                 {"county": "Carroll County", "key": name_key("Hart's Location town"), "geoid": "3"}]
        self.assertEqual(nh.match_town("Rye Beach Village District", "Rockingham", towns)["geoid"], "1")
        self.assertEqual(nh.match_town("Success", "Coos", towns)["geoid"], "2")
        self.assertEqual(nh.match_town("Hart's Location", "Carroll", towns)["geoid"], "3")
        self.assertIsNone(nh.match_town("Nowhere", "Coos", towns))


class Washington(unittest.TestCase):
    def test_residential_use_codes(self):
        self.assertEqual([wa.residential(c) for c in ("P", "C", "LA", "X", "U", None)],
                         ["allowed", "hearing", "prohibited", "prohibited", "blank", "blank"])

    def test_units_per_lot_and_unknown_codes(self):
        self.assertEqual(wa.at_least(2, 2), "allowed")
        self.assertEqual(wa.at_least(1, 2), "prohibited")
        self.assertEqual(wa.at_least(-9999, 2), "blank")
        self.assertEqual(wa.at_least(None, 4), "blank")

    def test_group_row_maps_adus_and_truncated_county_names(self):
        counties = {"Walla": "Walla Walla County", "King": "King County"}
        g = {"GEOID": "53071", "COUNTYNAME": "Walla", "UseResidential": "P", "DenNumAdusAllowed": 2,
             "DenMaxPrimaryUnitsPerLot": 1, "area": 4046.8564224 / wa.MERCATOR_TO_TRUE}
        r = wa.group_row(g, counties)
        self.assertEqual(r["county"], "Walla Walla County")
        self.assertAlmostEqual(r["acres"], 1.0)
        self.assertEqual((r["f1_treatment"], r["adu_treatment"], r["f2_treatment"]),
                         ("allowed", "allowed", "prohibited"))
        self.assertEqual(wa.group_row({**g, "DenNumAdusAllowed": 0}, counties)["adu_treatment"], "prohibited")
        self.assertEqual(wa.group_row({**g, "DenNumAdusAllowed": -9999}, counties)["adu_treatment"], "nomention")


class TransitAccess(unittest.TestCase):
    def test_half_mile_is_measured_on_the_ground(self):
        # 0.01 degree of latitude is about 1.11 km: beyond half a mile.
        idx = tr.StopIndex([(40.0, -75.0)])
        self.assertTrue(idx.near(40.005, -75.0))      # about 556 m
        self.assertFalse(idx.near(40.01, -75.0))      # about 1,112 m
        self.assertTrue(idx.near(40.0, -75.009))      # about 767 m east at 40N
        self.assertFalse(idx.near(40.0, -75.011))     # about 937 m

    def test_major_stop_filter_names_rail_and_ferry_only(self):
        self.assertIn("Rail", tr.WHERE)
        self.assertIn("Ferry", tr.WHERE)
        self.assertNotIn("Bus", tr.WHERE)


class Retries(unittest.TestCase):
    def test_server_errors_are_retried_and_client_errors_are_not(self):
        import io
        import time
        import urllib.error
        import urllib.request
        import zoning_atlas as za
        calls = []

        def fake(codes):
            def urlopen(req, timeout):
                calls.append(1)
                code = codes.pop(0)
                if code != 200:
                    raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO())
                return io.BytesIO(b'{"ok": true}')
            return urlopen

        real_open, real_sleep = urllib.request.urlopen, time.sleep
        time.sleep = lambda s: None
        try:
            req = urllib.request.Request("https://example.invalid/q")
            urllib.request.urlopen = fake([504, 502, 200])
            self.assertEqual(za._fetch_json(req, timeout=1), {"ok": True})
            self.assertEqual(len(calls), 3)
            calls.clear()
            urllib.request.urlopen = fake([404])
            with self.assertRaises(urllib.error.HTTPError):
                za._fetch_json(req, timeout=1)
            self.assertEqual(len(calls), 1)
        finally:
            urllib.request.urlopen, time.sleep = real_open, real_sleep


if __name__ == "__main__":
    unittest.main()
