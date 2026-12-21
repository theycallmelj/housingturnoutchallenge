#!/usr/bin/env python3
"""Build the challenge's written deliverables from the model (standard library only).

Writes three documents to docs/submission/, each as HTML (the source) and PDF:

* model-and-assumptions.{html,pdf}       Model & Assumptions Overview (rules §7a: max 25 pages)
* policy-scenario-comparison.{html,pdf}  Policy Scenario Comparison, non-technical (max 4 pages)
* slide-deck.{html,pdf}                  Slide deck (max 30 slides, PDF)

Every result is read from the scenario model (`housing-model --json`), the
back-test (data/derived/backtest.json), the fitted baseline
(data/derived/baseline_model.json), the assumptions file
(agents/assumptions/scenarios.json) and the ontology. Nothing is typed in by
hand, so the documents can't drift from the model.

    python3 scripts/build_submission_docs.py              # HTML + PDF (needs Chrome or Chromium)
    python3 scripts/build_submission_docs.py --html-only  # HTML only (CI checks it matches)

PDFs are printed with headless Chrome. Set CHROME to its path if it isn't
found. The script fails if a PDF is over its page limit.
"""

import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "submission"
MODEL_BIN = ROOT / "agents" / "target" / "release" / "housing-model"
REPO_URL = "https://github.com/theycallmelj/housingturnoutchallenge"

# The four states the team is focusing on. The model itself covers all 50
# states and DC; these are the worked examples in the documents.
STATES = [("MA", "Massachusetts"), ("NH", "New Hampshire"), ("VT", "Vermont"), ("WA", "Washington")]
SCENARIOS = [
    ("adu", "ADUs", "Accessory dwelling units"),
    ("missing_middle", "Missing middle", "Missing middle (2-6 units)"),
    ("tod", "Transit-oriented density", "Transit-oriented density"),
    ("parking", "Parking reduction", "Parking requirement reduction"),
    ("fees", "Fee reduction", "50% development fee reduction"),
]
SHORT = {k: s for k, s, _ in SCENARIOS}
# "What if the economy is worse?": the stress case shown alongside the baseline.
STRESS = {"rate_shift": 1.0, "migration": 0.5}
PAGE_LIMITS = {"model-and-assumptions": 25, "policy-scenario-comparison": 4, "slide-deck": 30}


# ---------------------------------------------------------------- inputs

def build_model():
    """Build housing-model with default features every run (a no-op when it is current), so the
    documents never come from a stale binary or one built without the Massachusetts atlas."""
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path", str(ROOT / "agents" / "Cargo.toml"),
                    "--bin", "housing-model"], check=True)


def run_model(state, extra=()):
    out = subprocess.run([str(MODEL_BIN), "--state", state, "--json", *extra],
                         check=True, capture_output=True, text=True).stdout
    return {e["scenario"]: e for e in json.loads(out)}


def all_states():
    """Every state the model covers (50 states and DC), from the committed baseline table."""
    with open(ROOT / "data/derived/state_baseline.csv") as fh:
        return [(r["abbr"], r["name"]) for r in csv.DictReader(fh)]


def load():
    build_model()
    everyone = [(code, name, run_model(code)) for code, name in all_states()]
    by_code = {code: res for code, _, res in everyone}
    results = {code: by_code[code] for code, _ in STATES}
    stress = {code: run_model(code, ["--rate-shift", str(STRESS["rate_shift"]),
                                     "--migration", str(STRESS["migration"])]) for code, _ in STATES}
    backtest = json.loads((ROOT / "data/derived/backtest.json").read_text())
    baseline_model = json.loads((ROOT / "data/derived/baseline_model.json").read_text())
    assumptions = json.loads((ROOT / "agents/assumptions/scenarios.json").read_text())
    ontology = json.loads((ROOT / "ontology/housing-ontology.json").read_text())
    return results, stress, backtest, baseline_model, assumptions, ontology, everyone


# ---------------------------------------------------------------- formatting

def r10(x):
    """Round to the nearest 10, as the model's own text output does."""
    return f"{int(round(x, -1)):,}"


def pct(x, digits=1):
    return f"{100 * x:.{digits}f}%"


def rng(e, key_low="low", key_high="high"):
    return f"{r10(e[key_low])} to {r10(e[key_high])}"


def share(e, key="central"):
    return e[key] / e["baseline_central"]


def esc(s):
    return escape(str(s))


def table(head, rows, cls="", aligns=None):
    aligns = aligns or ["l"] + ["r"] * (len(head) - 1)
    th = "".join(f'<th class="{a}">{h}</th>' for h, a in zip(head, aligns))
    body = "".join("<tr>" + "".join(f'<td class="{a}">{c}</td>' for c, a in zip(r, aligns)) + "</tr>"
                   for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


# ---------------------------------------------------------------- charts
# Dataviz reference palette, light mode (printed documents are light).
BLUE, INK, MUTED, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"
FONT = '-apple-system, "Segoe UI", Helvetica, Arial, sans-serif'


def range_chart(e_by_scn, title, width=460, x_max=0.30):
    """One state's five scenarios: central share of baseline (dot) and low-high range (whisker)."""
    left, right, top, row_h = 150, 56, 34, 30
    plot_w = width - left - right
    height = top + row_h * len(SCENARIOS) + 30

    def x(v):
        return left + plot_w * min(v, x_max) / x_max

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
             f'height="{height}" font-family=\'{FONT}\' role="img" aria-label="{esc(title)}">',
             f'<text x="0" y="16" font-size="14" font-weight="600" fill="{INK}">{esc(title)}</text>']
    for t in range(0, int(round(x_max * 100)) + 1, 10):
        gx = x(t / 100)
        parts.append(f'<line x1="{gx:.1f}" x2="{gx:.1f}" y1="{top - 6}" y2="{height - 24}" stroke="{GRID}"/>')
        parts.append(f'<text x="{gx:.1f}" y="{height - 8}" font-size="11" fill="{MUTED}" '
                     f'text-anchor="middle">{t}%</text>')
    for i, (key, short, _) in enumerate(SCENARIOS):
        e = e_by_scn[key]
        cy = top + row_h * i + row_h / 2
        lo, c, hi = share(e, "low"), share(e, "central"), share(e, "high")
        parts.append(f'<text x="0" y="{cy + 4:.1f}" font-size="12" fill="{INK}">{esc(short)}</text>')
        parts.append(f'<line x1="{x(lo):.1f}" x2="{x(hi):.1f}" y1="{cy:.1f}" y2="{cy:.1f}" '
                     f'stroke="{BLUE}" stroke-width="2" stroke-linecap="round" opacity="0.55"/>')
        for v in (lo, hi):
            parts.append(f'<line x1="{x(v):.1f}" x2="{x(v):.1f}" y1="{cy - 5:.1f}" y2="{cy + 5:.1f}" '
                         f'stroke="{BLUE}" stroke-width="2" opacity="0.55"/>')
        parts.append(f'<circle cx="{x(c):.1f}" cy="{cy:.1f}" r="5" fill="{BLUE}" stroke="#fff" stroke-width="2"/>')
        label_x = max(x(hi), x(c)) + 8
        clip = " ▸" if hi > x_max else ""
        parts.append(f'<text x="{label_x:.1f}" y="{cy + 4:.1f}" font-size="11" fill="{INK}">'
                     f'{pct(c)}{clip}</text>')
    parts.append("</svg>")
    return "".join(parts)


def clipped(results, x_max=0.30):
    return any(share(results[c][k], "high") > x_max for c, _ in STATES for k, _, _ in SCENARIOS)


def clip_note(results):
    return " ▸ marks a range that runs past 30%." if clipped(results) else ""


def range_charts(results, width=460):
    return "".join(f'<figure class="chart">{range_chart(results[code], name, width)}</figure>'
                   for code, name in STATES)


def zoned(res):
    """True if the state's ADU estimate uses a zoning atlas."""
    return bool(res["adu"].get("zoning"))


