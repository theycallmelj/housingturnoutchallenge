# Submission documents

The written deliverables the [Official Rules](https://housingchallenge.turnout.rocks/rules.html) §7a require, generated from the model:

| Document | PDF | Limit | Source |
| --- | --- | --- | --- |
| Model and Assumptions Overview | [model-and-assumptions.pdf](model-and-assumptions.pdf) | 25 pages | [model-and-assumptions.html](model-and-assumptions.html) |
| Policy Scenario Comparison (non-technical) | [policy-scenario-comparison.pdf](policy-scenario-comparison.pdf) | 4 pages | [policy-scenario-comparison.html](policy-scenario-comparison.html) |
| Slide deck | [slide-deck.pdf](slide-deck.pdf) | 30 slides | [slide-deck.html](slide-deck.html) |

Every number comes from the scenario model (`housing-model --json`), the back-test (`data/derived/backtest.json`), the fitted baseline (`data/derived/baseline_model.json`), the assumptions file (`agents/assumptions/scenarios.json`) and the ontology. The worked examples are Massachusetts, New Hampshire, Vermont and Washington. Every state and DC is covered too: the overview has a summary and an appendix table of all 51, the policy comparison and the deck have a chart of every state, and the deck has a slide on the four states with zoning data (Hawaii, Massachusetts, Montana, Vermont).

## Rebuild

```bash
python3 scripts/build_submission_docs.py              # HTML + PDF (needs Chrome or Chromium; set CHROME if it isn't found)
python3 scripts/build_submission_docs.py --html-only  # HTML only
```

The script fails if a PDF is over its page limit. CI (`rust.yml`, "Submission documents match the model") regenerates the HTML and fails if it differs from the committed files. CI can't print PDFs, so rebuild them locally whenever the HTML changes.

The documents are the team's own work under the repository's Apache-2.0 license. The screenshots and charts they embed come from `docs/demo/`, `docs/screenshots/` and `docs/zoning/`.
