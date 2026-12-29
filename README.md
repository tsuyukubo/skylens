# SkyLens — Tendency-to-Anti-Strat Scout

**Cloud9 x JetBrains: Sky's The Limit Hackathon 2026 · Category 1 (VAL/GC)**

SkyLens turns opponent utility placements and Operator holds into tendency cards a
VALORANT / Game Changers coach can read in seconds — and, unlike a plain heatmap,
every tendency ships with a concrete **anti-strat call**: what utility to budget,
which round-clock window to act in, and how to trade.

## What it does

- **Tendency cards with evidence** — each card shows the share of sampled setups
  (k/n), a 95% Wilson confidence interval, rounds/series covered, the dominant
  round-clock window (0–20s / 20–40s / 40s+) and the player responsible.
  Small samples are automatically downgraded ("Weak evidence") so noise is never
  presented as a read.
- **Heatmap on original schematic maps** — filter by team, map, side,
  utility-vs-Operator focus and round window; click any cell for its share.
- **Predictability index (0–100)** — concentration of setups in the hottest map cells.
  High means the opponent repeats the same spots and can be pre-cleared.
  Run it on your own team for self-scouting.
- **Anti-strat generator** — rule-based conversion from tendency to call
  (pre-clear utility, deny the Operator line, swing on the bolt cycle).
- **One-page coach brief** — export the current view as Markdown for the
  pre-match meeting.

## Run it

Static site, no build step:

```sh
python3 -m http.server 8000   # then open http://localhost:8000
node tests/engine.test.js     # engine unit tests
node tests/aggregates.test.js # aggregates adapter tests
python3 tools/build_aggregates.py --self-test  # pipeline test, synthetic fixture
```

## Data

The bundled demo dataset (`data.js`) is **synthetic** and labelled as such in the
UI badge. When `data/aggregates.js` is present, `adapter.js` swaps it in and the
badge switches to "GRID starter aggregates · N series scanned"; without it, the
labelled synthetic demo is used. There is no silent mixing of the two.

`tools/build_aggregates.py` computes aggregate statistics from the official
GRID starter data (Sky's The Limit 2026), which stays in a separate checkout
outside this repo (`STL_DATA_DIR`, including `val/`,
`val-ability-supplements/` and `meta/`). It writes `data/aggregates.json`
(documented schema) plus a compact `data/aggregates.js` for the static app.
Only aggregates are ever committed — raw GRID data never enters this repo, per
the data licence (see `.gitignore`).

What the aggregates mean, exactly:

- **Utility bins** are *caster* positions of `player-used-ability` events joined
  to the ability supplement (interpolated position; nearer frame when the
  supplement flags `gap_exceeded`). Landing locations are not in the data and
  are not estimated.
- **Operator bins** are killer positions for Operator kills, weapon-verified
  from the feed (`actor.stateDelta.round.weaponKills`). Round-start Operator
  holdings are in `operator_summary`.
- **Windows** are seconds since the barriers drop (`round-ended-freezetime`):
  early 0–20s, mid 20–40s, late 40s+. Events with no round anchor are
  `unknown`, never guessed.
- **Coordinates** are normalized 0–1 with each map's `map.bounds` from the feed
  and binned to a 16×12 grid. Maps whose bounds cannot be parsed are excluded
  and counted in `totals.excluded`, as are rolled-back games and
  `session_valid: false` games.
- Aggregates are team-level: no player attribution, no individual events.

Status (2026-12-16): the pipeline has run over the full real GRID starter
checkout — 857 series scanned, 176 teams, 13 maps, 1,336,499 ability casts
and 8,187 Operator kills binned (join rate 99.5%; exclusions counted in
`totals.excluded`, incl. 62,351 events from `session_valid: false` games).
The shipped aggregates payload (4.8 MB, split across `data/aggregates-part-*.js`
and reassembled by the `data/aggregates.js` loader) prunes bins with count < 3
(95,258 bins / 524,840 events kept; pruned counts reported in `totals`), so
tendency shares are computed over the kept bins while `slices` retain true
totals. The unpruned `data/aggregates.json` (178 MB) stays local-only
(gitignored). The UI badge now reads "GRID starter aggregates · 857 series
scanned".

## JetBrains tooling & AI disclosure

Development workflow, including which JetBrains tools were used for what, is
logged honestly in [`docs/workflow-log.md`](docs/workflow-log.md). Junie task
briefs live in [`docs/junie-tasks.md`](docs/junie-tasks.md) and project
guidelines for Junie in [`.junie/guidelines.md`](.junie/guidelines.md).
AI coding assistants were used during development; the methodology write-up in
the Devpost submission discloses exactly where.

## License

MIT — see [LICENSE](LICENSE). Schematic maps are original artwork; VALORANT is a
trademark of Riot Games, Inc. This project is not endorsed by Riot Games.