def spread(everyone):
    """Per reform: (median, (lowest share, state), (highest share, state)) of central share of baseline."""
    out = {}
    for key, _, _ in SCENARIOS:
        vals = sorted((share(res[key]), name) for _, name, res in everyone)
        n = len(vals)
        med = vals[n // 2][0] if n % 2 else (vals[n // 2 - 1][0] + vals[n // 2][0]) / 2
        out[key] = (med, vals[0], vals[-1])
    return out


def ranks_first(everyone):
    """How many states each reform adds the most homes in (central)."""
    counts = {k: 0 for k, _, _ in SCENARIOS}
    for _, _, res in everyone:
        counts[max(SCENARIOS, key=lambda sc: res[sc[0]]["central"])[0]] += 1
    return counts


def same_top_driver(everyone):
    """True if, for each reform, the same assumption moves the estimate most in every state."""
    return all(len({res[k]["sensitivity"][0]["assumption"] for _, _, res in everyone}) == 1 for k, _, _ in SCENARIOS)


def strip_chart(everyone, width=900, row_h=44, font=12):
    """Every state's central estimate as a share of its baseline, one row per reform. Example states in blue."""
    featured = {c for c, _ in STATES}
    left, right, top = 175, 70, 46
    plot_w = width - left - right
    height = top + row_h * len(SCENARIOS) + 28
    top_share = max(share(res[k]) for _, _, res in everyone for k, _, _ in SCENARIOS)
    step = 0.02 if top_share <= 0.12 else 0.05
    x_max = math.ceil(top_share / step) * step

    def x(v):
        return left + plot_w * v / x_max

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
             f'height="{height}" font-family=\'{FONT}\' role="img" '
             f'aria-label="Added homes as a share of baseline, every state, by reform">',
             f'<circle cx="{left + 5}" cy="14" r="4" fill="#9c9c9c" opacity="0.6"/>'
             f'<text x="{left + 14}" y="18" font-size="{font - 1}" fill="{INK}">One state or DC</text>'
             f'<circle cx="{left + 150}" cy="14" r="5" fill="{BLUE}" stroke="#fff" stroke-width="1.5"/>'
             f'<text x="{left + 160}" y="18" font-size="{font - 1}" fill="{INK}">Example states '
             f'({", ".join(c for c, _ in STATES)})</text>']
    t = 0.0
    while t <= x_max + 1e-9:
        gx = x(t)
        parts.append(f'<line x1="{gx:.1f}" x2="{gx:.1f}" y1="{top - 6}" y2="{height - 24}" stroke="{GRID}"/>'
                     f'<text x="{gx:.1f}" y="{height - 8}" font-size="{font - 1}" fill="{MUTED}" '
                     f'text-anchor="middle">{100 * t:.0f}%</text>')
        t += step
    for i, (key, short, _) in enumerate(SCENARIOS):
        cy = top + row_h * i + row_h / 2
        parts.append(f'<text x="0" y="{cy + 4:.1f}" font-size="{font}" fill="{INK}">{esc(short)}</text>')
        vals = sorted((share(res[key]), code) for code, _, res in everyone)
        dots, blue = [], []
        for j, (v, code) in enumerate(vals):
            dy = ((j % 3) - 1) * 6
            if code in featured:
                blue.append(f'<circle cx="{x(v):.1f}" cy="{cy:.1f}" r="5" fill="{BLUE}" stroke="#fff" stroke-width="1.5"/>')
            else:
                dots.append(f'<circle cx="{x(v):.1f}" cy="{cy + dy:.1f}" r="3.5" fill="#9c9c9c" opacity="0.6"/>')
        parts += dots + blue
        (lo, lo_c), (hi, hi_c) = vals[0], vals[-1]
        parts.append(f'<text x="{x(hi) + 9:.1f}" y="{cy + 4:.1f}" font-size="{font - 2}" fill="{MUTED}">'
                     f'{hi_c} {pct(hi)}</text>')
    parts.append("</svg>")
    return "".join(parts)


def spread_table(everyone):
    sp, first = spread(everyone), ranks_first(everyone)
    rows = [(short, pct(sp[k][0]), f"{pct(sp[k][1][0])} ({esc(sp[k][1][1])})",
             f"{pct(sp[k][2][0])} ({esc(sp[k][2][1])})", str(first[k]))
            for k, short, _ in SCENARIOS]
    return table(["Reform", "Median state", "Lowest", "Highest", "Adds the most in (states)"], rows)


def appendix_table(everyone):
    featured = {c for c, _ in STATES}
    rows = []
    for code, name, res in sorted(everyone, key=lambda t: t[1]):
        label = f"<b>{esc(name)}</b>" if code in featured else esc(name)
        if zoned(res):
            label += " †"
        cells = [label, r10(res["adu"]["baseline_central"])]
        for k, _, _ in SCENARIOS:
            cells.append(f'{r10(res[k]["central"])} <span class="muted">{pct(share(res[k]))}</span>')
        rows.append(cells)
    return table(["State", "Baseline"] + [short for _, short, _ in SCENARIOS], rows, cls="dense")


def flow_diagram():
    steps = [
        ("Public data", "Census permits, population, ACS housing mix, FHFA prices, Treasury rates, zoning atlases"),
        ("County baseline", "Permit forecast for each county, 2026-2030, under current rules"),
        ("Reform effect", "County base × exposure weight × zoning headroom × study-anchored factors"),
        ("Timing", "Permits → construction starts → completed homes (Census timing curves)"),
        ("State result", "Sum of counties: low / central / high, by year, with sensitivity"),
    ]
    boxes = '<span class="arrow">→</span>'.join(
        f'<div class="step"><b>{esc(t)}</b><span>{esc(d)}</span></div>' for t, d in steps)
    return f'<div class="flow">{boxes}</div>'


# ---------------------------------------------------------------- shared CSS

DOC_CSS = f"""
@page {{ size: Letter; margin: 0.7in 0.75in 0.75in; }}
* {{ box-sizing: border-box; }}
body {{ font-family: {FONT}; color: {INK}; font-size: 10.5pt; line-height: 1.42; margin: 0; }}
h1 {{ font-size: 21pt; margin: 0 0 4pt; line-height: 1.15; }}
h2 {{ font-size: 13.5pt; margin: 16pt 0 5pt; break-after: avoid; }}
h3 {{ font-size: 11pt; margin: 11pt 0 3pt; break-after: avoid; }}
p {{ margin: 0 0 6pt; }}
ul, ol {{ margin: 0 0 6pt; padding-left: 18pt; }}
li {{ margin: 0 0 2pt; }}
.sub {{ color: {MUTED}; margin-bottom: 12pt; }}
.lead {{ font-size: 11.5pt; }}
table {{ border-collapse: collapse; width: 100%; margin: 4pt 0 9pt; font-size: 9pt; }}
tr {{ break-inside: avoid; }}
thead {{ display: table-header-group; }}
th {{ text-align: left; font-weight: 600; border-bottom: 1.5px solid {INK}; padding: 3pt 5pt; vertical-align: bottom; }}
td {{ border-bottom: 1px solid {GRID}; padding: 3pt 5pt; vertical-align: top; }}
.r {{ text-align: right; font-variant-numeric: tabular-nums; }}
code, .mono {{ font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 8.6pt; }}
pre {{ font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 8.4pt; background: #f5f5f5;
       padding: 6pt 8pt; white-space: pre-wrap; margin: 4pt 0 8pt; break-inside: avoid; }}
.charts {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6pt 18pt; margin: 6pt 0; break-inside: avoid; }}
figure {{ margin: 0; }}
figure.chart svg {{ width: 100%; height: auto; }}
.caption {{ font-size: 8.8pt; color: {MUTED}; margin: 2pt 0 10pt; }}
.flow {{ display: flex; align-items: stretch; gap: 3pt; margin: 6pt 0 10pt; break-inside: avoid; }}
.flow .step {{ flex: 1; border: 1px solid #c9c9c9; border-radius: 5px; padding: 5pt 6pt; font-size: 8.4pt; }}
.flow .step b {{ display: block; font-size: 9pt; margin-bottom: 2pt; }}
.flow .arrow {{ align-self: center; color: {MUTED}; font-size: 13pt; }}
.box {{ border-left: 3px solid {BLUE}; background: #f3f7fd; padding: 6pt 9pt; margin: 6pt 0 10pt; break-inside: avoid; }}
.small {{ font-size: 8.8pt; }}
a {{ color: #1a5fb4; text-decoration: none; }}
img.wide {{ width: 100%; margin: 4pt 0; }}
.pb {{ break-before: page; }}
.muted {{ color: {MUTED}; }}
table.dense {{ font-size: 7.8pt; }}
.keep {{ break-inside: avoid; }}
table.dense td, table.dense th {{ padding: 1.6pt 4pt; }}
figure.strip svg {{ width: 100%; height: auto; }}
"""


def doc(title, body):
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f'<style>{DOC_CSS}</style></head><body>\n{body}\n</body></html>\n')


# ---------------------------------------------------------------- facts shared by all documents

