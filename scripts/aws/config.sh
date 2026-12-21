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
