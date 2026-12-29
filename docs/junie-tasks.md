# Junie task briefs (ready to run)

Run these in Junie (CLI / JetBrains Air / IDE) after licence activation.
Each brief is self-contained; paste it as the task prompt. After each run,
record the result in `docs/workflow-log.md` (date, task, files changed, test result).

## Task 1 — Aggregate data adapter
> In this repo, add an adapter so the app can load `data/aggregates.json`
> (schema documented in `tools/build_aggregates.py`) when present, falling back
> to the synthetic demo data in `data.js` when it is absent or fails to load.
> The data badge in the header must state which source is active. Add engine
> tests for the adapter's event reconstruction. Run `node tests/engine.test.js`.

## Task 2 — Operator economy panel
> Add an "Operator economy" panel to SkyLens: for the current filters, show how
> often the Operator is present by round type (pistol / eco / bonus / full buy)
> if the data carries it, otherwise by round-clock window. Keep the
> evidence-first style (k/n + confidence). Reuse engine.js for computation and
> add tests. Do not invent data fields that do not exist — check data.js first.

## Task 3 — Accessibility & responsive pass
> Audit index.html/styles.css/app.js for accessibility (labels, focus order,
> contrast, aria for the heatmap) and small-screen layout. Fix what you find,
> keep the visual design intact, and list every change in docs/workflow-log.md.

## Task 4 — Coach brief polish
> Improve `coachBrief` in engine.js: add a "watch-outs" section for tendencies
> with weak evidence and a one-line summary at the top. Update tests accordingly.