def facts(results, stress, backtest, assumptions):
    m5 = backtest["five_year_totals"]
    model5 = m5["model"]
    return {
        "bt_n": backtest["forecasts_scored"],
        "bt_origins": f'{backtest["origins"][0]}-{backtest["origins"][-1]}',
        "bt_years": f'{backtest["tested_years"][0]}-{backtest["tested_years"][1]}',
        "bt_5y_model": pct(model5["median_abs_pct_error"]),
        "bt_5y_last": pct(m5["last_year"]["median_abs_pct_error"]),
        "bt_5y_avg": pct(m5["five_year_avg"]["median_abs_pct_error"]),
        "bt_5y_n": model5["n"],
        "bt_q10": f'{math.exp(model5["q10_log_ratio"]):.2f}',
        "bt_q90": f'{math.exp(model5["q90_log_ratio"]):.2f}',
        "bt_within20": pct(model5["within_20pct"], 0),
        "bt_1y_model": pct(backtest["by_horizon"][0]["model"]["median_abs_pct_error"]),
        "bt_1y_last": pct(backtest["by_horizon"][0]["last_year"]["median_abs_pct_error"]),
        "first_year": results[STATES[0][0]]["adu"]["first_year"],
        "last_year": results[STATES[0][0]]["adu"]["first_year"] + assumptions["meta"]["horizon_years"] - 1,
    }


def zoning_rows(results):
    rows = []
    for code, name in STATES:
        for key in ("adu", "missing_middle"):
            z = results[code][key].get("zoning")
            if z:
                rows.append((name, SHORT[key], pct(z["already_allowed"], 0), r10(z["without_central"]),
                             r10(results[code][key]["central"]),
                             f'{100 * (results[code][key]["central"] / z["without_central"] - 1):+.0f}%'))
    return rows


def results_table(results, show_share=True):
    head = ["Reform"] + [n for _, n in STATES]
    rows = []
    for key, short, _ in SCENARIOS:
        cells = [short]
        for code, _ in STATES:
            e = results[code][key]
            cells.append(f'<b>{r10(e["central"])}</b><br><span class="small">{rng(e)}</span>'
                         + (f'<br><span class="small">{pct(share(e))} of baseline</span>' if show_share else ""))
        rows.append(cells)
    base = ["<i>Baseline, current rules</i>"]
    for code, _ in STATES:
        e = results[code]["adu"]
        base.append(f'<i>{r10(e["baseline_central"])}</i><br><span class="small">'
                    f'{r10(e["baseline_low"])} to {r10(e["baseline_high"])}</span>')
    rows.append(base)
    return table(head, rows)


# ---------------------------------------------------------------- 1. Model & Assumptions Overview

