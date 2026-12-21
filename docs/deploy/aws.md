# Deploying to AWS

The app runs on **Amazon ECS Express Mode**: you give it a container image, and AWS creates the load balancer, an HTTPS address, auto scaling and logging. The whole app is one container (`Dockerfile`), because the model, its data tables and the web page are built into the `housing-web` binary.

We don't use AWS App Runner, the older one-step option: it [closed to new customers on April 30, 2026](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html), and AWS recommends ECS Express Mode instead.

## What you need

- An AWS account and an administrator sign-in on your machine (`aws configure` or `aws sso login`).
- AWS CLI v2.32 or newer (Express Mode commands) and Docker.
- Optional: an [OpenRouter](https://openrouter.ai/keys) API key, so the expert panel uses the live open models. Without one it uses the offline models; every number on screen is the same either way.

## 1. One-time setup

```bash
scripts/aws/setup.sh                                  # offline expert panel
OPENROUTER_API_KEY=sk-or-... scripts/aws/setup.sh     # or: store the key for the live panel
```

Both values are also read automatically from `agents/.env` (the same gitignored file `scripts/start.sh` uses) when they aren't set in your terminal. With `OPENROUTER_API_KEY=...` and `HOUSING_PANEL_PASSWORD=...` in that file, plain `scripts/aws/setup.sh && scripts/aws/deploy.sh` stores and uses them. Values set in the terminal take precedence.

To let only people with a password use the team's key, add `HOUSING_PANEL_PASSWORD`:

```bash
OPENROUTER_API_KEY=sk-or-... HOUSING_PANEL_PASSWORD='choose-a-long-one' scripts/aws/setup.sh
```

This creates, in `us-east-1` unless you set `AWS_REGION`:

| Resource | Why |
| --- | --- |
| ECR repository `housing-policy-lab` | Holds the container images (scanned on push) |
| IAM role `ecsTaskExecutionRole` | Lets ECS pull the image, write logs and read the key |
| IAM role `ecsInfrastructureRoleForExpressServices` | Lets ECS Express create the load balancer and scaling |
| Secrets Manager secret `housing-policy-lab/openrouter-api-key` (optional) | The OpenRouter key; the container gets it at start, and it never enters the image or GitHub |
| Secrets Manager secret `housing-policy-lab/panel-password` (optional) | The shared password for the team key |
| GitHub OIDC provider and IAM role `housing-policy-lab-github-deploy` | Lets GitHub Actions deploy without stored AWS keys, only from the `main` branch of this repository |

The script is safe to re-run. At the end it prints the two GitHub repository variables to set.

## 2a. Deploy from your machine

```bash
scripts/aws/deploy.sh
```

It builds the image for your machine's processor (ARM64 on Apple silicon, so no emulation), pushes it to ECR, then creates the service or updates it with a rolling deployment. It waits until the app answers and prints its address, which looks like `https://housing-policy-lab.ecs.us-east-1.on.aws/`. The first deploy takes several minutes while AWS creates the load balancer.

## 2b. Deploy from GitHub Actions

Set the variables `setup.sh` printed:

```bash
gh variable set AWS_REGION --body us-east-1
gh variable set AWS_DEPLOY_ROLE_ARN --body arn:aws:iam::<account>:role/housing-policy-lab-github-deploy
```

From then on, every push to `main` deploys, and you can run **Actions > Deploy to AWS > Run workflow** by hand. The workflow ([`.github/workflows/deploy-aws.yml`](../../.github/workflows/deploy-aws.yml)) runs `scripts/aws/deploy.sh` on an ARM64 runner and writes the address to the run summary. Until the variables are set, it skips itself.

## Who pays for the AI answers

The expert panel's answers come from open-weight models on OpenRouter, billed per question. Every visitor chooses under **AI access** in the assistant panel:

| Option | Shown when | Who pays |
| --- | --- | --- |
| Offline models | always | nobody (deterministic, no network) |
| My OpenRouter key | always | the visitor: the key is kept only in the page's memory (never in browser storage), is sent with each question over HTTPS, is used for that one answer and is never logged or stored by the server |
| Team password | the server has the team key and `HOUSING_PANEL_PASSWORD` | the team, up to `HOUSING_PANEL_DAILY_LIMIT` questions a day in total (default 200) |

With the team key and no password, every visitor gets the live models on the team's account. With a password, visitors without it get the offline models. The numbers on screen come from the model either way; only the panel's written answers change.

## Settings

| Setting | Value | Where |
| --- | --- | --- |
| Size | 0.5 vCPU, 1 GB memory (`TASK_CPU=512`, `TASK_MEMORY=1024`), 1 to 2 tasks | `scripts/aws/config.sh` |
| Health check | `GET /api/states` | `scripts/aws/deploy.sh` |
| Port | 8787 (the container listens on all interfaces; only the load balancer can reach it) | `Dockerfile` |
| Region, names | `AWS_REGION`, `APP_NAME` and the rest | `scripts/aws/config.sh` (or environment variables) |

## Cost and shutting down

ECS Express Mode runs an Application Load Balancer and at least one Fargate task around the clock, and AWS charges for both by the hour whether or not anyone visits. Check current prices for your region with the [AWS Pricing Calculator](https://calculator.aws/) before deploying. OpenRouter usage is billed separately, per question asked.

To stop the charges:

```bash
scripts/aws/destroy.sh
```

This deletes the service and its load balancer. The images, roles and secret stay until you delete them in the AWS console.

## What was and wasn't tested

- **Tested:** the container builds and serves the app locally (`docker build -t housing-web . && docker run -p 8787:8787 housing-web`); the scripts pass `bash -n`; the AWS CLI on the build machine has the Express Mode commands, and its built-in help confirms the flags and fields the scripts use (`--primary-container` with `image`, `containerPort` and `secrets`; `--cpu` in CPU units; `--memory` in MiB; the endpoint under `activeConfigurations[].ingressPaths[].endpoint`).
- **Deployed:** the team deployed it on 2026-12-21 with these scripts. It's live at <https://ho-aec3454406cf4e35b5edd665c6d6975c.ecs.us-east-1.on.aws>. Two problems came up on that first run and are now handled by the scripts: a deploy before `setup.sh` (now stopped early with a message), and the missing ECS service-linked role on a new account (now created by `setup.sh`). The new address took several minutes after the deployment finished to appear in DNS.
- **Not yet run:** the GitHub Actions workflow, which needs the `AWS_REGION` and `AWS_DEPLOY_ROLE_ARN` repository variables.

Sources: [App Runner availability change](https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html); [Create your first Express Mode service using the AWS CLI](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-getting-started.html); [`create-express-gateway-service`](https://docs.aws.amazon.com/cli/latest/reference/ecs/create-express-gateway-service.html) and [`update-express-gateway-service`](https://docs.aws.amazon.com/cli/latest/reference/ecs/update-express-gateway-service.html) CLI reference.
