#!/usr/bin/env bash
# One-time AWS setup for deploying the State Housing Policy Lab to Amazon ECS
# Express Mode. Run it once, from your own machine, signed in to AWS with an
# administrator (e.g. `aws configure` or `aws sso login`). Safe to re-run:
# existing resources are left as they are.
#
#     scripts/aws/setup.sh
#     OPENROUTER_API_KEY=sk-... scripts/aws/setup.sh   # also store the key for live models
#     (OPENROUTER_API_KEY and HOUSING_PANEL_PASSWORD are read from agents/.env
#     automatically when they aren't set in the environment; see config.sh)
#     OPENROUTER_API_KEY=sk-... HOUSING_PANEL_PASSWORD=... scripts/aws/setup.sh
#         # live models only for visitors who enter the password (others: offline
#         # models, or their own OpenRouter key)
#
# Creates:
#   - ECR repository  $APP_NAME (images are scanned on push)
#   - IAM role $EXECUTION_ROLE           (ECS pulls images, writes logs, reads the secret)
#   - IAM role $INFRA_ROLE               (ECS Express creates the load balancer etc.)
#   - optional Secrets Manager secret $SECRET_NAME holding OPENROUTER_API_KEY
#   - GitHub OIDC provider + IAM role $DEPLOY_ROLE that only GitHub Actions on
#     the main branch of $GITHUB_REPO can assume (no AWS keys stored in GitHub)
# Then prints the GitHub repository variables to set.
set -euo pipefail
cd "$(dirname "$0")"
. ./config.sh

ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
echo "AWS account $ACCOUNT, region $AWS_REGION"

# --- ECR repository
if ! aws ecr describe-repositories --repository-names "$APP_NAME" > /dev/null 2>&1; then
  aws ecr create-repository --repository-name "$APP_NAME" \
    --image-scanning-configuration scanOnPush=true --image-tag-mutability MUTABLE > /dev/null
  echo "created ECR repository $APP_NAME"
fi

role() { # name trust-json policy-arn...
  local name=$1 trust=$2; shift 2
  if ! aws iam get-role --role-name "$name" > /dev/null 2>&1; then
    aws iam create-role --role-name "$name" --assume-role-policy-document "$trust" > /dev/null
    echo "created IAM role $name"
  fi
  for arn in "$@"; do aws iam attach-role-policy --role-name "$name" --policy-arn "$arn"; done
}

# --- AWS's own service-linked roles. A new account has none until a service is
# first used; ECS Express needs these to exist before create-express-gateway-service.
for svc in ecs.amazonaws.com elasticloadbalancing.amazonaws.com ecs.application-autoscaling.amazonaws.com; do
  if aws iam create-service-linked-role --aws-service-name "$svc" > /dev/null 2>&1; then
    echo "created the service-linked role for $svc"
  fi # otherwise it already exists
done

# --- Roles ECS Express needs (trust policies from the AWS getting-started guide)
role "$EXECUTION_ROLE" '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
  arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy
role "$INFRA_ROLE" '{"Version":"2012-10-17","Statement":[{"Sid":"AllowAccessInfrastructureForECSExpressServices","Effect":"Allow","Principal":{"Service":"ecs.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
  arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices

# --- Optional: OpenRouter key for the live expert panel, and a password to gate it
store_secret() { # secret-name value
  if aws secretsmanager describe-secret --secret-id "$1" > /dev/null 2>&1; then
    aws secretsmanager put-secret-value --secret-id "$1" --secret-string "$2" > /dev/null
  else
    aws secretsmanager create-secret --name "$1" --secret-string "$2" > /dev/null
  fi
}
[ -n "${OPENROUTER_API_KEY:-}" ] && store_secret "$SECRET_NAME" "$OPENROUTER_API_KEY" && echo "stored the OpenRouter key ($SECRET_NAME)"
[ -n "${HOUSING_PANEL_PASSWORD:-}" ] && store_secret "$PASSWORD_SECRET_NAME" "$HOUSING_PANEL_PASSWORD" && echo "stored the panel password ($PASSWORD_SECRET_NAME)"
# The container reads both at start; let the execution role fetch only these two.
aws iam put-role-policy --role-name "$EXECUTION_ROLE" --policy-name "${APP_NAME}-read-secrets" \
  --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"secretsmanager:GetSecretValue\",\"Resource\":[\"arn:aws:secretsmanager:$AWS_REGION:$ACCOUNT:secret:$SECRET_NAME-*\",\"arn:aws:secretsmanager:$AWS_REGION:$ACCOUNT:secret:$PASSWORD_SECRET_NAME-*\"]}]}"