def model_overview(results, stress, backtest, baseline_model, assumptions, ontology, everyone):
    f = facts(results, stress, backtest, assumptions)
    studies = {s["id"]: s for s in ontology["studies"]}
    yrs = f'{f["first_year"]}-{f["last_year"]}'
    b = []
    b.append(f"""
<h1>State Housing Policy Lab: Model and Assumptions Overview</h1>
<p class="sub">Housing Data and Technology Innovation Challenge · source code and data pipeline:
<a href="{REPO_URL}">{REPO_URL}</a> · every number in this document is generated from the model by
<code>scripts/build_submission_docs.py</code></p>

<h2>1. Purpose and scope</h2>
<p class="lead">The model estimates how many additional homes each of the challenge's five benchmark reforms would
add in a U.S. state over five years ({yrs}), compared with a baseline in which current rules stay in place.
It works for all 50 states and DC; this document uses Massachusetts, New Hampshire, Vermont and Washington as
worked examples.</p>
<ul>
<li><b>Baseline:</b> housing units authorized by building permit each year under current rules, forecast for every
county by a statistical model fitted to 2010-2025 Census data and summed to the state.</li>
<li><b>Reforms:</b> the additional permits from each reform, as a low / central / high range with a sensitivity
ranking, plus the construction starts and completed homes those permits produce by year.</li>
<li><b>Scenarios modeled:</b> all five benchmarks: (1) accessory dwelling units, (2) missing middle (2-6 units),
(3) transit-oriented density, (4) parking requirement reduction, (5) a 50% development fee reduction.</li>
<li><b>Out of scope:</b> prices, rents, affordability, displacement and fiscal effects. The model counts homes,
not who lives in them.</li>
</ul>

<h2>2. Intended users and how they use it</h2>
<ul>
<li><b>State legislators and staff</b> comparing reforms before a session: the web tool shows each reform's
five-year range for their state, in plain words, with what moves the answer most.</li>
<li><b>Housing agencies and analysts</b> who need to check or change the work: every assumption is one line in
<code>agents/assumptions/scenarios.json</code> with its source, and the model reruns in seconds.</li>
<li><b>Advocates and researchers</b> who want the evidence: an expert panel answers questions from 77
catalogued studies and cites them. It never produces the numbers; it calls the model.</li>
</ul>
<p>Three ways in, all from the same engine: the web tool (<code>scripts/start.sh</code>, also one click in GitHub
Codespaces), the command line (<code>housing-model --state VT</code>), and an MCP server for AI assistants.</p>

<h2>3. Outcome measure and why</h2>
<p>The headline outcome is <b>housing units authorized by building permit</b>, the Census Building Permits Survey
definition. Permits are published every year for every county on one consistent definition and are in the public
domain, so the baseline can be fitted and back-tested against actual outcomes. Starts and completions have no
state-level series, so the model derives them from permits with Census timing curves (section 6.4) and reports
all three. A permit is an approval, not a home: some multifamily permits never start, and homes permitted late in
the window finish after it.</p>
""")

    # Data
    data_rows = [
        ("Census Building Permits Survey", "County and state, 2010-2025", "Baseline: permits by building type",
         "Imputed-estimate columns; counties must sum exactly to the state file or the build fails; 108 non-issuing counties added with zero", "census-building-permits-survey.md"),
        ("Census Population Estimates", "Vintages 2020 and 2025; towns 2024", "Population, net migration, ADU base, zoning coverage",
         "States and counties only; county sums checked within 0.1% of state", "census-population-estimates.md"),
        ("American Community Survey 5-year", "2020-2024, table B25024", "County exposure weights (housing mix)",
         "Estimates only; 1-unit detached and 5+ unit shares; margins of error dropped", "acs.md"),
        ("FHFA House Price Index", "County annual, 2010-2025", "Baseline predictor (price growth)",
         "FIPS normalized; gaps filled with state-year, then national-year mean", "fhfa-hpi.md"),
        ("U.S. Treasury yield curve", "Daily, 2010-2025", "Baseline predictor (10-year rate)",
         "Annual average of daily 10-year yields; archive overlaps must agree", "treasury-yield-curve.md"),
        ("Census Survey of Construction", "Start rates 2015-2026; build times 2015-2025", "Permit → start → completion curves",
         "Most revised monthly sheet; lags followed per cohort; convolution; checked against published completions", "census-survey-of-construction.md"),
        ("Census TIGER / Gazetteer", "2024", "Land area and county boundaries for the zoning atlases",
         "Land area to acres; point-in-polygon county assignment", "census-tiger-line.md"),
        ("Zoning atlases: HI, MT, VT (MIT); MA (no stated terms, disclosed)", "2023-24 rules", "Where ADUs and duplexes are already allowed",
         "Pinned commit + SHA-256; overlays and duplicates dropped; area-weighted shares by county; only aggregates committed", "zoning-atlas-*.md"),
    ]
    b.append(f"""
<h2>4. Data sources and cleaning</h2>
<p>Every dataset is public domain or openly licensed, except one disclosed exception, and is downloaded by a
committed script that pins the URL and checks a SHA-256 checksum. Raw files are never committed; CI rebuilds every
derived table from source and fails if anything changes. Each source has a provenance file in
<code>research/data/</code> listing publisher, version, access date, license, cleaning steps and limitations.</p>
{table(["Dataset", "Vintage", "Used for", "Main cleaning steps", "Provenance"],
       [(esc(a), esc(v), esc(u), esc(c), f"<code>{esc(p)}</code>") for a, v, u, c, p in data_rows],
       aligns=["l"] * 5)}
<div class="box small"><b>License disclosure.</b> The Massachusetts Zoning Atlas 2023 (Suffolk University Law School
team, compiled by the Mercatus Center) states no license or terms of use. The team uses it under the Challenge Team's
conditions of 2026-11-24: it is disclosed, fetched only from mercatus.org (never zoningatlas.org), only aggregate
tables are committed, and it is separable. Building with <code>--no-default-features</code> drops it, and Massachusetts
then uses the no-atlas estimate. The Hawaii, Montana and Vermont atlases are MIT-licensed GitHub copies.</div>
<p class="small">Sources evaluated and rejected for license reasons (HUD USPS vacancy, Microsoft and Google building
footprints, Wharton WRLURI, zoningatlas.org downloads, transit stop feeds of unclear license) are listed in
<code>research/data/README.md</code> with the gap each leaves.</p>
""")

    # Methodology: baseline
    coef = {k: (baseline_model["single"]["coefficients"][k], baseline_model["multi"]["coefficients"][k])
            for k in baseline_model["features"]}
    labels = {
        "log_permits_lag1": "log permits, last year",
        "log_permits_lag2_3": "log permits, 2-3 years ago (average)",
        "log_population_lag1": "log population, last year",
        "net_migration_pct_lag1": "net migration, % of population",
        "price_change_10pct_lag1": "house-price change (per 10 points)",
        "treasury_10y_pct": "10-year Treasury yield (per point)",
        "treasury_10y_change_pct": "change in Treasury yield (per point)",
    }
    fy = baseline_model["fit_years"]
    b.append(f"""
<h2>5. Methodology overview</h2>
{flow_diagram()}
<p>The model has two layers. A <b>statistical baseline</b> forecasts each county's permits under current rules. A
transparent <b>reform layer</b> scales that baseline by factors anchored to published studies, adjusted for each
county's exposure to the reform and, where zoning atlases exist, for how much of the reform is already legal.
Every step is computed per county and summed to the state.</p>

<h2>6. Equations and logic</h2>
<h3>6.1 Baseline: county permit model</h3>
<p>Permits are counts, so the model is a log-linear count regression estimated by Poisson pseudo-maximum likelihood,
fitted separately for 1-unit buildings and buildings with 2+ units, on {fy[0]}-{fy[1]} county-years. For county
<i>c</i> in year <i>t</i>:</p>
<pre>log E[permits c,t] = b1 log(1 + permits c,t-1)
                   + b2 log(1 + mean permits c,t-2..t-3)
                   + b3 log population c,t-1
                   + b4 net migration % c,t-1
                   + b5 house-price change c,t-1
                   + b6 10-year Treasury t  + b7 change in Treasury t
                   + region intercept + state effect + county effect</pre>
<ul>
<li><b>Partial pooling:</b> state and county effects shrink toward their region and state, by an amount estimated
from the data, so a county with a short or noisy history borrows from similar places.</li>
<li><b>Why Poisson for the mean:</b> negative binomial weights discount large counties and overstated national
five-year totals by 14-68% in the back-test. Poisson pseudo-likelihood keeps fitted totals equal to observed totals,
which a statewide forecast needs.</li>
<li><b>Forecast:</b> from 2025, each year's predictions feed the next year's lags. Conditions hold at their recent
level (Treasury at its 2025 average; each county's net migration and price growth at 2023-2025 averages). Users can
shift them.</li>
</ul>
{table(["Term", "1-unit", "2+ units"], [(esc(labels[k]), f"{v[0]:.3f}", f"{v[1]:.3f}") for k, v in coef.items()])}

<h3>6.2 Reform layer</h3>
<p>For each county <i>c</i> and year <i>y</i>, the reform's base is population ÷ 100,000 for ADUs, or the county's
baseline forecast for the other four. It is multiplied by an <b>exposure weight</b>: the county's share of homes of
the type the reform touches, divided by the U.S. share, bounded to 0.25-2.5 (ACS B25024). ADUs and missing middle
use the single-family detached share; transit-oriented density and parking use the share in 5+ unit buildings; fees
use 1.</p>
<pre>B[y] = Σ over counties c of  base_c[y] × weight_c × headroom_c      (effective base)

ADUs            = B[y] × ADU rate per 100k × (1 − legalization share) × impl × ramp[y]
Missing middle  = B[y] × missing-middle uplift × impl × ramp[y]
Transit (TOD)   = B[y] × share near transit × uplift near transit × impl × ramp[y]
Parking         = B[y] × parking uplift × impl × ramp[y]
Fees            = B[y] × fee-cut uplift × ramp[y]       (statewide cut: no impl share)

impl = implementation share;  five-year effect = Σ over y = 1..5</pre>

<h3>6.3 Current zoning (ADUs and missing middle in MA, HI, MT and VT)</h3>
<p>A reform adds less where the housing type is already legal. Where a zoning atlas exists:</p>
<pre>already_c  = (share of county population the atlas covers)
             × (share of single-family land where the type is allowed by right)
headroom_c = 1 − already_c × (1 − residual)
residual   = 0% / 25% / 50%  (low / central / high)</pre>
<p>The residual is the share of the effect that still happens on already-allowed land, because the benchmarks go
further than "allowed by right" (600 sq ft detached ADUs with no parking; up to six units). Uncovered land, other
states and scenarios 3-5 keep headroom 1.</p>
{table(["State", "Reform", "Already allowed", "Central without atlas", "Central with atlas", "Change"],
       zoning_rows(results), aligns=["l", "l", "r", "r", "r", "r"])}

<h3>6.4 Permits, starts and completions</h3>
<p>Census Survey of Construction files give, by region and building size, the share of each month's permits that
start in each later month, and how long construction takes. Convolving the two and averaging permit cohorts
2015-2024 gives the share of a year's permits that start and finish in each following year. Applied to actual
regional permits, the curves reproduce Census's published completions for 2019-2025 at 0.94-1.01 of the actual
total. ADUs use the 1-unit curves, missing middle the 2-4 unit curves, TOD the 5+ curves, and parking and fees the
state's forecast mix. About a quarter of multifamily permits never start.</p>
""")

    # Scenario definitions
    defs = "".join(f'<li><b>{esc(s["label"])}.</b> {esc(s["benchmark"])}</li>' for s in assumptions["scenarios"])
    b.append(f"""
<h2>7. Scenario definitions</h2>
<p>The benchmarks are modeled as the challenge handbook defines them:</p>
<ol>{defs}</ol>
<p>Transit-oriented density needs a definition of major transit stops; the model does not yet have licensed stop
locations, so it uses a placeholder share of permits near transit (section 8). Scenarios are estimated separately
and <b>must not be added</b>: parking and transit reforms overlap, and density limits interact.</p>
""")

    # Assumptions table
    arows = []
    cited = []

    def fmt_v(v, unit):
        if isinstance(v, list):
            return "/".join(f"{100 * x:.0f}" for x in v) + "%"
        if "share" in unit or unit == "percent":
            return f"{100 * v:.0f}%"
        return f"{v:g}"

    def add(p, who):
        arows.append((esc(who), esc(p["label"]),
                      f'{fmt_v(p["low_case"], p["unit"])} / <b>{fmt_v(p["central"], p["unit"])}</b> / '
                      f'{fmt_v(p["high_case"], p["unit"])}',
                      esc(p["basis"]), esc(p["rationale"])))
        cited.extend(p.get("sources", []))

    for s in assumptions["scenarios"]:
        for p in s["params"].values():
            add(p, SHORT[s["id"]])
    for k, p in assumptions["shared"].items():
        if isinstance(p, dict) and "low_case" in p:
            add(p, "All reforms")
    add(assumptions["shared"]["zoning"]["already_allowed_residual"], "ADUs, missing middle (zoning)")
    exp = assumptions["shared"]["exposure"]
    arows.append(("All reforms", "County exposure weight bounds", f'{exp["min"]}-{exp["max"]}', "assumption",
                  esc(exp["rationale"])))
    b.append(f"""
<h2>8. Assumptions</h2>
<p>Every assumption has a low, central and high value, a basis (study, challenge rule or team assumption), its
source studies and a rationale, all in <code>agents/assumptions/scenarios.json</code>. Changing a value there
changes every output; no code change is needed. Tests check that every assumption is ordered low → high effect and
that every source id exists in the evidence ontology. Values marked "assumption" are judgment calls anchored to
the cited studies, not estimates from them, and are the first to revisit.</p>
{table(["Reform", "Assumption", "Low / central / high", "Basis", "Rationale"], arows, aligns=["l"] * 5)}
""")

    # Results
    b.append(f"""
<h2>9. Results for the four example states</h2>
<p>Additional units authorized by permit over {yrs}, central estimate with low-high range, and as a share of the
five-year baseline. The baseline row gives total permits under current rules.</p>
{results_table(results)}
<div class="charts">{range_charts(results)}</div>
<p class="caption">Dot: central estimate as a share of the state's five-year baseline. Line: low to high
range.{clip_note(results)}</p>
<p>Completions within the window are lower than permits, by more for multifamily reforms: for example,
Washington's central transit-oriented density estimate is {r10(results["WA"]["tod"]["central"])} permits but
{r10(results["WA"]["tod"]["completed_central"])} completed homes by {f["last_year"]}.</p>

<h3>Every state</h3>
<p>The model runs the same way for all {len(everyone) - 1} states and DC. The chart and table summarize every state's
central estimate as a share of its own baseline; the appendix lists each state. Zoning atlases adjust the ADU and
missing-middle estimates in {len([1 for _, _, r in everyone if zoned(r)])} of them
({", ".join(n for _, n, r in everyone if zoned(r))}).</p>
<figure class="strip">{strip_chart(everyone, width=700, row_h=40, font=11)}</figure>
<p class="caption">Each dot is one state's central five-year estimate as a share of its baseline; the highest
state is labeled. Blue: the four example states.</p>
{spread_table(everyone)}
""")

    # Sensitivity
    srows_ma = []
    for key, short, _ in SCENARIOS:
        e = results["MA"][key]
        top = e["sensitivity"][0]
        srows_ma.append((short, esc(top["label"]), f'{r10(top["low"])} to {r10(top["high"])}', r10(e["central"])))
    same_top = all(results[c][k]["sensitivity"][0]["assumption"] == results["MA"][k]["sensitivity"][0]["assumption"]
                   for c, _ in STATES for k, _, _ in SCENARIOS)
    top_note = ("The same assumption leads in all four example states" if same_top
                else "In Massachusetts the leading assumption is")
    st_rows = []
    for code, name in STATES:
        e, s = results[code]["adu"], stress[code]["adu"]
        st_rows.append((name, r10(e["baseline_central"]), r10(s["baseline_central"]),
                        f'{100 * (s["baseline_central"] / e["baseline_central"] - 1):+.0f}%',
                        r10(results[code]["parking"]["central"]), r10(stress[code]["parking"]["central"])))
    b.append(f"""
<h2>10. Ranges and sensitivity</h2>
<ul>
<li><b>Range:</b> the low estimate combines every low-case value and the high estimate every high-case value. It is
deliberately wide, because it compounds the uncertainties.</li>
<li><b>Sensitivity:</b> each assumption is swung from low to high with the others at central, and results are
ranked by how much they move the answer. The web tool shows this ranking for every reform.</li>
<li><b>Baseline range:</b> the 10th-90th percentile of actual ÷ forecast in the back-test, ×{f["bt_q10"]} to
×{f["bt_q90"]} the central forecast. It leans upward because the model has tended to run low.</li>
</ul>
<h3>Most influential assumption, by reform (Massachusetts)</h3>
{table(["Reform", "Assumption that moves it most", "Swing (others central)", "Central"], srows_ma,
       aligns=["l", "l", "r", "r"])}
<p>{top_note}{" (and in every other state)" if same_top_driver(everyone) else ""}: the reform's headline response rate (ADU rate, missing-middle
uplift, uplift near transit, parking uplift, fee-cut uplift). These are the values with the weakest direct
evidence for a statewide U.S. reform, and they are where better state data would help most.</p>
<h3>Economic conditions</h3>
<p>Users can shift interest rates, migration and price growth. If the 10-year Treasury runs
{STRESS["rate_shift"]:g} point higher and net migration is {STRESS["migration"]:.0%} of its recent level:</p>
{table(["State", "Baseline", "Worse economy", "Change", "Parking reform", "Parking, worse economy"], st_rows)}
<p>Every reform except ADUs scales with the baseline, so a weaker economy shrinks their effects too.</p>
""")

    # Validation
    b.append(f"""
<h2>11. Validation</h2>
<p>For every start year {f["bt_origins"]}, the baseline model was refitted using only data available that year and
asked to forecast the next one to five years. Every year {f["bt_years"]} was forecast before the model saw it:
{f["bt_n"]:,} state forecasts in all, compared with permits actually issued and with two simple rules.</p>
{table(["Five-year state totals", "County model", "Repeat last year", "Repeat 5-year average"],
       [("Median error", f["bt_5y_model"], f["bt_5y_last"], f["bt_5y_avg"]),
        ("Forecasts scored", f["bt_5y_n"], f["bt_5y_n"], f["bt_5y_n"])])}
<ul>
<li>Over five years the model is about as accurate as repeating last year and much better than the five-year
average; {f["bt_within20"]} of five-year state totals were within 20% of actual.</li>
<li>One year ahead, repeating last year is slightly better ({f["bt_1y_last"]} vs. {f["bt_1y_model"]}), because
permits change little from year to year. The model's value is that it responds to rates, migration and prices,
works county by county, and gives the reforms a base that moves with conditions.</li>
<li>COVID-affected forecasts (made from or for 2020-2021) can be left out in the web tool; without them the model
ties repeating last year three years ahead and is ahead at four and five.</li>
<li>CI reruns the fit and the back-test on every change and fails if any number differs from the committed
results. Rust unit tests and the pipeline's Python tests check the formulas, the county-to-state sums, timing
curves that account for every permit, and that completions never exceed starts or starts exceed permits.</li>
</ul>
<p>The reform effects cannot be back-tested the same way: none of the five benchmarks has been enacted statewide
with five years of follow-up in the data. Their ranges come from the studies instead.</p>
""")

    # Limitations
    b.append(f"""
<h2>12. Limitations: what the model cannot tell you</h2>
<ul>
<li><b>Reform effects aren't forecasts.</b> The baseline is a tested forecast; the reform effects apply results
observed elsewhere, mostly in large cities, California and New Zealand.</li>
<li><b>Response rates aren't state-specific.</b> County weights capture where a state's housing is exposed;
how strongly it responds still comes from other places' studies.</li>
<li><b>Zoning is in four states, for two reforms.</b> Elsewhere the model can't tell whether a state already
allows a reform, so states that already do will see less than estimated. The atlases are 2023-24: Massachusetts's
2025 by-right ADU law is not reflected (its ADU estimate is an upper bound), and Vermont's Act 47 duplex rule isn't
fully visible in town bylaws (its missing-middle estimate is probably high).</li>
<li><b>Transit-oriented density rests on a placeholder</b> for the share of permits near major transit, until
stop locations with a clear license are added.</li>
<li><b>County, not parcel.</b> The weights are a proxy for exposure, not parcel-level eligibility or capacity.</li>
<li><b>Coarse economics.</b> No construction-cost or employment series yet; the rate effect rests on one national
series.</li>
<li><b>Regional timing.</b> Construction curves are by Census region, not state.</li>
<li><b>Don't add scenarios together;</b> they overlap and interact.</li>
<li><b>No prices, rents or affordability.</b></li>
</ul>

<h2>13. Reproducibility and responsible AI use</h2>
<ul>
<li>One command builds and runs everything (<code>scripts/start.sh</code>); GitHub Codespaces needs no install.
The scenario model, baseline and back-test are deterministic and use no language model.</li>
<li>Apache-2.0 license; CycloneDX SBOMs checked against lockfiles in CI; CodeQL, Dependabot and secret scanning on.</li>
<li>The optional expert panel uses Apache-2.0 open-weight models (gpt-oss) and is off by default. An automatic check
flags any number in an answer that no model tool produced. AI coding assistance is logged in
<code>AI_DISCLOSURE.md</code>.</li>
</ul>
""")

    # References
    refs = []
    for sid in dict.fromkeys(cited):
        s = studies.get(sid)
        if not s:
            continue
        authors = s["authors"] if isinstance(s["authors"], str) else ", ".join(s["authors"])
        refs.append(f'<li><span class="mono">{esc(sid)}</span>: {esc(authors)} ({esc(s["year"])}). '
                    f'<a href="{esc(s["url"])}">{esc(s["title"])}</a>. {esc(s.get("venue", ""))}</li>')
    b.append(f"""
<h2>Appendix: every state</h2>
<p class="small">Additional units permitted over {yrs}, central estimate, with the share of the state's five-year
baseline in grey. Low-high ranges for any state: <code>housing-model --state XX</code> or the web tool. Bold: the
four example states. †: ADU and missing-middle estimates adjusted by a zoning atlas. Don't add across a row.</p>
{appendix_table(everyone)}
""")
    b.append(f'<h2>References cited by the assumptions</h2><ol class="small">{"".join(refs)}</ol>')
    return doc("Model and Assumptions Overview", "".join(b))


