#!/usr/bin/env python3
"""Charts of the zoning-atlas status quo for the README and PRs (standard library only).

Reads the committed aggregates in data/derived/ and writes two SVGs to
docs/zoning/:

* status-quo-by-state.svg   MA, HI, MT and VT side by side: share of single-family
  land where ADUs, duplexes and 4+ unit buildings are allowed by right, and
  where the minimum lot is large
* ma-adu-by-county.svg      Massachusetts counties: how ADUs are treated on
  single-family land (by right, hearing, prohibited, not mentioned)

Colors are the dataviz reference palette (first four categorical slots,
validated for color-vision deficiency in light and dark). Light and dark
variants switch with prefers-color-scheme. Every bar carries a value label,
because three of the light colors are under 3:1 contrast on white.

    python3 scripts/plot_zoning_status_quo.py
"""

import csv
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DERIVED = ROOT / "data" / "derived"
OUT = ROOT / "docs" / "zoning"

STYLE = """
<style>
  .bg { fill: #ffffff; }
  text { font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; fill: #191919; }
  .title { font-size: 16px; font-weight: 600; }
  .sub, .axis, .note { font-size: 12px; fill: #666666; }
  .label { font-size: 13px; }
  .val { font-size: 12px; }
  .on-bar { fill: #191919; }
  .grid { stroke: #e6e6e6; stroke-width: 1; }
  .gap { stroke: #ffffff; stroke-width: 2; }
  .c1 { fill: #257de0; } .c2 { fill: #f47230; } .c3 { fill: #00b894; } .c4 { fill: #f2a600; }
  @media (prefers-color-scheme: dark) {
    .bg { fill: #191919; }
    text { fill: #efefef; }
    .sub, .axis, .note { fill: #9c9c9c; }
    .on-bar { fill: #191919; }
    .grid { stroke: #333333; }
    .gap { stroke: #191919; }
    .c1 { fill: #338ced; } .c2 { fill: #e76624; } .c3 { fill: #00a888; } .c4 { fill: #d28e05; }
  }
</style>"""


def bar(x, y, w, h, fill, round_end=True):
    """Horizontal bar anchored at x; only the data end (right) is rounded, 4px."""
    if w <= 0:
        return ""
    r = min(4, w / 2, h / 2) if round_end else 0
    return (f'<path d="M{x:.1f},{y:.1f} h{w - r:.1f} a{r},{r} 0 0 1 {r},{r} v{h - 2 * r:.1f} '
            f'a{r},{r} 0 0 1 -{r},{r} h-{w - r:.1f} z" class="{fill}"/>')


def pct(v):
    return f"{100 * v:.0f}%"


def read(name):
    return list(csv.DictReader(open(DERIVED / name)))


