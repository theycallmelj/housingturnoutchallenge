#!/usr/bin/env python3
"""Build the challenge's written deliverables from the model (standard library only).

Writes three documents to docs/submission/, each as HTML (the source) and PDF:

* model-and-assumptions.{html,pdf}       Model & Assumptions Overview (rules §7a: max 25 pages)
* policy-scenario-comparison.{html,pdf}  Policy Scenario Comparison, non-technical (max 4 pages)
* slide-deck.{html,pdf}                  Slide deck (max 30 slides, PDF)

They cover the tool's four states (Massachusetts, New Hampshire, Vermont,
Washington) and four reforms. Every result is read from the scenario model
(`housing-model --json`), the back-test, the fitted baseline, the assumptions
file, the ontology and the transit-access table, so the documents can't drift
from the model.

The prose is written for an 8th-grade reader. The script measures each
document's Flesch-Kincaid grade level (body text only: paragraphs, list items
and slide bullets, not tables, formulas or captions) and fails above
MAX_GRADE.

    python3 scripts/build_submission_docs.py              # HTML + PDF (needs Chrome or Chromium)
    python3 scripts/build_submission_docs.py --html-only  # HTML only (CI checks it matches)
"""

import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
from html import escape, unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "submission"
MODEL_BIN = ROOT / "agents" / "target" / "release" / "housing-model"
REPO_URL = "https://github.com/theycallmelj/housingturnoutchallenge"

STATES = [("MA", "Massachusetts"), ("NH", "New Hampshire"), ("VT", "Vermont"), ("WA", "Washington")]
SCENARIOS = [
    ("adu", "ADUs", "Accessory dwelling units (ADUs)"),
    ("missing_middle", "Missing middle", "Missing middle housing (2 to 6 homes)"),
    ("tod", "Transit-oriented density", "Transit-oriented density"),
    ("parking", "Parking", "Parking requirement reduction"),
]
SHORT = {k: s for k, s, _ in SCENARIOS}
LONG = {k: l for k, _, l in SCENARIOS}
STRESS = {"rate_shift": 1.0, "migration": 0.5}
PAGE_LIMITS = {"model-and-assumptions": 25, "policy-scenario-comparison": 4, "slide-deck": 30}
MAX_GRADE = 8.5


# ---------------------------------------------------------------- inputs

def build_model():
    """Build housing-model with default features (a no-op when current), so the
    documents never come from a stale binary or one missing a data source."""
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path", str(ROOT / "agents" / "Cargo.toml"),
                    "--bin", "housing-model"], check=True)


def run_model(state, extra=()):
    out = subprocess.run([str(MODEL_BIN), "--state", state, "--json", *extra],
                         check=True, capture_output=True, text=True).stdout
    return {e["scenario"]: e for e in json.loads(out)}


def transit_shares():
    with open(ROOT / "data/derived/transit_access_states.csv") as fh:
        return {r["abbr"]: float(r["share_near_major_stop"]) for r in csv.DictReader(fh)}


def load():
    build_model()
    results = {code: run_model(code) for code, _ in STATES}
    stress = {code: run_model(code, ["--rate-shift", str(STRESS["rate_shift"]),
                                     "--migration", str(STRESS["migration"])]) for code, _ in STATES}
    return {
        "results": results, "stress": stress, "transit": transit_shares(),
        "backtest": json.loads((ROOT / "data/derived/backtest.json").read_text()),
        "baseline_model": json.loads((ROOT / "data/derived/baseline_model.json").read_text()),
        "assumptions": json.loads((ROOT / "agents/assumptions/scenarios.json").read_text()),
        "ontology": json.loads((ROOT / "ontology/housing-ontology.json").read_text()),
    }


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


# ---------------------------------------------------------------- reading level