# ---------------------------------------------------------------- 2. Policy Scenario Comparison

def every_state_text(everyone):
    sp, first = spread(everyone), ranks_first(everyone)
    n = len(everyone)
    lead = max(first, key=first.get)
    others = [f"{SHORT[k].lower() if k != 'adu' else 'ADUs'} in {v}" for k, v in first.items() if v and k != lead]
    zoned_names = [name for _, name, r in everyone if zoned(r)]
    return (f"<p>The pattern is similar nationally. {SHORT[lead] if lead != 'adu' else 'ADUs'} add the most in "
            f"{first[lead]} of the {n - 1} states and DC" + (f" ({', '.join(others)})" if others else "") +
            f". The median state would gain {pct(sp['adu'][0])} more permitted homes from ADUs, "
            f"{pct(sp['missing_middle'][0])} from missing middle and {pct(sp['tod'][0])} from transit-oriented "
            f"density. Results differ by state mainly with the housing mix: reforms aimed at single-family lots add "
            f"more where detached homes dominate, and transit and parking reforms add more where apartments do. "
            f"Zoning data lowers the ADU and missing-middle estimates in {', '.join(zoned_names)}.</p>")


def policy_comparison(results, stress, backtest, assumptions, everyone):
    f = facts(results, stress, backtest, assumptions)
    yrs = f'{f["first_year"]}-{f["last_year"]}'

    def best(code):
        return max(SCENARIOS, key=lambda s: results[code][s[0]]["central"])[1]

    ma, vt = results["MA"], results["VT"]
    plain = {
        "adu": "Lets every single-family lot add a backyard or attached home of at least 600 sq ft, with no extra parking.",
        "missing_middle": "Allows duplexes up to six-unit buildings, three stories, where only single-family homes are allowed now.",
        "tod": "Allows taller, denser buildings near major transit stops.",
        "parking": "Removes or lowers the number of parking spaces new housing must include.",
        "fees": "Halves the roughly $50,000 per home that builders pay in local development fees.",
    }
    rows = []
    for key, short, _ in SCENARIOS:
        lo = min(share(results[c][key], "central") for c, _ in STATES)
        hi = max(share(results[c][key], "central") for c, _ in STATES)
        rows.append((f"<b>{short}</b>", esc(plain[key]),
                     f"{pct(lo)} in all four" if pct(lo) == pct(hi) else f"{pct(lo)} to {pct(hi)}"))
    body = f"""
<h1>Five housing reforms, four states: what each would add</h1>
<p class="sub">Policy Scenario Comparison · State Housing Policy Lab · estimates for {yrs} from the team's open
model (<a href="{REPO_URL}">{REPO_URL}</a>)</p>

<div class="box"><b>Bottom line.</b> Each reform adds homes, but none on its own is large compared with what each
state already builds. Allowing ADUs adds the most in all four states, about
{pct(min(share(results[c]["adu"]) for c, _ in STATES), 0)}-{pct(max(share(results[c]["adu"]) for c, _ in STATES), 0)}
more permitted homes over five years in the central case. The others add under 4% each. Where a state already
allows a housing type, legalizing it again adds much less: Vermont already allows ADUs by right on most
single-family land, which cuts its ADU estimate from {r10(vt["adu"]["zoning"]["without_central"])} to
{r10(vt["adu"]["central"])} homes.</div>

<h2>What we compared</h2>
<p>For each state we first forecast how many homes would be permitted over the next five years if nothing changes
(the baseline). We then estimate how many <i>more</i> each reform would add, using what happened where similar
reforms were passed. Every estimate is a range: the low end assumes weak take-up and patchy local implementation;
the high end assumes strong take-up everywhere.</p>
{table(["Reform", "What it does", "Added homes, % of baseline (central, across the 4 states)"], rows,
       aligns=["l", "l", "r"])}

<h2>Results by state</h2>
<p>Additional homes permitted over five years: central estimate and the range. The charts show each as a share
of the baseline.</p>
{results_table(results, show_share=False)}
<div class="charts">{range_charts(results)}</div>
<p class="caption">Dot: central estimate as a share of the state's five-year baseline. Line: the range from low to
high.{clip_note(results)}</p>

<h2>What the results mean for policy</h2>
<ul>
<li><b>ADUs are the largest single lever in all four states</b> because they apply to every single-family lot and
small builders and homeowners can act quickly. The caution: a state that already allows ADUs will see far less.
Massachusetts legalized ADUs by right in 2025, after the zoning data we use, so its
{r10(ma["adu"]["central"])}-home estimate is an upper bound.</li>
<li><b>Missing middle comes second in all four states,</b> largest in New Hampshire and Washington
({pct(share(results["NH"]["missing_middle"]))} and {pct(share(results["WA"]["missing_middle"]))} of baseline).
Small multi-unit buildings take longer to build, so fewer are finished within five years.</li>
<li><b>Transit-oriented density adds the least here</b> (central {pct(min(share(results[c]["tod"]) for c, _ in STATES))}-{pct(max(share(results[c]["tod"]) for c, _ in STATES))}),
because only a share of building happens near major transit (the model assumes
{pct(assumptions["scenarios"][2]["params"]["tod_share_near_transit"]["central"], 0)} until licensed stop data is
added) and because studies of Chicago and Los Angeles found little short-run effect. Its range reaches zero.</li>
<li><b>Parking and fee reductions each add under 2%.</b> They make more projects pencil out rather than opening
new land, so they work best alongside reforms that do.</li>
<li><b>The economy matters as much as policy.</b> If interest rates were {STRESS["rate_shift"]:g} point higher and
in-migration halved, Massachusetts's baseline would fall from {r10(ma["adu"]["baseline_central"])} to
{r10(stress["MA"]["adu"]["baseline_central"])} permits, and every reform except ADUs would shrink with it.</li>
</ul>

<div class="keep"><h2>Across all 50 states and DC</h2>
{every_state_text(everyone)}
<figure class="strip">{strip_chart(everyone, width=700, row_h=40, font=11)}</figure>
<p class="caption">Each dot is one state's central estimate as a share of its baseline; the highest state is
labeled. Blue: the four example states. Every state's numbers are in the Model and Assumptions Overview.</p></div>

<h2>How to read these numbers</h2>
<ul>
<li><b>Don't add the reforms together.</b> They overlap: parking and transit reforms affect many of the same
projects. A package adds less than the sum of its parts.</li>
<li><b>A permit is not a finished home.</b> Some apartment permits never start, and homes permitted late in the
five years finish after it. Massachusetts's central ADU estimate of {r10(ma["adu"]["central"])} permits means about
{r10(ma["adu"]["completed_central"])} completed homes by {f["last_year"]}.</li>
<li><b>The ranges are wide on purpose.</b> The biggest uncertainty in every case is how strongly builders respond.
For ADUs in Massachusetts, that one number moves the central estimate between
{r10(ma["adu"]["sensitivity"][0]["low"])} and {r10(ma["adu"]["sensitivity"][0]["high"])}.</li>
<li><b>How reliable is the baseline?</b> Tested on {f["bt_years"]}, the model's five-year state totals missed by
a median {f["bt_5y_model"]}, against {f["bt_5y_avg"]} for simply repeating the past five years.</li>
<li><b>What it can't say:</b> effects on prices, rents or who can afford the new homes, and parcel-by-parcel
detail. Zoning data covers ADUs and missing middle in Massachusetts, Vermont, Hawaii and Montana, not yet New
Hampshire, Washington or other states.</li>
</ul>
<p class="small">Data: U.S. Census Bureau (building permits, population, American Community Survey, Survey of
Construction), FHFA, U.S. Treasury; Vermont, Hawaii and Montana Zoning Atlases (MIT); Massachusetts Zoning Atlas 2023 (Mercatus Center
compilation, no stated license, used under the challenge organizers' conditions). Methods and every assumption:
Model and Assumptions Overview.</p>
"""
    return doc("Policy Scenario Comparison", body)


