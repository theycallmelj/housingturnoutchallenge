# Submission documents

The written deliverables the [Official Rules](https://housingchallenge.turnout.rocks/rules.html) §7a require, generated from the model. Status of every deliverable, and what couldn't be produced here: [DELIVERABLES.md](DELIVERABLES.md).

| Document | PDF | Limit | Source |
| --- | --- | --- | --- |
| Model and Assumptions Overview | [model-and-assumptions.pdf](model-and-assumptions.pdf) | 25 pages | [model-and-assumptions.html](model-and-assumptions.html) |
| Policy Scenario Comparison (non-technical) | [policy-scenario-comparison.pdf](policy-scenario-comparison.pdf) | 4 pages | [policy-scenario-comparison.html](policy-scenario-comparison.html) |
| Slide deck | [slide-deck.pdf](slide-deck.pdf) | 30 slides | [slide-deck.html](slide-deck.html) |
| Demo video | [../demo/tool-demo.mp4](../demo/tool-demo.mp4) | 5 minutes | `scripts/record_tool_demo.mjs` |

They cover the tool's four states (Massachusetts, New Hampshire, Vermont, Washington) and four reforms (ADUs, missing middle, transit-oriented density, parking). Every number comes from the scenario model (`housing-model --json`), the back-test, the fitted baseline, the assumptions file, the ontology and the transit-access table. The text is written for an 8th-grade reader: the build measures each document's Flesch-Kincaid grade and fails above 8.5.

## Rebuild

```bash
python3 scripts/build_submission_docs.py              # HTML + PDF (needs Chrome or Chromium; set CHROME if it isn't found)
python3 scripts/build_submission_docs.py --html-only  # HTML only
```

The script fails if a PDF is over its page limit or a document's reading grade is above 8.5. CI (`rust.yml`, "Submission documents match the model") regenerates the HTML and fails if it differs from the committed files. CI can't print PDFs, so rebuild them locally whenever the HTML changes.
