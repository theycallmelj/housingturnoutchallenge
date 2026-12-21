# Submission deliverables: status

The Official Rules (§7a) list six deliverables, plus the SBOM, data provenance and disclosures from the handbook checklist. This page records where each one is and what couldn't be produced in the repository, with the reason.

| Deliverable | Rule | Status | Where |
| --- | --- | --- | --- |
| Interactive tool | Working simulator, not a mockup | **Done.** The web app runs the live model for Massachusetts, New Hampshire, Vermont and Washington, with an expert panel. | `scripts/start.sh` (port 8787); GitHub Codespaces; container (`Dockerfile`); AWS scripts (`scripts/aws/`) |
| Slide deck | ≤ 30 slides, PDF | **Done.** 19 slides. | [`slide-deck.pdf`](slide-deck.pdf) |
| Demo video | ≤ 5 minutes, viewable without an account | **Done.** 82 seconds, recorded from the running app with captions. | [`docs/demo/tool-demo.mp4`](../demo/tool-demo.mp4) (`scripts/record_tool_demo.mjs`) |
| Model & Assumptions Overview | ≤ 25 pages: purpose and scope, assumptions, data and cleaning, methods, limitations, sensitivity, intended users | **Done.** 11 pages, every required section. | [`model-and-assumptions.pdf`](model-and-assumptions.pdf) |
| Source code | OSI license, documentation for a third party | **Done.** Apache-2.0; README, setup scripts, tests, CI. | repository root |
| Policy Scenario Comparison | ≤ 4 pages, non-technical: scenarios vs. the baseline, drivers, key assumptions, limits | **Done.** 3 pages. | [`policy-scenario-comparison.pdf`](policy-scenario-comparison.pdf) |
| SBOM | Per project | **Done.** CycloneDX, checked in CI. | `agents/sbom.cdx.json`, `prototypes/state-housing-policy-lab/sbom.cdx.json` |
| Data provenance | Every dataset | **Done.** One page per source with license, cleaning steps and limits. | [`research/data/`](../../research/data/) |
| AI and dependency disclosure | Material AI use, runtime APIs | **Done.** | [`AI_DISCLOSURE.md`](../../AI_DISCLOSURE.md) |

All three documents are generated from the model by `scripts/build_submission_docs.py` and written for an 8th-grade reader. The script measures each one's Flesch-Kincaid grade (body text only) and fails above 8.5: the overview scores 6.5, the policy comparison 6.0 and the deck 6.5.

## What couldn't be created here, and why

| Item | Why not | What it takes |
| --- | --- | --- |
| **A live public web address** for the tool | Deploying needs the team's AWS account. This development environment has no AWS credentials, so `scripts/aws/setup.sh` and `deploy.sh` haven't been run. They passed syntax checks, the container builds and serves the app locally, and the AWS CLI's own help confirms the commands and fields they use. | Run `scripts/aws/setup.sh` then `scripts/aws/deploy.sh` with an AWS admin sign-in ([`docs/deploy/aws.md`](../deploy/aws.md)). |
| **Demo video on a public video site** | Uploading to YouTube or similar needs the team's account. The MP4 plays in the browser from the public GitHub repository without signing in, once this branch is pushed. | Optional: upload `docs/demo/tool-demo.mp4` to the team's video account. |
| **Codespaces walkthrough video** | Recording it means signing in to GitHub in the recorder's browser, and Codespaces builds from `main`, which doesn't have the new auto-start terminal yet. | Merge to `main`, then run `scripts/record_codespace_demo.mjs` and sign in when the window opens. |
| **Written license terms** for the New Hampshire and Washington atlases and confirmation of the transit map's license | Only the publishers can grant these. Until they reply, those sources are disclosed as "no license stated" and each can be switched off at build time. | Replies from Saint Anselm College, WA Commerce and BTS (requests listed in `research/data/zoning-atlas-sources.md`). |
| **The development fee scenario** | Left out on purpose: there are no reliable statewide data on local fees, so a result would rest only on the assumed $50,000 per unit. The challenge requires at least three of the five reforms; the tool has four. | Local fee schedules with a clear license, collected by a script. |
| **Submitting the package** | The challenge's deadline was December 16, 2026, and only the Team Leader's submission link can submit. | Ask housing.challenge@turnout.rocks whether a late submission or an update is possible. |
