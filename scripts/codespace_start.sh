#!/usr/bin/env bash
# Auto-start for GitHub Codespaces (devcontainer.json postAttachCommand).
#
# Runs in a terminal when the codespace opens, so you can watch it load:
#   1/3  fetch every dataset from its publisher (scripts/fetch_all_data.sh),
#        rebuilding data/derived/; skip with HOUSING_SKIP_FETCH=1;
#   2/3  build the web tool on that data (5-10 minutes the first time,
#        seconds after that), with cargo's own progress bar;
#   3/3  start the app, then print "Ready" and its address once it answers.
# The app also opens in a new browser tab when port 8787 is forwarded.
#
# Works anywhere, not only in a codespace: scripts/codespace_start.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f agents/.env ]; then
  set -a
  # shellcheck disable=SC1091
  . agents/.env
  set +a
fi

PORT="${HOUSING_WEB_PORT:-8787}"
if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; D=$'\e[2m'; R=$'\e[0m'; else B=""; G=""; D=""; R=""; fi
line() { printf '%s\n' "${D}────────────────────────────────────────────────────────────${R}"; }
elapsed() { local s=$(( $(date +%s) - $1 )); printf '%dm %02ds' $((s / 60)) $((s % 60)); }

if [ -n "${CODESPACE_NAME:-}" ] && [ -n "${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-}" ]; then
  URL="https://${CODESPACE_NAME}-${PORT}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}/"
else
  URL="http://127.0.0.1:${PORT}/"
fi

features=()
if [ -n "${OPENROUTER_API_KEY:-}" ] || [ -n "${HOUSING_LLM_BASE_URL:-}" ]; then
  features=(--features llm)
  panel="live models (your API key is set)"
else
  panel="offline models (no OPENROUTER_API_KEY; everything else works the same)"
fi

T0=$(date +%s)
line
printf '%s\n' "${B}State Housing Policy Lab: starting up${R}"
printf '%s\n' "Expert panel: ${panel}"
line
if [ "${HOUSING_SKIP_FETCH:-0}" = "1" ]; then
  printf '\n%s\n' "${B}Step 1/3  Fetching the data${R}: skipped (HOUSING_SKIP_FETCH=1); using the committed tables."
else
  printf '\n%s\n' "${B}Step 1/3  Fetching the data from each publisher${R}"
  printf '%s\n\n' "${D}About 400 MB the first time; later runs reuse the downloads. Licenses: research/data/README.md.${R}"
  scripts/fetch_all_data.sh
fi

printf '\n%s\n' "${B}Step 2/3  Building the tool${R}"
printf '%s\n\n' "${D}First start: about 5-10 minutes while Rust compiles. Later starts: a few seconds.${R}"
cargo build --release ${features[@]+"${features[@]}"} --manifest-path agents/Cargo.toml --bin housing-web
printf '\n%s\n' "${G}Built in $(elapsed "$T0").${R}"

printf '\n%s\n' "${B}Step 3/3  Starting the app${R}"
printf '%s\n' "${D}It opens in a new browser tab by itself. If it doesn't, open the Ports tab and click the globe next to ${PORT}.${R}"

# Announce when the server answers (start.sh keeps running in the foreground).
(
  for _ in $(seq 1 120); do
    if curl -sf "http://127.0.0.1:${PORT}/api/states" > /dev/null 2>&1; then
      printf '\n'; line
      printf '%s\n' "${G}${B}Ready${R}${G} in $(elapsed "$T0"): ${URL}${R}"
      printf '%s\n' "${D}Leave this terminal open; closing it stops the app. Restart with scripts/start.sh.${R}"
      line
      exit 0
    fi
    sleep 1
  done
  printf '%s\n' "The app hasn't answered after 2 minutes; see the messages above."
) &

exec scripts/start.sh