# ---------------------------------------------------------------- 3. Slide deck

DECK_CSS = f"""
@page {{ size: 13.333in 7.5in; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: {FONT}; color: {INK}; }}
.slide {{ width: 13.333in; height: 7.5in; padding: 0.55in 0.7in 0.45in; break-after: page; position: relative;
          overflow: hidden; display: flex; flex-direction: column; }}
.slide:last-child {{ break-after: auto; }}
h1 {{ font-size: 40pt; margin: 0 0 14pt; line-height: 1.1; }}
h2 {{ font-size: 26pt; margin: 0 0 14pt; line-height: 1.15; }}
p, li {{ font-size: 20pt; line-height: 1.4; }}
ul {{ margin: 0; padding-left: 26pt; }} li {{ margin-bottom: 12pt; }}
.cols li, .cols p {{ font-size: 18pt; }}
.kicker {{ color: {BLUE}; font-weight: 600; font-size: 13pt; letter-spacing: 0.04em; text-transform: uppercase;
           margin-bottom: 6pt; }}
.muted {{ color: {MUTED}; }}
.foot {{ position: absolute; bottom: 0.25in; left: 0.7in; right: 0.7in; font-size: 10pt; color: {MUTED};
         display: flex; justify-content: space-between; }}
.cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.45in; flex: 1; min-height: 0; }}
.cols3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 0.3in; }}
.grid4 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 4pt 0.5in; }}
.grid4 svg {{ width: 100%; height: auto; }}
figure {{ margin: 0; }} figure.strip svg {{ width: 100%; height: auto; }}
.stat {{ border: 1px solid #ddd; border-radius: 8px; padding: 14pt 16pt; }}
.stat b {{ display: block; font-size: 34pt; line-height: 1.1; }}
.stat span {{ font-size: 16pt; color: {MUTED}; }}
table {{ border-collapse: collapse; width: 100%; font-size: 16pt; }}
th {{ text-align: left; border-bottom: 2px solid {INK}; padding: 5pt 8pt; }}
td {{ border-bottom: 1px solid {GRID}; padding: 5pt 8pt; vertical-align: top; }}
.r {{ text-align: right; font-variant-numeric: tabular-nums; }}
.small {{ font-size: 10.5pt; color: {MUTED}; }}
img.fit {{ max-width: 100%; max-height: 4.9in; object-fit: contain; border: 1px solid #e3e3e3; border-radius: 6px; }}
pre {{ font-family: ui-monospace, Menlo, monospace; font-size: 15pt; background: #f5f5f5; padding: 10pt 12pt;
       white-space: pre-wrap; margin: 6pt 0; }}
.flow {{ display: flex; gap: 6pt; align-items: stretch; margin: 10pt 0 18pt; }}
.flow .step {{ flex: 1; border: 1px solid #c9c9c9; border-radius: 8px; padding: 12pt; font-size: 14pt; }}
.flow .step b {{ display: block; font-size: 17pt; margin-bottom: 6pt; }}
.flow .arrow {{ align-self: center; color: {MUTED}; font-size: 22pt; }}
.box {{ border-left: 4px solid {BLUE}; background: #f3f7fd; padding: 12pt 16pt; font-size: 18pt; margin-top: 16pt; }}
"""


