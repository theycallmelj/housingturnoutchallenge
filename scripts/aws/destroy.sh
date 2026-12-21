#!/usr/bin/env bash
# Delete the ECS Express service (and the load balancer it created) to stop
# charges. The ECR images, IAM roles and secret are kept; delete those in the
# AWS console if you no longer need them.
set -euo pipefail
cd "$(dirname "$0")"
. ./config.sh
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
aws ecs delete-express-gateway-service --service-arn "arn:aws:ecs:$AWS_REGION:$ACCOUNT:service/default/$APP_NAME"
echo "Deleting $APP_NAME. It disappears from the ECS console when done."