# --- GitHub Actions: OIDC provider and a deploy role limited to the main branch
OIDC=token.actions.githubusercontent.com
if ! aws iam list-open-id-connect-providers --query "OpenIDConnectProviderList[].Arn" --output text | grep -q "$OIDC"; then
  aws iam create-open-id-connect-provider --url "https://$OIDC" --client-id-list sts.amazonaws.com > /dev/null
  echo "created the GitHub OIDC provider"
fi
TRUST=$(cat <<JSON
{"Version":"2012-10-17","Statement":[{"Effect":"Allow",
 "Principal":{"Federated":"arn:aws:iam::$ACCOUNT:oidc-provider/$OIDC"},
 "Action":"sts:AssumeRoleWithWebIdentity",
 "Condition":{"StringEquals":{"$OIDC:aud":"sts.amazonaws.com","$OIDC:sub":"repo:$GITHUB_REPO:ref:refs/heads/main"}}}]}
JSON
)
role "$DEPLOY_ROLE" "$TRUST"
aws iam update-assume-role-policy --role-name "$DEPLOY_ROLE" --policy-document "$TRUST"
POLICY=$(cat <<JSON
{"Version":"2012-10-17","Statement":[
 {"Sid":"PushImages","Effect":"Allow","Action":["ecr:BatchCheckLayerAvailability","ecr:CompleteLayerUpload","ecr:InitiateLayerUpload","ecr:PutImage","ecr:UploadLayerPart","ecr:BatchGetImage","ecr:DescribeImages","ecr:DescribeRepositories"],"Resource":"arn:aws:ecr:$AWS_REGION:$ACCOUNT:repository/$APP_NAME"},
 {"Sid":"EcrLogin","Effect":"Allow","Action":"ecr:GetAuthorizationToken","Resource":"*"},
 {"Sid":"ExpressService","Effect":"Allow","Action":["ecs:CreateExpressGatewayService","ecs:UpdateExpressGatewayService","ecs:DescribeExpressGatewayService","ecs:ListServices","ecs:DescribeServices","ecs:DescribeClusters","ecs:CreateCluster","ecs:TagResource"],"Resource":"*"},
 {"Sid":"PassRoles","Effect":"Allow","Action":["iam:PassRole","iam:GetRole"],"Resource":["arn:aws:iam::$ACCOUNT:role/$EXECUTION_ROLE","arn:aws:iam::$ACCOUNT:role/$INFRA_ROLE"]},
 {"Sid":"ServiceLinkedRoles","Effect":"Allow","Action":"iam:CreateServiceLinkedRole","Resource":"*"},
 {"Sid":"FindSecret","Effect":"Allow","Action":"secretsmanager:DescribeSecret","Resource":"arn:aws:secretsmanager:$AWS_REGION:$ACCOUNT:secret:$APP_NAME/*"}]}
JSON
)
aws iam put-role-policy --role-name "$DEPLOY_ROLE" --policy-name "${APP_NAME}-deploy" --policy-document "$POLICY"

cat <<DONE

Setup complete. To deploy from GitHub Actions, set these repository variables
(Settings > Secrets and variables > Actions > Variables):

  AWS_REGION           $AWS_REGION
  AWS_DEPLOY_ROLE_ARN  arn:aws:iam::$ACCOUNT:role/$DEPLOY_ROLE

or with the GitHub CLI:

  gh variable set AWS_REGION --body $AWS_REGION
  gh variable set AWS_DEPLOY_ROLE_ARN --body arn:aws:iam::$ACCOUNT:role/$DEPLOY_ROLE

To deploy from this machine instead: scripts/aws/deploy.sh
DONE
