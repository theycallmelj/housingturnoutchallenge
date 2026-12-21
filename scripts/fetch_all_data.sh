#!/usr/bin/env bash
# Fetch every dataset from its publisher and rebuild the tables in data/derived/.
#
# Runs each scripts/fetch_*.py in order, showing "[n/N] source" as it goes.
# Raw downloads land in research/data/raw/ (gitignored; never committed).
# A source that fails is reported and skipped: the model then uses the
# committed table for it. At the end it says which tables changed, which
# means a publisher has revised its data since they were committed.
#
#     scripts/fetch_all_data.sh            # everything
#     HOUSING_FETCH_ONLY=nh,wa scripts/fetch_all_data.sh   # just some (by key below)
#
# Licenses and restrictions for every source: research/data/README.md and the
# provenance file named next to each step. Sources with no stated license (MA,
# NH and WA zoning atlases) are fetched only from the URLs their scripts pin,
# never from zoningatlas.org.
set -uo pipefail
cd "$(dirname "$0")/.."

if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; D=$'\e[2m'; R=$'\e[0m'; else B=""; G=""; Y=""; D=""; R=""; fi

if ! command -v python3 > /dev/null; then
  echo "python3 is needed; installing it (Debian/Ubuntu)..."
  sudo apt-get update -qq && sudo apt-get install -y -qq python3 > /dev/null || { echo "Could not install python3; skipping the data fetch."; exit 0; }
fi

# key | script | what it is | provenance file in research/data/
STEPS=(
  "baseline|fetch_state_baseline.py|Census permits, population and housing mix (public domain)|census-building-permits-survey.md"
  "panel|fetch_county_panel.py|County panel: permits, population, FHFA prices, Treasury rates (public domain)|fhfa-hpi.md"
  "timing|fetch_construction_timing.py|Census Survey of Construction timing curves (public domain)|census-survey-of-construction.md"
  "ma|fetch_zoning_atlas_ma.py|Massachusetts zoning atlas (no license stated; disclosed)|zoning-atlas-ma.md"
  "hi_mt|fetch_zoning_atlas_hi_mt.py|Hawaii and Montana zoning atlases (MIT)|zoning-atlas-hi.md"
  "vt|fetch_zoning_atlas_vt.py|Vermont zoning atlas (MIT)|zoning-atlas-vt.md"
  "nh|fetch_zoning_atlas_nh.py|New Hampshire zoning atlas (no license stated; disclosed)|zoning-atlas-nh.md"
  "wa|fetch_zoning_atlas_wa.py|Washington zoning atlas (terms of use, no license; disclosed)|zoning-atlas-wa.md"
  "transit|fetch_transit_access.py|Transit stops (BTS, CC BY 3.0 US) and Census population centers|national-transit-map.md"
)

only=",${HOUSING_FETCH_ONLY:-},"
selected=()
for s in "${STEPS[@]}"; do
  key=${s%%|*}
  if [ "$only" = ",," ] || [[ "$only" == *",$key,"* ]]; then selected+=("$s"); fi
done

T0=$(date +%s)
n=${#selected[@]}
i=0
failed=()
for s in "${selected[@]}"; do
  i=$((i + 1))
  IFS='|' read -r key script what prov <<< "$s"
  printf '%s\n' "${B}[$i/$n] ${what}${R}"
  printf '%s\n' "${D}      scripts/${script}  ·  license and restrictions: research/data/${prov}${R}"
  t=$(date +%s)
  if python3 -I "scripts/${script}" 2>&1 | sed 's/^/      /'; then
    printf '%s\n' "${G}      done in $(( $(date +%s) - t ))s${R}"
  else
    printf '%s\n' "${Y}      failed: the committed table is used instead${R}"
    failed+=("$script")
  fi
done

echo
changed=$(git status --porcelain -- data/derived 2> /dev/null | wc -l | tr -d ' ')
printf '%s\n' "${B}Data fetched in $(( ($(date +%s) - T0) / 60 ))m $(( ($(date +%s) - T0) % 60 ))s.${R}"
if [ "$changed" != "0" ]; then
  printf '%s\n' "${Y}${changed} table(s) in data/derived differ from the committed version: a publisher revised its data.${R}"
  printf '%s\n' "${D}See them with: git diff --stat -- data/derived${R}"
else
  printf '%s\n' "Every table matches the committed version."
fi
if [ ${#failed[@]} -gt 0 ]; then
  printf '%s\n' "${Y}Failed (committed tables used): ${failed[*]}${R}"
fi
exit 0
