#!/usr/bin/env bash
# Build the container, push it to ECR and create or update the ECS Express Mode
# service, then wait until it is live and print its HTTPS address. Used both
# from a laptop and by .github/workflows/deploy-aws.yml. Run scripts/aws/setup.sh once first.
#
#     scripts/aws/deploy.sh
#
# Needs Docker and the AWS CLI v2 (2.32 or newer, for the Express Mode
# commands), signed in to the account setup.sh prepared.
set -euo pipefail
cd "$(dirname "$0")"
. ./config.sh
ROOT=$(cd ../.. && pwd)

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com"
TAG="$(git -C "$ROOT" rev-parse --short=12 HEAD)$([ -z "$(git -C "$ROOT" status --porcelain)" ] || echo -dirty)"
IMAGE="$REGISTRY/$APP_NAME:$TAG"
# Build for the machine we're on (Apple silicon and Graviton: ARM64), so no emulation.
case "$(uname -m)" in arm64|aarch64) PLATFORM=linux/arm64; ARCH=ARM64 ;; *) PLATFORM=linux/amd64; ARCH=X86_64 ;; esac

# Fail fast, before a long image build, if setup.sh hasn't run for this account and region.
if ! aws ecr describe-repositories --repository-names "$APP_NAME" > /dev/null 2>&1; then
  echo "No ECR repository '$APP_NAME' in account $ACCOUNT, region $AWS_REGION." >&2
  echo "Run scripts/aws/setup.sh first, with the same AWS_PROFILE and AWS_REGION as this deploy." >&2
  exit 1
fi
if ! aws iam get-role --role-name "$EXECUTION_ROLE" > /dev/null 2>&1 \
   || ! aws iam get-role --role-name "$INFRA_ROLE" > /dev/null 2>&1; then
  echo "The ECS roles ($EXECUTION_ROLE, $INFRA_ROLE) are missing in account $ACCOUNT. Run scripts/aws/setup.sh first." >&2
  exit 1
fi

echo "== Building $IMAGE ($PLATFORM)"
docker build --platform "$PLATFORM" -t "$IMAGE" "$ROOT"
echo "== Pushing to ECR"
aws ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY" > /dev/null
docker push "$IMAGE"

SECRETS=()
if ARN=$(aws secretsmanager describe-secret --secret-id "$SECRET_NAME" --query ARN --output text 2> /dev/null); then
  SECRETS+=("{\"name\":\"OPENROUTER_API_KEY\",\"valueFrom\":\"$ARN\"}")
  if PW=$(aws secretsmanager describe-secret --secret-id "$PASSWORD_SECRET_NAME" --query ARN --output text 2> /dev/null); then
    SECRETS+=("{\"name\":\"HOUSING_PANEL_PASSWORD\",\"valueFrom\":\"$PW\"}")
    echo "== Expert panel: team key behind a password; offline or visitors' own keys otherwise"
  else
    echo "== Expert panel: live models for every visitor (team key, no password)"
  fi
else
  echo "== Expert panel: offline models, or visitors' own OpenRouter keys (no $SECRET_NAME secret)"
fi
SECRETS="[$(IFS=,; echo "${SECRETS[*]:-}")]"
CONTAINER="{\"image\":\"$IMAGE\",\"containerPort\":8787,\"secrets\":$SECRETS}"
SERVICE_ARN="arn:aws:ecs:$AWS_REGION:$ACCOUNT:service/default/$APP_NAME"
COMMON=(--primary-container "$CONTAINER" --health-check-path /api/states --cpu "$TASK_CPU" --memory "$TASK_MEMORY" --cpu-architecture "$ARCH")

status() { aws ecs describe-express-gateway-service --service-arn "$SERVICE_ARN" --query 'service.status.statusCode' --output text 2> /dev/null || true; }
if [ "$(status)" = "ACTIVE" ]; then
  echo "== Updating $APP_NAME (rolling deployment)"
  aws ecs update-express-gateway-service --service-arn "$SERVICE_ARN" "${COMMON[@]}" > /dev/null
else
  echo "== Creating $APP_NAME"
  create() {
    aws ecs create-express-gateway-service --service-name "$APP_NAME" \
      --execution-role-arn "arn:aws:iam::$ACCOUNT:role/$EXECUTION_ROLE" \
      --infrastructure-role-arn "arn:aws:iam::$ACCOUNT:role/$INFRA_ROLE" \
      --scaling-target '{"minTaskCount":1,"maxTaskCount":2}' "${COMMON[@]}" > /dev/null
  }
  # New IAM roles take about a minute to be usable ("Unable to assume the
  # service linked role"): wait once and retry.
  if ! ERR=$(create 2>&1); then
    case "$ERR" in
      *"assume"*) echo "   IAM roles are still propagating; retrying in 60 s"; sleep 60; create ;;
      *) echo "$ERR" >&2; exit 1 ;;
    esac
  fi
fi

echo "== Waiting for the service to be live (first deploy takes several minutes)"
for _ in $(seq 1 90); do
  URL=$(aws ecs describe-express-gateway-service --service-arn "$SERVICE_ARN" \
    --query "service.activeConfigurations[0].ingressPaths[?accessType=='PUBLIC'].endpoint | [0]" --output text 2> /dev/null || true)
  if [ "$(status)" = "ACTIVE" ] && [ -n "$URL" ] && [ "$URL" != "None" ]; then
    case "$URL" in http*) ;; *) URL="https://$URL" ;; esac
    if curl -sf "$URL/api/states" > /dev/null; then
      echo "Live: $URL"
      [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "Deployed \`$TAG\`: $URL" >> "$GITHUB_STEP_SUMMARY"
      exit 0
    fi
  fi
  sleep 20
done
echo "The service didn't answer within 30 minutes. Check: aws ecs describe-express-gateway-service --service-arn $SERVICE_ARN" >&2
exit 1
