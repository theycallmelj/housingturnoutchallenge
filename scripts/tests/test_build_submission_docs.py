"""Tests for the submission-document helpers (standard library only).

    python3 -m unittest discover -s scripts/tests
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build_submission_docs as b  # noqa: E402


def estimate(low, central, high, baseline=1000):
    return {"low": low, "central": central, "high": high, "baseline_central": baseline}


def state_results(high=50):
    return {k: estimate(1, 10, high) for k, _, _ in b.SCENARIOS}


class Formatting(unittest.TestCase):
    def test_round_to_ten_like_the_model(self):
        self.assertEqual(b.r10(4959.4), "4,960")
        self.assertEqual(b.r10(321.5), "320")
        self.assertEqual(b.r10(0.0), "0")

    def test_pct_and_share(self):
        self.assertEqual(b.pct(0.0742), "7.4%")
        self.assertEqual(b.pct(0.0742, 0), "7%")
        self.assertAlmostEqual(b.share(estimate(1, 50, 100), "central"), 0.05)

    def test_table_aligns_columns(self):
        html = b.table(["A", "B"], [("x", "1")])
        self.assertIn('<th class="l">A</th>', html)
        self.assertIn('<td class="r">1</td>', html)


class Charts(unittest.TestCase):
    def test_one_row_per_scenario_with_central_label(self):
        svg = b.range_chart(state_results(), "Test state")
        self.assertEqual(svg.count("<circle"), len(b.SCENARIOS))
        self.assertIn("1.0%", svg)  # central 10 of baseline 1000
        self.assertNotIn("▸", svg)

    def test_range_past_axis_is_clipped_and_marked(self):
        svg = b.range_chart(state_results(high=500), "Test state")  # 50% > 30% axis
        self.assertIn("▸", svg)
        results = {code: state_results(high=500) for code, _ in b.STATES}
        self.assertIn("▸", b.clip_note(results))
        results = {code: state_results() for code, _ in b.STATES}
        self.assertEqual(b.clip_note(results), "")


class PdfPages(unittest.TestCase):
    def test_counts_page_objects_not_the_pages_tree(self):
        pdf = b"%PDF-1.4\n1 0 obj <</Type /Pages /Kids [2 0 R 3 0 R]>>\n2 0 obj <</Type /Page>>\n3 0 obj <</Type/Page>>\n"
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(pdf)
        self.assertEqual(b.pdf_pages(Path(f.name)), 2)

    def test_limits_match_the_official_rules(self):
        self.assertEqual(b.PAGE_LIMITS, {"model-and-assumptions": 25, "policy-scenario-comparison": 4,
                                         "slide-deck": 30})


if __name__ == "__main__":
    unittest.main()