def by_state() -> str:
    states = [("MA", "Massachusetts (245 of 351 towns)", read("ma_zoning_state.csv")[0], "c1"),
              ("HI", "Hawaii (county-zoned land)", read("hi_zoning_state.csv")[0], "c2"),
              ("MT", "Montana (62 jurisdictions)", read("mt_zoning_state.csv")[0], "c3"),
              ("VT", "Vermont (200 of 256 towns)", read("vt_zoning_state.csv")[0], "c4")]
    measures = [
        ("ADUs allowed by right", lambda r: float(r["adu_allowed_of_sf"])),
        ("Duplexes allowed by right", lambda r: float(r["f2_allowed_of_sf"])),
        ("4+ unit buildings allowed by right", lambda r: float(r["f4_allowed_of_sf"])),
        ("Large minimum lot*", lambda r: float(r["minlot_ge_1ac_of_sf"] or r["minlot_large_of_sf"])),
    ]
    W, left, right, top, bh, gap, group_gap = 760, 150, 70, 116, 16, 2, 26
    plot_w = W - left - right
    H = top + len(measures) * (len(states) * (bh + gap) + group_gap + 18) + 40
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-labelledby="t d">', STYLE,
           '<title id="t">Zoning status quo by state</title>',
           '<desc id="d">Share of land where single-family homes are allowed on which ADUs, duplexes and 4+ unit '
           'buildings are allowed by right, and the share with a large minimum lot, for MA, HI, MT and VT.</desc>',
           f'<rect class="bg" width="{W}" height="{H}"/>',
           '<text class="title" x="20" y="30">What the zoning atlases show before any reform</text>',
           '<text class="sub" x="20" y="50">Share of land zoned for single-family homes, by area. '
           'Rules as of 2023 (MA, MT) and 2023-24 (HI, VT).</text>']
    for i, (code, name, _, color) in enumerate(states):  # legend: two rows of two
        lx, ly = 20 + 270 * (i % 2), 64 + 20 * (i // 2)
        out.append(f'<rect x="{lx}" y="{ly}" width="12" height="12" rx="2" class="{color}"/>'
                   f'<text class="axis" x="{lx + 18}" y="{ly + 10}">{escape(name)}</text>')
    y = top
    for label, get in measures:
        out.append(f'<text class="label" x="20" y="{y + 12}">{escape(label)}</text>')
        y += 20
        for x_tick in (0, 0.5, 1.0):
            gx = left + plot_w * x_tick
            out.append(f'<line class="grid" x1="{gx:.1f}" x2="{gx:.1f}" y1="{y - 2}" y2="{y + len(states) * (bh + gap)}"/>')
        for code, _, row, color in states:
            v = get(row)
            w = plot_w * v
            out.append(f'<text class="axis" x="{left - 10}" y="{y + bh - 4}" text-anchor="end">{code}</text>')
            out.append(bar(left, y, w, bh, color))
            out.append(f'<text class="val" x="{left + w + 6:.1f}" y="{y + bh - 4}">{pct(v)}</text>')
            y += bh + gap
        y += group_gap
    for x_tick in (0, 0.5, 1.0):
        out.append(f'<text class="axis" x="{left + plot_w * x_tick:.1f}" y="{y - 8}" text-anchor="middle">'
                   f'{pct(x_tick)}</text>')
    out.append(f'<text class="note" x="20" y="{H - 14}">*Large lot: at least 1 acre in MA and VT, 0.92 acre in HI, '
               '0.5 acre in MT (lot-size buckets differ). Not comparable across states.</text>')
    out.append("</svg>")
    return "\n".join(out)


def ma_counties() -> str:
    rows = [r for r in read("ma_zoning_counties.csv") if r["sf_acres"] and float(r["sf_acres"]) > 0]
    # Well-covered counties first, so a county described by a few towns doesn't lead the chart.
    covered = sorted((r for r in rows if float(r["pop_share_in_atlas"]) >= 0.5),
                     key=lambda r: -float(r["adu_allowed_of_sf"]))
    sparse = sorted((r for r in rows if float(r["pop_share_in_atlas"]) < 0.5),
                    key=lambda r: -float(r["adu_allowed_of_sf"]))
    groups = [("Counties where the atlas covers at least half the population", covered),
              ("Counties where it covers only a few towns (read with care)", sparse)]
    cats = [("allowed", "By right", "c1"), ("hearing", "Public hearing", "c2"),
            ("prohibited", "Prohibited", "c3"), ("nomention", "Not mentioned", "c4")]
    W, left, right, top, bh, step = 760, 250, 20, 96, 18, 26
    plot_w = W - left - right
    H = top + len(rows) * step + 2 * 30 + 60
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-labelledby="t d">', STYLE,
           '<title id="t">How Massachusetts counties treat ADUs</title>',
           '<desc id="d">For each county, the share of single-family land where ADUs are allowed by right, '
           'need a public hearing, are prohibited, or are not mentioned, in 2023.</desc>',
           f'<rect class="bg" width="{W}" height="{H}"/>',
           '<text class="title" x="20" y="30">Massachusetts: how ADUs were treated in 2023, by county</text>',
           '<text class="sub" x="20" y="50">Share of single-family land in the towns the atlas covers. '
           'Before the 2025 statewide ADU law.</text>']
    lx = 20
    for _, name, color in cats:
        out.append(f'<rect x="{lx}" y="64" width="12" height="12" rx="2" class="{color}"/>'
                   f'<text class="axis" x="{lx + 18}" y="74">{name}</text>')
        lx += 18 + 7.2 * len(name) + 24
    y = top
    for header, members in groups:
        out.append(f'<text class="sub" x="20" y="{y + 16}">{escape(header)}</text>')
        y += 30
        for r in members:
            y = county_bar(out, r, cats, y, left, plot_w, bh)
            y += step - bh
    out.append(f'<text class="note" x="20" y="{H - 30}">Boston and Nantucket are not in the atlas. '
               'Shares are of land area, not homes or parcels.</text>')
    out.append(f'<text class="note" x="20" y="{H - 12}">Source: Massachusetts Zoning Atlas 2023 '
               '(Mercatus compilation; no license or terms of use stated).</text>')
    out.append("</svg>")
    return "\n".join(out)


def county_bar(out, r, cats, y, left, plot_w, bh):
    """One stacked 100% bar for a county; returns the y below it."""
    county = r["county"].replace(" County", "")
    cov = float(r["pop_share_in_atlas"])
    out.append(f'<text class="label" x="20" y="{y + 13}">{escape(county)}</text>'
               f'<text class="axis" x="{left - 10}" y="{y + 13}" text-anchor="end">'
               f'{pct(cov)} of pop. covered</text>')
    x = left
    vals = [float(r[f"adu_{k}_of_sf"]) for k, _, _ in cats]
    last = max(i for i, v in enumerate(vals) if v > 0)
    for i, ((key, name, color), v) in enumerate(zip(cats, vals)):
        w = plot_w * v
        if w <= 0:
            continue
        out.append(bar(x, y, w, bh, color, round_end=(i == last)))
        if i < last:
            out.append(f'<line class="gap" x1="{x + w:.1f}" x2="{x + w:.1f}" y1="{y}" y2="{y + bh}"/>')
        if v >= 0.08:  # selective labels: only where the text fits
            out.append(f'<text x="{x + w / 2:.1f}" y="{y + 13}" text-anchor="middle" '
                       f'class="val on-bar">{pct(v)}</text>')
        x += w
    return y + bh


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "status-quo-by-state.svg").write_text(by_state() + "\n")
    (OUT / "ma-adu-by-county.svg").write_text(ma_counties() + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}/status-quo-by-state.svg, ma-adu-by-county.svg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
