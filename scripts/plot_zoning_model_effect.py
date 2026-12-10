#!/usr/bin/env python3
"""Chart: how the zoning atlases change the model's estimates (standard library only).

Runs the scenario model (`housing-model --json`) for Massachusetts, Hawaii,
Montana and Vermont and draws, for the ADU and missing-middle scenarios, the central
five-year estimate without the atlas (the model before zoning data) and with
it. Writes docs/zoning/model-before-after.svg.

    python3 scripts/plot_zoning_model_effect.py

Needs cargo; CI runs it in the baseline-model job and fails if the committed
SVG differs.
"""

import json
import subprocess
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plot_zoning_status_quo import STYLE, bar  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "zoning" / "model-before-after.svg"
STATES = [("MA", "Massachusetts"), ("HI", "Hawaii"), ("MT", "Montana"), ("VT", "Vermont")]
SCENARIOS = [("adu", "ADUs"), ("missing_middle", "Missing middle")]


def estimates(state):
    out = subprocess.run(
        ["cargo", "run", "-q", "--release", "--manifest-path", str(ROOT / "agents" / "Cargo.toml"),
         "--bin", "housing-model", "--", "--state", state, "--json"],
        check=True, capture_output=True, text=True).stdout
    return {e["scenario"]: e for e in json.loads(out)}


def rows():
    for code, name in STATES:
        est = estimates(code)
        for sid, label in SCENARIOS:
            e = est[sid]
            z = e["zoning"]
            yield {"state": name, "scenario": label, "before": z["without_central"], "after": e["central"],
                   "already": z["already_allowed"]}


def fmt(v):
    return f"{round(v / 10) * 10:,.0f}"


def svg(data) -> str:
    W, left, right, top, bh, gap = 760, 170, 120, 100, 16, 2
    plot_w = W - left - right
    per_state = 2 * (2 * (bh + gap) + 14) + 26
    H = top + len(STATES) * per_state + 50
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-labelledby="t d">', STYLE,
           '<title id="t">How the zoning atlases change the estimates</title>',
           '<desc id="d">Central five-year estimates of additional homes permitted for ADU and missing-middle '
           'reforms in Massachusetts, Hawaii, Montana and Vermont, before and after adding the zoning atlases.</desc>',
           f'<rect class="bg" width="{W}" height="{H}"/>',
           '<text class="title" x="20" y="30">Adding current zoning lowers the ADU and missing-middle estimates</text>',
           '<text class="sub" x="20" y="50">Additional homes permitted over five years, central estimate. '
           'Each state on its own scale.</text>']
    legend = [("Before: no zoning data", "c1"), ("After: with the zoning atlas", "c2")]
    lx = 20
    for name, color in legend:
        out.append(f'<rect x="{lx}" y="64" width="12" height="12" rx="2" class="{color}"/>'
                   f'<text class="axis" x="{lx + 18}" y="74">{escape(name)}</text>')
        lx += 18 + 7.2 * len(name) + 24
    y = top
    for code, name in STATES:
        group = [r for r in data if r["state"] == name]
        scale = max(r["before"] for r in group)
        out.append(f'<text class="label" x="20" y="{y + 12}" style="font-weight:600">{escape(name)}</text>')
        y += 22
        for r in group:
            out.append(f'<text class="label" x="20" y="{y + bh + 4}">{escape(r["scenario"])}</text>')
            for key, color in (("before", "c1"), ("after", "c2")):
                w = plot_w * r[key] / scale
                out.append(bar(left, y, w, bh, color))
                out.append(f'<text class="val" x="{left + w + 6:.1f}" y="{y + bh - 4}">{fmt(r[key])}</text>')
                y += bh + gap
            change = r["after"] / r["before"] - 1
            out.append(f'<text class="axis" x="{W - 20}" y="{y - bh + 2}" text-anchor="end">'
                       f'{100 * change:+.0f}%</text>')
            y += 14
        y += 4
    out.append(f'<text class="note" x="20" y="{H - 30}">Where the atlas shows the type already allowed by right, '
               '75% of the effect is removed (central residual 25%).</text>')
    out.append(f'<text class="note" x="20" y="{H - 12}">MA rules are from 2023, before the 2025 statewide ADU law. '
               'Sources: MA, HI, MT and VT zoning atlases; MA has no license stated.</text>')
    out.append("</svg>")
    return "\n".join(out)


def main() -> int:
    data = list(rows())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg(data) + "\n")
    for r in data:
        print(f'{r["state"]:14} {r["scenario"]:15} before {fmt(r["before"]):>6}  after {fmt(r["after"]):>6}  '
              f'already allowed {100 * r["already"]:.0f}%')
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
