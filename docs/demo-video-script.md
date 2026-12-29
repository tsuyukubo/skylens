# SkyLens demo video — structure & script (≤3:00, YouTube public)

Prepared 2026-12-29. Target runtime 2:40, hard cap 3:00. This hackathon
requires a **public** YouTube video (not unlisted). Narration in English for
the judges; record the live app (GitHub Pages build) at 1080p, cursor visible,
no cuts that hide loading. Do not state any number that is not on screen or in
`README.md` / `docs/workflow-log.md`. In particular: do not claim Junie was
used until a Junie run is actually logged in `docs/workflow-log.md`.

## Shot list & narration

| Time | On screen | Narration (EN) |
|---|---|---|
| 0:00–0:15 | App first paint; zoom/pan to the data badge ("GRID starter aggregates · 857 series scanned") | "This is SkyLens. It turns opponent utility placements and Operator holds into anti-strat calls a VALORANT or Game Changers coach can read in seconds — built on the official GRID starter data: 857 series, aggregate statistics only." |
| 0:15–0:40 | Default team/map view; point at KPI row, then the top tendency card (k/n, Wilson interval, confidence label) | "Every tendency card carries its evidence: how many of the sampled setups it covers, a 95% Wilson confidence interval, and a confidence label. Small samples are automatically downgraded to 'weak evidence', so noise is never presented as a read." |
| 0:40–1:05 | Same card, highlight the anti-strat call text | "And unlike a plain heatmap, each tendency ships with a concrete call: what utility to budget, which round-clock window to act in, and how to trade. Tendency in, anti-strat out." |
| 1:05–1:30 | Heatmap; click the hottest cell, show the cell readout; switch round window 0–20s → 40s+ | "The heatmap sits on original schematic maps. Click any cell for its share of the sample, and slice by round clock — early, mid, late — because a setup at 10 seconds and the same setup at 50 seconds demand different answers." |
| 1:30–1:55 | Change team/map/side filters; focus toggle Utility → Operator; show Predictability Index changing | "Filter by team, map, side, and utility-versus-Operator focus. The Predictability Index scores how concentrated the setups are, zero to one hundred: high means they repeat the same spots and can be pre-cleared. Run it on Cloud9 itself for self-scouting." |
| 1:55–2:20 | Click "Coach brief", show the Markdown dialog, copy/download | "One click exports the current view as a one-page coach brief for the pre-match meeting — tendencies, evidence, and calls, ready to paste." |
| 2:20–2:40 | README "Data" section or method cards; end on app hero | "Under the hood: a Python pipeline joins 1.34 million ability casts and 8,187 Operator kills from the GRID starter data into privacy-safe aggregates — caster positions, never landing spots, no raw data in the repo. SkyLens: read the setup before the round starts." |

## Honesty checklist before recording

- [ ] Badge on screen says GRID aggregates (not synthetic demo). If it says
      synthetic, stop and fix the data load first.
- [ ] Numbers spoken match the screen/README: 857 series, 176 teams, 13 maps,
      1,336,499 ability casts, 8,187 Operator kills, 99.5% supplement join rate.
- [ ] Utility bins described as *caster* positions; landing locations are not
      in the data and must not be implied.
- [ ] JetBrains/Junie mentioned only if `docs/workflow-log.md` records an
      actual Junie run by recording day; otherwise describe the workflow as
      logged, with Junie tasks still pending.
- [ ] Upload as **public** on YouTube (this event's requirement), title
      "SkyLens — Tendency-to-Anti-Strat Scout | Cloud9 x JetBrains Sky's The
      Limit 2026", description links the repo and live demo.

## Recording steps (once push/Pages + Junie status are settled)

1. Open the GitHub Pages URL, verify badge + default view load with real data.
2. Screen-record the shot list in order; keep each filter change on screen
   long enough to read (≥2 s after the UI settles).
3. Record narration separately, align to cuts, check total ≤3:00.
4. Upload public, verify playback + link in a private window, paste the URL
   into the Devpost submission and `docs/workflow-log.md`.
