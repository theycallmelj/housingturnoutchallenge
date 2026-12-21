#!/bin/sh
# Container entrypoint: use the live open models on OpenRouter only when a key
# is provided (as scripts/start.sh does); otherwise the offline models. The
# scenario model, baseline and back-tests are the same either way.
if [ -n "${OPENROUTER_API_KEY:-}" ]; then
  export HOUSING_LLM_HOST="${HOUSING_LLM_HOST:-openrouter}"
  export HOUSING_MODEL_PROFILE="${HOUSING_MODEL_PROFILE:-openrouter}"
fi
exec /usr/local/bin/housing-web
