# exam-paperwork-sprint

Demo page: https://pranavgudise.dev/exam-paperwork-sprint/

The first build from a two-week AI product sprint for an eyewear retailer with in-store eye exams. After the exam, it drafts the paperwork a doctor does by hand today (patient summary, lens order, prescription expiry dates, recall date, follow-up flags) for the doctor to approve. It ships with the spec an engineer builds from and a 30-record acceptance test.

The design choice the eval tests: **code owns every number and date; Claude reads the doctor's free-text note and writes the words.** A one-prompt setup with the same rules in its prompt is scored on the same 30 records as a baseline.

## What is here

| Path | What it is |
|---|---|
| `spec/SPEC.md` | The build spec: outputs, owners, clinic policy settings, acceptance tests, rollout |
| `data/exams.json` | 30 synthetic exam records with ground truth (`python -m sprint.cases` rebuilds it) |
| `sprint/rules.py` | Clinic rules in code: lens order, expiry, recall, IOP flag |
| `sprint/agent.py` | The two setups (one prompt; sprint design) on the Claude API |
| `sprint/grade.py` | Deterministic grader: seven checks per record, four critical |
| `run.py` | Runs both setups, 3 runs each, and writes `runs/<stamp>/results.json` |
| `scorer/` | Opportunity scorer: ranks a workflow inventory the way a diagnostic would |
| `scripts/build_demo.py` | Builds the demo page from the latest run |

## Gate

GO when at least 28 of 30 records pass with zero critical failures, on every one of 3 runs.

## Run it

```
pip install anthropic
export ANTHROPIC_API_KEY=...
python -m unittest discover -s tests -t .
python run.py --runs 3
python -m scorer.score && python scripts/build_demo.py
```

Live runs also run in GitHub Actions: push a change to `.github/triggers/live.txt`.

## Data

Every patient, prescription and note is invented. The policy and grader were tuned on these 30 records, so they are a development set; a real engagement adds a held-out set of the client's own records. The workflow inventory behind the scorer is illustrative. Recall defaults follow the American Optometric Association's published schedule; contact lens expiry follows the FTC Contact Lens Rule; the spectacle expiry is a clinic setting.
