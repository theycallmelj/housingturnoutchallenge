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


def results_with(centrals):
    """{state: {reform: estimate}} with the given central values for every state."""
    return {code: {k: {"central": v, "low": 0, "high": v, "baseline_central": 1000}
                   for k, v in centrals[code].items()} for code, _ in b.STATES}


class Leaders(unittest.TestCase):
    def test_leader_sentence_names_the_real_leader_in_each_state(self):
        base = {"adu": 50, "missing_middle": 20, "tod": 5, "parking": 10}
        cent = {code: dict(base) for code, _ in b.STATES}
        cent["WA"] = {"adu": 10, "missing_middle": 40, "tod": 5, "parking": 12}
        text = b.leader_sentence(results_with(cent))
        self.assertIn("ADUs add the most in Massachusetts, New Hampshire and Vermont.", text)
        self.assertIn("In Washington, missing middle adds the most", text)

    def test_list_names(self):
        self.assertEqual(b.list_names(["A"]), "A")
        self.assertEqual(b.list_names(["A", "B", "C"]), "A, B and C")


class ReadingLevel(unittest.TestCase):
    def test_syllable_estimates(self):
        self.assertEqual(b.syllables("home"), 1)
        self.assertEqual(b.syllables("housing"), 2)
        self.assertEqual(b.syllables("permits"), 2)
        self.assertEqual(b.syllables("2030"), 1)

    def test_simple_text_scores_low_and_dense_text_high(self):
        easy = "We count homes. Each town has rules. Some rules stop new homes."
        hard = ("Comprehensive jurisdictional implementation heterogeneity substantially attenuates "
                "statewide regulatory liberalization effectiveness, notwithstanding considerable uncertainty.")
        self.assertLess(b.fk_grade(easy), 4)
        self.assertGreater(b.fk_grade(hard), 16)

    def test_body_text_skips_tables_formulas_and_small_print(self):
        html = ("<h2>Title</h2><p>Read this.</p><table><tr><td>not this</td></tr></table>"
                "<pre>nor this</pre><p class=\"caption\">nor caption</p><ul><li>And this.</li></ul>")
        self.assertEqual(b.body_text(html), "Read this. And this.")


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