def syllables(word: str) -> int:
    """Vowel-group estimate of English syllables (the usual Flesch-Kincaid heuristic)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 1  # a number or symbol
    count = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not w.endswith(("le", "ee")) and count > 1:
        count -= 1
    return max(1, count)


def body_text(html: str) -> str:
    """Paragraphs, list items and slide bullets, without tables, formulas,
    captions or small print: the running text a reader reads."""
    html = re.sub(r"<(table|pre|svg|figure|style|h1|h2|h3|h4)\b.*?</\1>", " ", html, flags=re.S)
    html = re.sub(r'<p class="(caption|small|sub)[^"]*".*?</p>', " ", html, flags=re.S)
    html = re.sub(r'<ol class="small refs">.*?</ol>', " ", html, flags=re.S)
    parts = re.findall(r"<(?:p|li)\b[^>]*>(.*?)</(?:p|li)>", html, flags=re.S)
    text = " ".join(re.sub(r"<[^>]+>", " ", p) for p in parts)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def fk_grade(text: str) -> float:
    """Flesch-Kincaid grade level: 0.39 (words/sentences) + 11.8 (syllables/words) - 15.59."""
    sentences = max(1, len(re.findall(r"[.!?](\s|$)", text)))
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'’,.%$-]*", text)
    words = [w.strip(".,") for w in words if w.strip(".,")]
    if not words:
        return 0.0
    syl = sum(syllables(w) for w in words)
    return 0.39 * len(words) / sentences + 11.8 * syl / len(words) - 15.59


# ---------------------------------------------------------------- charts
BLUE, INK, MUTED, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"
FONT = '-apple-system, "Segoe UI", Helvetica, Arial, sans-serif'


def range_chart(e_by_scn, title, width=460, x_max=0.30):
    """One state's reforms: central share of baseline (dot) and low-high range (line)."""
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
        clip = " ▸" if hi > x_max else ""
        parts.append(f'<text x="{max(x(hi), x(c)) + 8:.1f}" y="{cy + 4:.1f}" font-size="11" fill="{INK}">'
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


def flow_diagram():
    steps = [
        ("Public data", "Census permits and population, housing mix, prices, interest rates, zoning atlases, transit stops"),
        ("Baseline", "Each county's permits for 2026-2030 if the rules stay the same"),
        ("Reform", "County base × how much the reform touches the county × room left by zoning × study-based factors"),
        ("Timing", "Permits → construction starts → finished homes"),
        ("State result", "Add up the counties: low, central and high, by year"),
    ]
    boxes = '<span class="arrow">→</span>'.join(
        f'<div class="step"><b>{esc(t)}</b><span>{esc(d)}</span></div>' for t, d in steps)
    return f'<div class="flow">{boxes}</div>'


# ---------------------------------------------------------------- shared facts

def facts(d):
    results, backtest, assumptions = d["results"], d["backtest"], d["assumptions"]
    m5 = backtest["five_year_totals"]
    model5 = m5["model"]
    first = results[STATES[0][0]]["adu"]["first_year"]
    last = first + assumptions["meta"]["horizon_years"] - 1
    return {
        "bt_n": backtest["forecasts_scored"],
        "bt_origins": f'{backtest["origins"][0]}-{backtest["origins"][-1]}',
        "bt_years": f'{backtest["tested_years"][0]}-{backtest["tested_years"][1]}',
        "bt_5y_model": pct(model5["median_abs_pct_error"]),
        "bt_5y_last": pct(m5["last_year"]["median_abs_pct_error"]),
        "bt_5y_avg": pct(m5["five_year_avg"]["median_abs_pct_error"]),
        "bt_q10": f'{math.exp(model5["q10_log_ratio"]):.2f}',
        "bt_q90": f'{math.exp(model5["q90_log_ratio"]):.2f}',
        "bt_within20": pct(model5["within_20pct"], 0),
        "first_year": first, "last_year": last, "yrs": f"{first}-{last}",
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
    base = ["<i>Baseline (today's rules)</i>"]
    for code, _ in STATES:
        e = results[code]["adu"]
        base.append(f'<i>{r10(e["baseline_central"])}</i><br><span class="small">'
                    f'{r10(e["baseline_low"])} to {r10(e["baseline_high"])}</span>')
    rows.append(base)
    return table(head, rows)


def leaders(results):
    """(states where ADUs add the most, {state: largest reform} for the others)."""
    adu_first, others = [], {}
    for code, name in STATES:
        top = max(SCENARIOS, key=lambda sc: results[code][sc[0]]["central"])[0]
        (adu_first.append(name) if top == "adu" else others.__setitem__(name, top))
    return adu_first, others


def list_names(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def leader_sentence(results):
    """Which reform adds the most where, from the model."""
    adu_first, others = leaders(results)
    out = f"ADUs add the most in {list_names(adu_first)}." if adu_first else ""
    for name, key in others.items():
        out += f" In {name}, {SHORT[key].lower()} adds the most, because ADUs are already legal on most of its land."
    return out.strip()


def top_driver(e):
    return e["sensitivity"][0]


# ---------------------------------------------------------------- CSS

DOC_CSS = f"""
@page {{ size: Letter; margin: 0.7in 0.75in 0.75in; }}
* {{ box-sizing: border-box; }}
body {{ font-family: {FONT}; color: {INK}; font-size: 10.5pt; line-height: 1.45; margin: 0; }}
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
.muted {{ color: {MUTED}; }}
a {{ color: #1a5fb4; text-decoration: none; }}
"""


def doc(title, body):
    return (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f'<style>{DOC_CSS}</style></head><body>\n{body}\n</body></html>\n')


SOURCES = [
    ("Census Building Permits Survey", "County permits by building type, 2010-2025: the baseline", "Public domain",
     "Kept the full estimates (reported plus filled-in values). Checked that counties add up to each state.", "census-building-permits-survey.md"),
    ("Census Population Estimates", "Population and migration by county; town populations for zoning coverage", "Public domain",
     "Joined two vintages. Checked that counties add up to each state within 0.1%.", "census-population-estimates.md"),
    ("American Community Survey", "Each county's housing mix (single-family vs. apartments)", "Public domain",
     "Used the 2020-2024 estimates; margins of error left out.", "acs.md"),
    ("FHFA House Price Index", "House-price growth in the baseline model", "Public domain",
     "Filled missing county years with the state's average.", "fhfa-hpi.md"),
    ("U.S. Treasury yields", "Interest rates in the baseline model", "Public domain",
     "Averaged daily 10-year yields by year.", "treasury-yield-curve.md"),
    ("Census Survey of Construction", "How long permits take to become finished homes", "Public domain",
     "Followed each month's permits through later months; checked against published completions.", "census-survey-of-construction.md"),
    ("Census TIGER/Gazetteer", "Land area and county lines for the zoning atlases", "Public domain",
     "Converted land area to acres.", "census-tiger-line.md"),
    ("Vermont Zoning Atlas", "Where ADUs and duplexes are already allowed", "MIT",
     "Dropped overlays and duplicate entries; matched districts to towns.", "zoning-atlas-vt.md"),
    ("Massachusetts Zoning Atlas 2023 (Mercatus Center)", "Same, for Massachusetts", "No license stated; used under the organizers' conditions",
     "Dropped retired districts; matched districts to towns. Only county totals are stored.", "zoning-atlas-ma.md"),
    ("New Hampshire Zoning Atlas (Saint Anselm College)", "Same, for New Hampshire", "No license stated; terms requested",
     "Counted village districts with their towns. Only county totals are stored.", "zoning-atlas-nh.md"),
    ("Washington State Zoning Atlas (WA Commerce)", "Same, for Washington", "Terms of use only; terms requested",
     "The server added up zone areas; no zone rows were downloaded.", "zoning-atlas-wa.md"),
    ("BTS National Transit Map", "Rail, light-rail and ferry stops", "CC BY 3.0 US (BTS); agency table says public domain",
     "Kept stops with those modes; no bus stops.", "national-transit-map.md"),
    ("Census 2020 centers of population", "Where people live, for distance to transit", "Public domain",
     "Counted a block group as near transit if its center is within half a mile of a stop.", "census-centers-of-population.md"),
]


# ---------------------------------------------------------------- 1. Model & Assumptions Overview

def model_overview(d):
    f = facts(d)
    results, stress, assumptions, ontology = d["results"], d["stress"], d["assumptions"], d["ontology"]
    studies = {s["id"]: s for s in ontology["studies"]}
    yrs = f["yrs"]
    wa_adu = results["WA"]["adu"]
    b = []
    b.append(f"""
<h1>State Housing Policy Lab: Model and Assumptions Overview</h1>
<p class="sub">Housing Data and Technology Innovation Challenge · code and data: <a href="{REPO_URL}">{REPO_URL}</a> ·
every number here comes from the model through <code>scripts/build_submission_docs.py</code></p>

<h2>1. Purpose and scope</h2>
<p class="lead">This tool asks a simple question. If a state passed a housing reform, how many more homes would get
building permits over the next five years ({yrs})? It compares each reform with keeping today's rules.</p>
<p>It covers four states: Massachusetts, New Hampshire, Vermont and Washington. These are the states where we have
data on current zoning and on where people live near transit. It covers four of the challenge's five reforms:</p>
<ul>
<li>accessory dwelling units (ADUs): a small second home on a single-family lot;</li>
<li>missing middle housing: 2 to 6 homes where only one is allowed today;</li>
<li>transit-oriented density: taller, denser buildings near train and ferry stops;</li>
<li>parking reduction: lower or no parking rules for new housing.</li>
</ul>
<p>We left out the fifth reform, a 50% cut in development fees. No one publishes good statewide data on what towns
charge. A fee estimate would rest only on a guess, so we chose not to make one. The challenge asks for at least
three reforms.</p>
<p>The tool counts homes. It does not say what happens to prices, rents or who can afford the new homes.</p>

<h2>2. Who should use it, and how</h2>
<ul>
<li><b>Lawmakers and their staff</b> can compare reforms for their state before a vote.</li>
<li><b>Housing agencies and analysts</b> can check the work, change an assumption and rerun it.</li>
<li><b>Advocates and researchers</b> can see the studies behind each number.</li>
</ul>
<p>Good uses: comparing reforms with each other, seeing which assumption matters most, and seeing how today's
zoning changes the answer. Poor uses: treating a number as a promise, adding reforms together, or using it for one
town. The tool works at the county and state level.</p>
<p>There are three ways to use it. The web app shows results and has an expert panel that answers questions.
The command line runs the model directly. An MCP server lets AI assistants call the model.</p>

<h2>3. What we measure</h2>
<p>The main result is <b>housing units with a building permit</b>. The Census counts these the same way every year
in every county, so we can test the model against what really happened. A permit is not a finished home. Some
permits never start, and homes permitted late in the five years finish after it. So the tool also shows
construction starts and finished homes for each year.</p>
""")

    b.append(f"""
<h2>4. Data sources and how we cleaned them</h2>
<p>Every dataset is downloaded by a script in the repository. The script names the exact web address and checks a
fingerprint (a checksum) of the file. Raw files are never stored in the repository. Each source has its own page in
<code>research/data/</code> with its license, cleaning steps and limits.</p>
{table(["Data", "Used for", "License", "Main cleaning steps", "Details"],
       [(esc(a), esc(u), esc(lic), esc(c), f"<code>{esc(p)}</code>") for a, u, lic, c, p in SOURCES],
       aligns=["l"] * 5)}
<div class="box"><p><b>License notes.</b> Three zoning atlases (Massachusetts, New Hampshire, Washington) don't
state an open license. The team uses them by its own decision, and each source's page says so. Massachusetts also
follows the organizers' written conditions. Each one can be switched off when the tool is built. Only county totals
are stored. The transit stop map uses CC BY 3.0 US, which asks for credit: "Source: U.S. Department of
Transportation, Bureau of Transportation Statistics, National Transit Map."</p></div>
""")

    coef = {k: (d["baseline_model"]["single"]["coefficients"][k], d["baseline_model"]["multi"]["coefficients"][k])
            for k in d["baseline_model"]["features"]}
    labels = {
        "log_permits_lag1": "permits last year (log)",
        "log_permits_lag2_3": "permits 2-3 years ago (log)",
        "log_population_lag1": "population (log)",
        "net_migration_pct_lag1": "people moving in, % of population",
        "price_change_10pct_lag1": "house-price change (per 10 points)",
        "treasury_10y_pct": "10-year Treasury rate (per point)",
        "treasury_10y_change_pct": "change in that rate (per point)",
    }
    fy = d["baseline_model"]["fit_years"]
    b.append(f"""
<h2>5. How the model works</h2>
{flow_diagram()}
<p>The model has two parts. First, it forecasts each county's permits if nothing changes. That is the baseline.
Second, it adds what each reform would change, using what happened in places that passed similar reforms. It does
this county by county and then adds up the counties.</p>

<h3>5.1 The baseline</h3>
<p>For each county and year, the model predicts permits from past permits, population, people moving in, house
prices and interest rates. It learned these links from {fy[0]}-{fy[1]} Census data for every county in the country.
Single-family homes and buildings with two or more units get separate models.</p>
<pre>log E[permits c,t] = b1 log(1 + permits c,t-1)
                   + b2 log(1 + mean permits c,t-2..t-3)
                   + b3 log population c,t-1 + b4 net migration % c,t-1
                   + b5 house-price change c,t-1
                   + b6 10-year Treasury t + b7 change in Treasury t
                   + region + state + county effects (partially pooled)</pre>
<p>Counties with little history borrow strength from similar counties. To forecast, each year's prediction feeds
into the next year. By default, recent conditions continue.</p>
{table(["Term", "1-unit", "2+ units"], [(esc(labels[k]), f"{v[0]:.3f}", f"{v[1]:.3f}") for k, v in coef.items()])}

<h3>5.2 Each reform</h3>
<p>Each reform starts from a county "base." That is the county's baseline permits, or its population for ADUs.
Three things scale it. The first is how much the reform touches the county. Counties with more single-family homes
get more of the ADU and missing-middle effect. The second is room left by today's zoning (5.3). The third is a set
of factors from studies. Each factor has a low, central and high value.</p>
<pre>added permits[y] = Σ over counties ( base[y] × weight × room left by zoning )
                   × study factors × share of towns that carry out the law × ramp-up[y]

ADUs            factors: ADU permits per 100,000 people
                         × (1 − share that legalize existing units)
Missing middle  factors: increase in total permits
Transit (TOD)   weight:  share of residents near a major stop
                factors: permits-to-residents ratio × increase near stops
Parking         weight:  share of homes in apartment buildings
                factors: increase in total permits</pre>

<h3>5.3 Today's zoning</h3>
<p>A reform adds less where the housing type is already allowed. Zoning atlases tell us how much single-family land
already allows ADUs or duplexes without a public hearing. The model lowers the reform's effect on that land. It keeps
part of the effect, called the "residual." That is because the challenge's reforms go further than today's rules.</p>
<pre>already allowed = (share of county residents the atlas covers)
                  × (share of single-family land where the type is allowed)
room left       = 1 − already allowed × (1 − residual)
residual        = 0% / 25% / 50%  (low / central / high)</pre>
{table(["State", "Reform", "Already allowed", "Without zoning data", "With zoning data", "Change"],
       zoning_rows(results), aligns=["l", "l", "r", "r", "r", "r"])}

<h3>5.4 Distance to transit</h3>
<p>For transit-oriented density, the model measures how many people live within half a mile of a rail, light-rail
or ferry stop. It uses Census population centers and the national map of transit stops. In Massachusetts,
{pct(d["transit"]["MA"], 0)} of people live that close. In Washington it is {pct(d["transit"]["WA"], 0)}. In New
Hampshire it is {pct(d["transit"]["NH"], 0)}, and in Vermont it is zero. A ratio (0.75, 1.0 or 1.5) allows for new
permits being more or less clustered near stops than people are today.</p>

<h3>5.5 From permits to finished homes</h3>
<p>Census data show how long permits take to start and finish. Small buildings usually finish within two years.
About a quarter of apartment permits never start. When we apply these timing curves to past permits, they match the
Census count of finished homes within 6% on average.</p>
""")

    defs = "".join(f'<li><b>{esc(LONG[s["id"]])}.</b> {esc(s["benchmark"])}</li>' for s in assumptions["scenarios"])
    b.append(f"""
<h2>6. Scenario definitions</h2>
<p>Each reform follows the challenge's benchmark:</p>
<ol class="small refs">{defs}</ol>
<p>The model estimates each reform on its own. Reforms overlap, so a package adds less than the sum of its parts.</p>
""")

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
                      f'{fmt_v(p["high_case"], p["unit"])}', esc(p["basis"]), esc(p["rationale"])))
        cited.extend(p.get("sources", []))

    for s in assumptions["scenarios"]:
        for k, p in s["params"].items():
            if s.get("measured") and k == s["measured"]["replaces"]:
                continue
            add(p, SHORT[s["id"]])
        if s.get("measured"):
            add(s["measured"]["param"], SHORT[s["id"]])
    for k, p in assumptions["shared"].items():
        if isinstance(p, dict) and "low_case" in p:
            add(p, "All reforms")
    add(assumptions["shared"]["zoning"]["already_allowed_residual"], "ADUs, missing middle")
    b.append(f"""
<h2>7. Core assumptions and why we chose them</h2>
<p>Every assumption has a low, central and high value, a reason, and the studies behind it. All of them live in
one file, <code>agents/assumptions/scenarios.json</code>. If you change a value there, every result changes. No code
change is needed. Values marked "assumption" are the team's judgment. They are based on the studies but not measured
by them, so they are the first ones to question.</p>
{table(["Reform", "Assumption", "Low / central / high", "Basis", "Why"], arows, aligns=["l"] * 5)}
""")

    b.append(f"""
<h2>8. Results for the four states</h2>
<p>These are the extra homes with permits over {yrs}, compared with today's rules. Each cell shows the central
estimate, the range and the share of the baseline.</p>
{results_table(results)}
<div class="charts">{range_charts(results)}</div>
<p class="caption">Dot: central estimate as a share of the state's baseline. Line: low to high range.{clip_note(results)}</p>
""")

    srows = []
    for code, name in STATES:
        for key, short, _ in SCENARIOS:
            e = results[code][key]
            s = top_driver(e)
            srows.append((name if key == "adu" else "", short, esc(s["label"]), f'{r10(s["low"])} to {r10(s["high"])}',
                          r10(e["central"])))
    st_rows = [(n, r10(results[c]["adu"]["baseline_central"]), r10(stress[c]["adu"]["baseline_central"]),
                f'{100 * (stress[c]["adu"]["baseline_central"] / results[c]["adu"]["baseline_central"] - 1):+.0f}%')
               for c, n in STATES]
    b.append(f"""
<h2>9. Sensitivity: what changes when inputs change</h2>
<p>We test each assumption by moving it from its low value to its high value. The others stay at their central
value. The table shows the one that moves each result the most.</p>
{table(["State", "Reform", "Assumption that matters most", "Result as it moves", "Central"], srows,
       aligns=["l", "l", "l", "r", "r"])}
<ul>
<li><b>How strongly builders respond</b> matters most in most cases. It is also the number with the weakest proof for
a whole U.S. state.</li>
<li><b>In Washington, the zoning residual matters most for ADUs.</b> Its zoning already allows ADUs on
{pct(wa_adu["zoning"]["already_allowed"], 0)} of the land the reform touches. So the key question is how much more a new
law adds where ADUs are already legal.</li>
<li><b>The range</b> uses every low value at once for the low end, and every high value for the high end. That makes
it wide on purpose.</li>
<li><b>The economy.</b> Suppose the 10-year Treasury rate rises one point and half as many people move in. Then the
baseline falls in every state.</li>
</ul>
{table(["State", "Baseline", "Worse economy", "Change"], st_rows)}
<p>Three of the four reforms grow or shrink with the baseline, so they shrink in a downturn too. ADUs don't, because
they grow with the number of people.</p>
""")

    b.append(f"""
<h2>10. How we tested the baseline</h2>
<p>We went back in time. For each start year from {f["bt_origins"]}, we refit the model with only the data known
then. It forecast the next one to five years. That makes {f["bt_n"]:,} state forecasts. We checked each one against
the permits that were really issued in {f["bt_years"]}.</p>
{table(["Five-year state totals", "Our model", "Repeat last year", "Repeat the 5-year average"],
       [("Typical miss (median)", f["bt_5y_model"], f["bt_5y_last"], f["bt_5y_avg"])])}
<p>Over five years, the model beats the five-year average and ties repeating last year. {f["bt_within20"]} of its
five-year totals landed within 20% of the real number. It has tended to run low, so the baseline range reaches
further up (×{f["bt_q90"]}) than down (×{f["bt_q10"]}). We can't test the reforms the same way. None of them has five
years of statewide results yet.</p>
""")

    b.append(f"""
<h2>11. Limits and edge cases</h2>
<ul>
<li><b>Reform effects aren't forecasts.</b> They use results from other places, mostly large cities, California and
New Zealand.</li>
<li><b>Responses aren't made for each state yet.</b> The model knows where each state's housing is. But how strongly
builders respond comes from other places.</li>
<li><b>Zoning data are from 2023-24.</b> Massachusetts made ADUs legal statewide in 2025, after its atlas, so its ADU
estimate is too high. Vermont's 2023 law (Act 47) requires duplexes where single-family homes are allowed. Town rules
don't fully show this yet, so its missing-middle estimate is probably high too.</li>
<li><b>Washington's atlas</b> leaves "homes per lot" blank for many zones. It has no data for Ferry County.</li>
<li><b>Transit means rail, light rail and ferry.</b> The stop map has no bus schedules, so busy bus lines don't count.
Amtrak isn't in it. That is why Vermont shows no transit effect.</li>
<li><b>Packages overlap.</b> The web app adds reforms together when you pick several. That total is an upper bound.</li>
<li><b>Custom settings aren't modeled.</b> Results use each reform's benchmark, even if you pick other options.</li>
<li><b>County, not parcel.</b> The tool can't say which lots will build.</li>
<li><b>No prices, rents or affordability.</b></li>
</ul>
""")

    refs = []
    for sid in dict.fromkeys(cited):
        s = studies.get(sid)
        if not s:
            continue
        authors = s["authors"] if isinstance(s["authors"], str) else ", ".join(s["authors"])
        refs.append(f'<li><span class="mono">{esc(sid)}</span>: {esc(authors)} ({esc(s["year"])}). '
                    f'<a href="{esc(s["url"])}">{esc(s["title"])}</a>. {esc(s.get("venue", ""))}</li>')
    b.append(f'<h2>References</h2><ol class="small refs">{"".join(refs)}</ol>')
    return doc("Model and Assumptions Overview", "".join(b))


# ---------------------------------------------------------------- 2. Policy Scenario Comparison

def policy_comparison(d):
    f = facts(d)
    results, stress, transit = d["results"], d["stress"], d["transit"]
    ma, nh, vt, wa = (results[c] for c in ("MA", "NH", "VT", "WA"))
    plain = {
        "adu": "Every single-family lot can add a small second home of at least 600 sq ft, with no extra parking.",
        "missing_middle": "2 to 6 homes, up to three stories, are allowed where only one home is allowed now.",
        "tod": "Taller, denser buildings are allowed near major transit stops.",
        "parking": "Rules on how much parking new housing must have are lowered or dropped.",
    }
    rows = []
    for key, short, _ in SCENARIOS:
        vals = [share(results[c][key]) for c, _ in STATES]
        rows.append((f"<b>{short}</b>", esc(plain[key]), f"{pct(min(vals))} to {pct(max(vals))}"))
    sens_rows = [(SHORT[k], esc(top_driver(ma[k])["label"]),
                  f'{r10(top_driver(ma[k])["low"])} to {r10(top_driver(ma[k])["high"])}')
                 for k, _, _ in SCENARIOS]
    body = f"""
<h1>Four housing reforms in four states: what each would add</h1>
<p class="sub">Policy Scenario Comparison · State Housing Policy Lab · estimates for {f["yrs"]} from the team's open
model (<a href="{REPO_URL}">{REPO_URL}</a>)</p>

<div class="box"><p><b>Bottom line.</b> Each reform adds homes, but none adds much compared with what each state
already builds. {leader_sentence(results)} The biggest reason states differ is today's zoning. Where a state already
allows a type of housing, a law that allows it again adds much less.</p></div>

<h2>What we compared</h2>
<p>For each state, we first forecast how many homes would get permits in the next five years if nothing changes.
That is the baseline. Then we estimate how many more each reform would add. We base this on places that passed
similar reforms. Every estimate is a range. The low end assumes weak interest and towns that are slow to act. The
high end assumes strong interest everywhere.</p>
<p>We studied four of the challenge's five reforms. We left out the 50% cut in development fees, because no one
publishes good statewide data on what towns charge.</p>
{table(["Reform", "What it does", "Added homes, % of baseline (central, across the 4 states)"], rows,
       aligns=["l", "l", "r"])}

<h2>Results by state</h2>
<p>These are the extra homes with permits over five years: the central estimate and the range.</p>
{results_table(results, show_share=False)}
<div class="charts">{range_charts(results)}</div>
<p class="caption">Dot: central estimate as a share of the state's baseline. Line: low to high range.{clip_note(results)}</p>

<h2>Why the results differ</h2>
<ul>
<li><b>Today's zoning.</b> Washington already allows ADUs on {pct(wa["adu"]["zoning"]["already_allowed"], 0)} of the land
an ADU law would touch. Vermont allows them on {pct(vt["adu"]["zoning"]["already_allowed"], 0)}, New Hampshire on
{pct(nh["adu"]["zoning"]["already_allowed"], 0)} and Massachusetts on {pct(ma["adu"]["zoning"]["already_allowed"], 0)}.
Counting this cut Washington's ADU estimate from {r10(wa["adu"]["zoning"]["without_central"])} to {r10(wa["adu"]["central"])}
homes. Massachusetts made ADUs legal in 2025, after its zoning data, so its {r10(ma["adu"]["central"])} is too high.</li>
<li><b>Distance to transit.</b> About {pct(transit["MA"], 0)} of people in Massachusetts live within half a mile of a
train, light-rail or ferry stop. In Washington it is {pct(transit["WA"], 0)}, and in New Hampshire {pct(transit["NH"], 0)}.
In Vermont it is zero. So transit-oriented density adds {r10(ma["tod"]["central"])} homes in Massachusetts and few
anywhere else.</li>
<li><b>Housing mix.</b> Parking rules matter most for apartment buildings. Massachusetts and Washington have more of
them, so a parking reform adds more there.</li>
<li><b>The size of the state.</b> Washington builds about {r10(wa["adu"]["baseline_central"])} homes in five years, and
Vermont about {r10(vt["adu"]["baseline_central"])}. So the same reform adds very different numbers of homes.</li>
</ul>

<h2>Which assumptions matter most</h2>
<p>In most cases, the biggest unknown is how strongly builders and owners respond. Here is Massachusetts:</p>
{table(["Reform", "Assumption that matters most", "Five-year result as it moves"], sens_rows, aligns=["l", "l", "r"])}
<p>Washington is different for ADUs. There, the key question is how much a new law adds where ADUs are already legal.
The economy matters too. Suppose interest rates rose one point and half as many people moved in. Then Massachusetts's
baseline would fall from {r10(ma["adu"]["baseline_central"])} to {r10(stress["MA"]["adu"]["baseline_central"])} permits.
Three of the four reforms would shrink with it.</p>

<h2>What the tool cannot tell you</h2>
<ul>
<li><b>Don't add the reforms together.</b> They overlap. A package adds less than the sum of its parts.</li>
<li><b>A permit is not a finished home.</b> Massachusetts's {r10(ma["adu"]["central"])} extra ADU permits mean about
{r10(ma["adu"]["completed_central"])} finished homes by {f["last_year"]}.</li>
<li><b>These are ranges, not promises.</b> We tested the baseline on {f["bt_years"]}. Its five-year totals missed by
{f["bt_5y_model"]} in a typical case.</li>
<li><b>It says nothing about prices, rents or who can afford the new homes.</b> It also says nothing about single
lots.</li>
<li><b>It only covers four states.</b> These are the ones where we have zoning and transit data.</li>
</ul>
<p class="small">Data: U.S. Census Bureau, FHFA, U.S. Treasury; Vermont Zoning Atlas (MIT); Massachusetts Zoning Atlas
2023 (Mercatus Center, no license stated, used under the organizers' conditions); New Hampshire Zoning Atlas (Saint
Anselm College) and Washington State Zoning Atlas (WA Commerce), no license stated, used by team decision; BTS National
Transit Map (CC BY 3.0 US). Methods and every assumption: Model and Assumptions Overview.</p>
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
.stat {{ border: 1px solid #ddd; border-radius: 8px; padding: 14pt 16pt; }}
.stat b {{ display: block; font-size: 34pt; line-height: 1.1; }}
.stat span {{ font-size: 16pt; color: {MUTED}; }}
table {{ border-collapse: collapse; width: 100%; font-size: 16pt; }}
th {{ text-align: left; border-bottom: 2px solid {INK}; padding: 5pt 8pt; }}
td {{ border-bottom: 1px solid {GRID}; padding: 5pt 8pt; vertical-align: top; }}
.r {{ text-align: right; font-variant-numeric: tabular-nums; }}
.small {{ font-size: 10.5pt; color: {MUTED}; }}
pre {{ font-family: ui-monospace, Menlo, monospace; font-size: 15pt; background: #f5f5f5; padding: 10pt 12pt;
       white-space: pre-wrap; margin: 6pt 0; }}
.flow {{ display: flex; gap: 6pt; align-items: stretch; margin: 10pt 0 18pt; }}
.flow .step {{ flex: 1; border: 1px solid #c9c9c9; border-radius: 8px; padding: 12pt; font-size: 14pt; }}
.flow .step b {{ display: block; font-size: 17pt; margin-bottom: 6pt; }}
.flow .arrow {{ align-self: center; color: {MUTED}; font-size: 22pt; }}
.box {{ border-left: 4px solid {BLUE}; background: #f3f7fd; padding: 12pt 16pt; font-size: 18pt; margin-top: 16pt; }}
"""


def deck(d):
    f = facts(d)
    results, stress, transit = d["results"], d["stress"], d["transit"]
    ma = results["MA"]
    slides = []

    def slide(kicker, title, inner):
        slides.append(f'<section class="slide"><div class="kicker">{esc(kicker)}</div><h2>{title}</h2>{inner}'
                      f'<div class="foot"><span>State Housing Policy Lab</span><span>{{n}}</span></div></section>')

    slides.append(f"""<section class="slide" style="justify-content:center">
<div class="kicker">Housing Data and Technology Innovation Challenge</div>
<h1>State Housing Policy Lab</h1>
<p style="font-size:22pt;max-width:10in">How many more homes would four housing reforms add in Massachusetts,
New Hampshire, Vermont and Washington over five years? And how sure can we be?</p>
<p class="muted" style="font-size:14pt;margin-top:24pt">Open data · open source (Apache-2.0) · {REPO_URL}</p></section>""")

    slide("The answer", "Each reform adds homes. None adds a lot on its own.", f"""<ul>
<li>{leader_sentence(results)}</li>
<li>Today's zoning explains most of the gap. Where ADUs are already legal, a new law adds less.</li>
<li>Transit-oriented density helps only where people live near rail or ferry. That is mostly Massachusetts.</li>
<li>Every number has a range, the assumption that moves it most, and the studies behind it.</li></ul>""")

    slide("What we built", "A working tool on real data", f"""<ul>
<li><b>Web app:</b> pick a state and turn reforms on and off. See the baseline, the added homes and the range.</li>
<li><b>County model:</b> it forecasts building permits for every county, then adds them up.</li>
<li><b>Expert panel:</b> AI experts answer questions from {len(d["ontology"]["studies"])} studies. They never make up
numbers. They ask the model.</li>
<li><b>Runs anywhere:</b> one click in GitHub Codespaces, on a laptop, or on AWS.</li></ul>""")

    slide("Scope", "Four states, four reforms", """<div class="cols"><div><ul>
<li>Massachusetts, New Hampshire, Vermont and Washington.</li>
<li>We have data on their zoning today and on who lives near transit.</li></ul></div>
<div><ul><li>ADUs, missing middle, transit-oriented density and parking.</li>
<li>We left out the 50% fee cut. No one publishes good statewide fee data.</li></ul></div></div>""")

    slide("Outcome", "We count permits, then follow them to finished homes", f"""<div class="cols3">
<div class="stat"><b>Permits</b><span>The Census counts them every year in every county. So we can test our forecasts.</span></div>
<div class="stat"><b>Starts</b><span>Some permits never start. About a quarter of apartment permits don't.</span></div>
<div class="stat"><b>Finished homes</b><span>Homes permitted late in the five years finish after it.</span></div></div>
<div class="box">Five years, {f["yrs"]}. The baseline keeps today's rules and recent economic conditions.</div>""")

    slide("Method", "How an estimate is built", flow_diagram() + """<ul>
<li>Every step runs county by county, then adds up to the state.</li>
<li>Each reform's effect comes from studies, with a low, central and high value.</li></ul>""")

    slide("Baseline", "A county permit model built on 2010-2025 Census data", """<ul>
<li>It predicts permits from past permits, population, people moving in, house prices and interest rates.</li>
<li>Single-family homes and apartment buildings have separate models.</li>
<li>Users can test a worse economy: higher rates or fewer people moving in.</li></ul>""")

    slide("Testing", f"Tested on {f['bt_n']:,} forecasts made before the data existed", f"""
<table><tr><th>Five-year state totals</th><th class="r">Typical miss</th></tr>
<tr><td>Our county model</td><td class="r"><b>{f["bt_5y_model"]}</b></td></tr>
<tr><td>Repeat last year</td><td class="r">{f["bt_5y_last"]}</td></tr>
<tr><td>Repeat the 5-year average</td><td class="r">{f["bt_5y_avg"]}</td></tr></table>
<ul style="margin-top:16pt"><li>We refit the model for each year from {f["bt_origins"]}. Each time, it used only the data known then.</li>
<li>It tends to run low, so the range reaches further up than down.</li></ul>""")

    zr = "".join(f'<tr><td>{a} · {b}</td><td class="r">{c}</td><td class="r">{dd}</td><td class="r">{e}</td></tr>'
                 for a, b, c, dd, e, g in zoning_rows(results))
    slide("Today's zoning", "What is already legal changes the answer", f"""
<table><tr><th>State · reform</th><th class="r">Already allowed</th><th class="r">Without zoning data</th><th class="r">With it</th></tr>{zr}</table>
<p class="small">Central five-year permits. "Already allowed" is the share of single-family land where the type is allowed without a hearing.</p>""")

    slide("Transit", "Who lives near rail or ferry", f"""<div class="cols3">
<div class="stat"><b>{pct(transit["MA"], 0)}</b><span>of people in Massachusetts live within half a mile of a stop</span></div>
<div class="stat"><b>{pct(transit["WA"], 0)}</b><span>in Washington</span></div>
<div class="stat"><b>{pct(transit["NH"], 0)} / {pct(transit["VT"], 0)}</b><span>in New Hampshire / Vermont</span></div></div>
<div class="box">So transit-oriented density adds {r10(ma["tod"]["central"])} homes in Massachusetts and few anywhere
else. Busy bus lines aren't counted. The stop map has no bus schedules.</div>""")

    slide("Results", "Added homes as a share of the baseline",
          f'<div class="grid4">{"".join(range_chart(results[c], n, 520) for c, n in STATES)}</div>'
          f'<p class="small" style="margin-top:2pt">Dot: central estimate. Line: low-high range.{clip_note(results)}</p>')

    trs = ""
    for key, short, _ in SCENARIOS:
        trs += f"<tr><td>{short}</td>" + "".join(
            f'<td class="r"><b>{r10(results[c][key]["central"])}</b><br><span class="small">{rng(results[c][key])}</span></td>'
            for c, _ in STATES) + "</tr>"
    trs += "<tr><td><i>Baseline</i></td>" + "".join(
        f'<td class="r"><i>{r10(results[c]["adu"]["baseline_central"])}</i></td>' for c, _ in STATES) + "</tr>"
    slide("Results", f"Extra homes with permits, {f['yrs']}",
          f'<table><tr><th>Reform</th>{"".join(f"<th class=r>{n}</th>" for _, n in STATES)}</tr>{trs}</table>'
          '<p class="small">Central estimate and range. Don\'t add rows: the reforms overlap.</p>')

    sens = "".join(f'<tr><td>{esc(s["label"])}</td><td class="r">{r10(s["low"])} to {r10(s["high"])}</td></tr>'
                   for s in ma["adu"]["sensitivity"])
    slide("What matters most", "Massachusetts ADUs: which assumption moves the answer",
          f"""<table><tr><th>Assumption (low to high, others central)</th><th class="r">Five-year permits</th></tr>{sens}</table>
<div class="box">How strongly people respond matters most in most cases. In Washington, the zoning residual matters
most for ADUs. That is because ADUs are already legal on most of its land.</div>""")

    st = "".join(f'<tr><td>{n}</td><td class="r">{r10(results[c]["adu"]["baseline_central"])}</td>'
                 f'<td class="r">{r10(stress[c]["adu"]["baseline_central"])}</td>'
                 f'<td class="r">{100 * (stress[c]["adu"]["baseline_central"] / results[c]["adu"]["baseline_central"] - 1):+.0f}%</td></tr>'
                 for c, n in STATES)
    slide("The economy", "A weaker economy moves the baseline as much as a reform",
          f"""<table><tr><th>State</th><th class="r">Baseline permits</th><th class="r">Rates +1 point, half the movers</th><th class="r">Change</th></tr>{st}</table>
<p style="margin-top:12pt">Three of the four reforms shrink along with the baseline.</p>""")

    slide("Timing", "A permit is not a home", f"""<ul>
<li>Massachusetts ADUs: {r10(ma["adu"]["central"])} extra permits become about {r10(ma["adu"]["completed_central"])}
finished homes by {f["last_year"]}.</li>
<li>Apartment buildings take two to three years. About a quarter of their permits never start.</li></ul>""")

    slide("Limits", "What the tool can't tell you", """<ul>
<li>Reform effects come from other places. They aren't made for each state yet.</li>
<li>Zoning data are from 2023-24. Massachusetts's 2025 ADU law isn't in them.</li>
<li>Transit means rail, light rail and ferry only.</li>
<li>Reforms overlap, so don't add them. No prices, rents or affordability.</li></ul>""")

    slide("Transparency", "Every number can be traced and rerun", """<ul>
<li>A script downloads and checks every dataset. Each one's license is written down.</li>
<li>Every assumption lives in one file, with its reason and sources.</li>
<li>Automatic checks rebuild the data, refit the model and rerun the tests on every change.</li>
<li>The AI panel never makes numbers. A check flags any it didn't get from the model.</li></ul>""")

    slide("Next", "Where this goes next", """<ul>
<li>Lot-by-lot data in one pilot state, to measure room to build instead of assuming it.</li>
<li>Bus schedules, so busy bus lines count as transit.</li>
<li>Written license terms for the New Hampshire and Washington atlases.</li>
<li>Responses made for each state.</li></ul>""")

    slide("Try it", "Run it yourself", f"""<pre>git clone {REPO_URL}.git
cd housingturnoutchallenge
scripts/start.sh            # then open http://127.0.0.1:8787</pre>
<p>Or open it in GitHub Codespaces from the README. Or put it on AWS with <code>scripts/aws/deploy.sh</code>.</p>""")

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
    d = load()
    OUT.mkdir(parents=True, exist_ok=True)
    docs = {
        "model-and-assumptions": model_overview(d),
        "policy-scenario-comparison": policy_comparison(d),
        "slide-deck": deck(d),
    }
    too_hard = []
    for name, html in docs.items():
        (OUT / f"{name}.html").write_text(html)
        grade = fk_grade(body_text(html))
        print(f"{name}: Flesch-Kincaid grade {grade:.1f} (limit {MAX_GRADE})")
        if grade > MAX_GRADE:
            too_hard.append(name)
    if too_hard:
        sys.exit(f"reading level above grade {MAX_GRADE}: {', '.join(too_hard)}")
    if not html_only:
        chrome = find_chrome()
        for name in docs:
            print_pdf(chrome, OUT / f"{name}.html")


if __name__ == "__main__":
    main()
