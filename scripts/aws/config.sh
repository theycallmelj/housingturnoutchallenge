# Shared settings for scripts/aws/*.sh. Override any of them in the environment.
AWS_REGION="${AWS_REGION:-us-east-1}"
APP_NAME="${APP_NAME:-housing-policy-lab}"            # ECR repository and ECS service name
GITHUB_REPO="${GITHUB_REPO:-theycallmelj/housingturnoutchallenge}"
EXECUTION_ROLE="${EXECUTION_ROLE:-ecsTaskExecutionRole}"
INFRA_ROLE="${INFRA_ROLE:-ecsInfrastructureRoleForExpressServices}"
DEPLOY_ROLE="${DEPLOY_ROLE:-${APP_NAME}-github-deploy}"
SECRET_NAME="${SECRET_NAME:-${APP_NAME}/openrouter-api-key}"
# Task size: 512 CPU units = 0.5 vCPU, 1024 MiB = 1 GB (a valid Fargate pair).
TASK_CPU="${TASK_CPU:-512}"
TASK_MEMORY="${TASK_MEMORY:-1024}"
PASSWORD_SECRET_NAME="${PASSWORD_SECRET_NAME:-${APP_NAME}/panel-password}"
export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"

# Read the team's OpenRouter key and panel password from agents/.env (the same
# gitignored file scripts/start.sh uses), unless they're already set in the
# environment. Only these two names are read; values are never printed.
ENV_FILE="${ENV_FILE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)/agents/.env}"
env_value() { # NAME -> value from $ENV_FILE, quotes stripped
  [ -f "$ENV_FILE" ] || return 0
  sed -n "s/^[[:space:]]*\(export[[:space:]]\{1,\}\)\{0,1\}$1[[:space:]]*=[[:space:]]*//p" "$ENV_FILE" | tail -1 \
    | sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}
for name in OPENROUTER_API_KEY HOUSING_PANEL_PASSWORD; do
  if [ -z "${!name:-}" ]; then
    value=$(env_value "$name")
    if [ -n "$value" ]; then
      export "$name=$value"
      echo "Using $name from ${ENV_FILE#"$PWD"/}" >&2
    fi
  fi
done
unset value