def deck(results, stress, backtest, baseline_model, assumptions, ontology, everyone):
    f = facts(results, stress, backtest, assumptions)
    yrs = f'{f["first_year"]}-{f["last_year"]}'
    slides = []

    def slide(kicker, title, inner):
        slides.append(f'<section class="slide"><div class="kicker">{esc(kicker)}</div><h2>{title}</h2>{inner}'
                      f'<div class="foot"><span>State Housing Policy Lab</span><span>{{n}}</span></div></section>')

    slides.append(f"""<section class="slide" style="justify-content:center">
<div class="kicker">Housing Data and Technology Innovation Challenge</div>
<h1>State Housing Policy Lab</h1>
<p style="font-size:22pt;max-width:10in">How many more homes would five housing reforms add in a state over five years,
and how sure can we be?</p>
<p class="muted" style="font-size:14pt;margin-top:24pt">All 50 states and DC · open data · open source (Apache-2.0)<br>
{REPO_URL}</p></section>""")

    slide("The answer in one slide", "Each reform adds homes; none alone changes the picture",
          f"""<ul>
<li>Across all {len(everyone) - 1} states and DC, ADUs add the most in {ranks_first(everyone)["adu"]}.
In the four example states: about
{pct(min(share(results[c]["adu"]) for c, _ in STATES), 0)}-{pct(max(share(results[c]["adu"]) for c, _ in STATES), 0)}
more permitted homes over five years (central).</li>
<li>Missing middle, parking and fee reforms add under 4% each; transit-oriented density about 1% or less.</li>
<li>Where a type is already legal, legalizing it again adds little: Vermont's ADU estimate falls from
{r10(results["VT"]["adu"]["zoning"]["without_central"])} to {r10(results["VT"]["adu"]["central"])} once its zoning is counted.</li>
<li>Every number comes with a range, the assumption that moves it most, and the studies behind it.</li>
</ul>""")

    slide("What we built", "A working tool, a tested model, and an evidence panel",
          f"""<div class="cols"><div><ul>
<li><b>Web tool:</b> pick a state, see the baseline and all five reforms with ranges, by year, in plain words.</li>
<li><b>County model:</b> forecasts permits for every county and sums to the state.</li>
<li><b>Evidence panel:</b> AI experts answer questions from {len(ontology["studies"])} catalogued studies,
but never make up numbers: they call the model.</li>
<li><b>One click to run</b> in GitHub Codespaces, or <code>scripts/start.sh</code>.</li>
</ul></div><div><img class="fit" src="../demo/housing-web-screenshot.png" alt="Web tool: a reform's detail view"></div></div>""")

    slide("Outcome", "We count permits, then follow them to finished homes",
          f"""<div class="cols3">
<div class="stat"><b>Permits</b><span>Census publishes them yearly for every county, on one definition, in the public
domain. So we can fit and test a forecast.</span></div>
<div class="stat"><b>Starts</b><span>Census timing curves give how many permits start construction, and when.
About a quarter of apartment permits never start.</span></div>
<div class="stat"><b>Completions</b><span>Homes finished within the five years. Late permits finish after the window,
so completions are always lower.</span></div></div>
<div class="box">Five-year horizon, {yrs}. Baseline = current rules, recent economic conditions continue.</div>""")

    slide("Method", "How a reform estimate is built", flow_diagram() +
          """<ul><li>Every step is per county, then summed to the state.</li>
<li>Reform factors come from published studies, each with a low, central and high value.</li>
<li>Counties with more of the affected housing type get more of the effect.</li></ul>""")

    slide("Baseline", "A county permit model, fitted on 2010-2025 Census data",
          """<pre>log E[permits] = past permits (1 and 2-3 years) + population + net migration
               + house-price change + 10-year Treasury + change in Treasury
               + region + state + county effects (partially pooled)</pre>
<ul><li>Fitted separately for single-family and 2+ unit buildings.</li>
<li>Poisson pseudo-likelihood keeps state totals right; negative binomial overstated them by 14% to 68%.</li>
<li>Users can test a worse economy: higher rates, less migration, slower prices.</li></ul>""")

    slide("Validation", f"Tested on {f['bt_n']:,} state forecasts made before the data existed",
          f"""<div class="cols"><div>
<table><tr><th>Five-year state totals</th><th class="r">Median miss</th></tr>
<tr><td>Our county model</td><td class="r"><b>{f["bt_5y_model"]}</b></td></tr>
<tr><td>Repeat last year</td><td class="r">{f["bt_5y_last"]}</td></tr>
<tr><td>Repeat the 5-year average</td><td class="r">{f["bt_5y_avg"]}</td></tr></table>
<ul style="margin-top:12pt"><li>Refitted for each start year {f["bt_origins"]} with only the data available then.</li>
<li>Tends to run low, so the range leans up: ×{f["bt_q10"]} to ×{f["bt_q90"]}.</li></ul></div>
<div><img class="fit" src="../screenshots/02-backtest-forecasts.png" alt="Back-test chart in the web tool"></div></div>""")

    rows = "".join(f'<tr><td><b>{esc(s["label"].split(": ", 1)[-1])}</b></td><td>{esc(s["benchmark"])}</td></tr>'
                   for s in assumptions["scenarios"])
    slide("Scenarios", "All five benchmark reforms, as the handbook defines them",
          f'<table style="font-size:15pt">{rows}</table>')

    slide("Current zoning", "Zoning atlases show how much is already legal",
          """<div class="cols"><div><img class="fit" src="../zoning/status-quo-by-state.svg" alt="Share of single-family land where ADUs, duplexes and 4+ units are allowed by right"></div>
<div><ul><li>Four state atlases: Massachusetts, Hawaii, Montana, Vermont.</li>
<li>For each county: share of single-family land where ADUs or duplexes are already allowed by right.</li>
<li>The reform's effect there is cut to a residual (0-50%), because the benchmarks go further than "allowed".</li>
<li>Only aggregates are stored; every atlas is fetched from source and checksummed.</li></ul></div></div>""")

    slide("Current zoning", "Counting existing zoning lowers the estimates a lot",
          f"""<div class="cols"><div><img class="fit" src="../zoning/model-before-after.svg" alt="ADU and missing-middle estimates with and without the zoning atlas"></div>
<div><ul>
<li>The more a state already allows, the more the estimate falls: Vermont allows ADUs by right on
{pct(results["VT"]["adu"]["zoning"]["already_allowed"], 0)} of its base, Massachusetts on
{pct(results["MA"]["adu"]["zoning"]["already_allowed"], 0)}.</li>
<li>Without zoning data, a model credits a reform for homes that are already legal to build.</li>
<li>Massachusetts's 2025 ADU law came after its atlas, so its ADU estimate is still an upper bound.</li>
</ul></div></div>""")

    slide("Results", "Four example states: added homes as a share of the baseline",
          f'<div class="grid4">{"".join(range_chart(results[c], n, 520) for c, n in STATES)}</div>'
          f'<p class="small" style="margin-top:2pt">Dot: central estimate. Line: low-high range.{clip_note(results)}</p>')

    trs = ""
    for key, short, _ in SCENARIOS:
        trs += f"<tr><td>{short}</td>" + "".join(
            f'<td class="r"><b>{r10(results[c][key]["central"])}</b><br><span class="small">{rng(results[c][key])}</span></td>'
            for c, _ in STATES) + "</tr>"
    trs += "<tr><td><i>Baseline</i></td>" + "".join(
        f'<td class="r"><i>{r10(results[c]["adu"]["baseline_central"])}</i></td>' for c, _ in STATES) + "</tr>"
    slide("Results", f"Additional homes permitted, {yrs}",
          f'<table><tr><th>Reform</th>{"".join(f"<th class=r>{n}</th>" for _, n in STATES)}</tr>{trs}</table>'
          '<p class="small">Central estimate, with low-high range. Don\'t add rows: reforms overlap.</p>')

    first = ranks_first(everyone)
    slide("Every state", f"A similar pattern across all {len(everyone) - 1} states and DC",
          f'<figure class="strip">{strip_chart(everyone, width=1150, row_h=62, font=15)}</figure>'
          f'<p class="small">Each dot is one state\'s central five-year estimate as a share of its baseline. ADUs add '
          f'the most in {first["adu"]} of the {len(everyone) - 1} states and DC. Every state is in the Model and Assumptions Overview.</p>')

    zs = [(c, n, r) for c, n, r in everyone if zoned(r)]
    ztr = "".join(f"<tr><td>{short}</td>" + "".join(
        f'<td class="r"><b>{r10(r[key]["central"])}</b><br><span class="small">{pct(share(r[key]))}</span></td>'
        for _, _, r in zs) + "</tr>" for key, short, _ in SCENARIOS)
    ztr += "<tr><td><i>Baseline</i></td>" + "".join(
        f'<td class="r"><i>{r10(r["adu"]["baseline_central"])}</i></td>' for _, _, r in zs) + "</tr>"
    slide("Zoning states", "The four states with zoning data: all five reforms",
          f'<table><tr><th>Reform</th>{"".join(f"<th class=r>{n}</th>" for _, n, _ in zs)}</tr>{ztr}</table>'
          '<p class="small">Central five-year permits and share of baseline. ADU and missing-middle estimates count '
          'current zoning; the other three reforms don\'t use it.</p>')

    ma = results["MA"]["adu"]
    sens = "".join(f'<tr><td>{esc(s["label"])}</td><td class="r">{r10(s["low"])} to {r10(s["high"])}</td></tr>'
                   for s in ma["sensitivity"])
    slide("Sensitivity", "What moves the answer most: Massachusetts ADUs",
          f"""<table><tr><th>Assumption (swung low → high, others central)</th><th class="r">Five-year permits</th></tr>{sens}</table>
<div class="box">Central {r10(ma["central"])}. {"In every state and reform" if same_top_driver(everyone) else "In Massachusetts"},
the biggest driver is how strongly builders respond: the number with the weakest evidence for a statewide U.S.
reform.</div>""")

    st = "".join(f'<tr><td>{n}</td><td class="r">{r10(results[c]["adu"]["baseline_central"])}</td>'
                 f'<td class="r">{r10(stress[c]["adu"]["baseline_central"])}</td>'
                 f'<td class="r">{100 * (stress[c]["adu"]["baseline_central"] / results[c]["adu"]["baseline_central"] - 1):+.0f}%</td></tr>'
                 for c, n in STATES)
    slide("Sensitivity", "A worse economy moves the baseline as much as any reform",
          f"""<table><tr><th>State</th><th class="r">Baseline permits</th><th class="r">Rates +{STRESS["rate_shift"]:g} pt, migration ×{STRESS["migration"]:g}</th><th class="r">Change</th></tr>{st}</table>
<p style="margin-top:12pt">Four of the five reforms scale with the baseline, so they shrink in a downturn too.</p>""")

    wa = results["WA"]["tod"]
    years = [wa["first_year"] + i for i in range(len(wa["added"]["permits"]))]
    yrows = "".join(f'<tr><td>{lbl}</td>' + "".join(f'<td class="r">{r10(v)}</td>' for v in wa["added"][k])
                    + f'<td class="r"><b>{r10(sum(wa["added"][k]))}</b></td></tr>'
                    for k, lbl in (("permits", "Permits"), ("starts", "Construction starts"), ("completions", "Completed homes")))
    slide("Timing", "Permits are not homes", f"""<p style="margin:0 0 8pt">Washington, transit-oriented density:
added homes by year (central)</p>
<table><tr><th></th>{"".join(f'<th class="r">{y}</th>' for y in years)}<th class="r">Five years</th></tr>{yrows}</table>
<ul style="margin-top:18pt"><li>Apartment buildings take two to three years to finish, and about a quarter of
permits never start, so most late permits finish after {f["last_year"]}.</li>
<li>Census timing curves by region and building size reproduce published completions 2019-2025 at
0.94-1.01 of actual.</li></ul>""")

    slide("Limits", "What the model cannot tell you", """<ul>
<li>Reform effects apply results from other places; they are not state-specific yet.</li>
<li>Zoning data covers four states and two reforms; elsewhere, already-legal reforms are overstated.</li>
<li>Transit-oriented density uses a placeholder for homes near transit until licensed stop data is available.</li>
<li>County, not parcel. No prices, rents or affordability.</li>
<li>Scenarios must not be added together.</li></ul>""")

    slide("Transparency", "Every number can be traced and rerun", """<ul>
<li>All data public domain or openly licensed (one disclosed exception), fetched by scripts with checksums.</li>
<li>Every assumption in one file, with basis, sources and rationale; tests enforce the formulas.</li>
<li>CI rebuilds every derived table, refits the model and reruns the back-test on each change.</li>
<li>Apache-2.0; SBOMs, CodeQL, Dependabot and secret scanning; AI use logged.</li>
<li>The AI panel never produces numbers; an automatic check flags any it didn't get from the model.</li></ul>""")

    slide("Next", "Where this goes next", """<ul>
<li>Parcel-level capacity in a pilot state, to replace the assumed zoning residual with measured room to build.</li>
<li>Transit stops with a clear license, to define major stops and replace the TOD placeholder.</li>
<li>Zoning atlases for New Hampshire and Washington, once their terms are confirmed in writing.</li>
<li>State-specific response rates from zoning stringency and past reforms.</li></ul>""")

    slide("Try it", "Run it yourself", f"""<pre>git clone {REPO_URL}.git
cd housingturnoutchallenge
scripts/start.sh            # then open http://127.0.0.1:8787

cargo run --release --manifest-path agents/Cargo.toml --bin housing-model -- --state VT</pre>
<p>Or open it in GitHub Codespaces from the README: no install.</p>
<p class="muted">Documents: Model and Assumptions Overview · Policy Scenario Comparison (docs/submission/)</p>""")

    html = "".join(s.replace("{n}", str(i + 1)) for i, s in enumerate(slides))
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>State Housing Policy Lab</title>'
            f'<style>{DECK_CSS}</style></head><body>\n{html}\n</body></html>\n')


