# SkyLens — Junie project guidelines

You are working on SkyLens, a VALORANT tactical scouting tool for the
Cloud9 x JetBrains hackathon (Category 1). Read README.md first.

## Architecture
- `engine.js` — pure analytics (no DOM), UMD so Node tests and the browser share it.
- `app.js` — DOM rendering only; all computation goes through the engine.
- `data.js` — synthetic demo data (labelled). Real GRID aggregates come from
  `tools/build_aggregates.py` → `data/aggregates.json`.
- `tests/engine.test.js` — plain Node asserts, no framework.

## Rules
- Never commit GRID starter data or extracts of it (see .gitignore). Aggregates only.
- Every insight shown to a coach must carry sample size (k/n) and a confidence label.
- Keep the UI readable in seconds: big numbers, plain English, no jargon without explanation.
- Icons: Lucide only, no emoji icons.
- Run `node tests/engine.test.js` after every change; add tests for new engine logic.
- Do not claim features that are not implemented; update docs/workflow-log.md with
  what you actually changed.