# ---------------------------------------------------------------- PDF

def find_chrome():
    for c in [os.environ.get("CHROME"), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
              shutil.which("chrome")]:
        if c and Path(c).exists():
            return c
    sys.exit("Chrome or Chromium not found; set CHROME, or use --html-only")


def pdf_pages(path):
    return len(re.findall(rb"/Type\s*/Page(?![s\w])", path.read_bytes()))


def print_pdf(chrome, html_path):
    pdf = html_path.with_suffix(".pdf")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                    f"--print-to-pdf={pdf}", html_path.as_uri()], check=True, capture_output=True)
    pages = pdf_pages(pdf)
    limit = PAGE_LIMITS[html_path.stem]
    print(f"{pdf.relative_to(ROOT)}: {pages} pages (limit {limit})")
    if pages > limit:
        sys.exit(f"{pdf.name} has {pages} pages; the limit is {limit}")


def main():
    html_only = "--html-only" in sys.argv
    data = load()
    results, stress, backtest, baseline_model, assumptions, ontology, everyone = data
    OUT.mkdir(parents=True, exist_ok=True)
    docs = {
        "model-and-assumptions": model_overview(*data),
        "policy-scenario-comparison": policy_comparison(results, stress, backtest, assumptions, everyone),
        "slide-deck": deck(*data),
    }
    for name, html in docs.items():
        (OUT / f"{name}.html").write_text(html)
    if not html_only:
        chrome = find_chrome()
        for name in docs:
            print_pdf(chrome, OUT / f"{name}.html")


if __name__ == "__main__":
    main()
