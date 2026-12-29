/* Demo dataset — SYNTHETIC, generated deterministically for UI development.
   Final submission replaces this with aggregate statistics computed from the
   official GRID starter data (aggregates only; raw GRID data is never bundled). */
(function (root) {
  "use strict";
  function mulberry32(seed) {
    return function () {
      seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const rand = mulberry32(20261216);
  function gauss(mu, sigma) {
    const u = Math.max(rand(), 1e-9), v = rand();
    return mu + sigma * Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  const clamp01 = (v) => Math.min(0.98, Math.max(0.02, v));

  /* Each profile = a planted tendency so the demo tells a readable story. */
  const PROFILES = [
    { team: "Opponent A", map: "Harbor", side: "defense", kind: "utility", ability: "Trapwire", player: "sentinel-1", cx: 0.18, cy: 0.30, spread: 0.09, count: 74, windows: [0.8, 0.15, 0.05] },
    { team: "Opponent A", map: "Harbor", side: "defense", kind: "utility", ability: "Alarm Bot", player: "sentinel-1", cx: 0.82, cy: 0.24, spread: 0.11, count: 41, windows: [0.7, 0.2, 0.1] },
    { team: "Opponent A", map: "Harbor", side: "defense", kind: "operator", ability: "Operator", player: "duelist-1", cx: 0.50, cy: 0.78, spread: 0.10, count: 58, windows: [0.78, 0.16, 0.06] },
    { team: "Opponent A", map: "Harbor", side: "attack", kind: "utility", ability: "Recon Dart", player: "initiator-1", cx: 0.30, cy: 0.62, spread: 0.10, count: 36, windows: [0.55, 0.35, 0.10] },
    { team: "Opponent A", map: "Foundry", side: "defense", kind: "utility", ability: "Turret", player: "sentinel-2", cx: 0.76, cy: 0.36, spread: 0.09, count: 49, windows: [0.85, 0.10, 0.05] },
    { team: "Opponent A", map: "Foundry", side: "defense", kind: "operator", ability: "Operator", player: "duelist-1", cx: 0.22, cy: 0.72, spread: 0.09, count: 33, windows: [0.45, 0.40, 0.15] },
    { team: "Cloud9 (self)", map: "Harbor", side: "defense", kind: "utility", ability: "Trapwire", player: "c9-sentinel", cx: 0.24, cy: 0.42, spread: 0.13, count: 52, windows: [0.6, 0.3, 0.1] },
    { team: "Cloud9 (self)", map: "Harbor", side: "defense", kind: "operator", ability: "Operator", player: "c9-duelist", cx: 0.58, cy: 0.66, spread: 0.14, count: 44, windows: [0.5, 0.35, 0.15] },
    { team: "Opponent B", map: "Harbor", side: "defense", kind: "utility", ability: "Barrier Mesh", player: "sentinel-3", cx: 0.48, cy: 0.20, spread: 0.08, count: 63, windows: [0.9, 0.08, 0.02] },
    { team: "Opponent B", map: "Harbor", side: "defense", kind: "operator", ability: "Operator", player: "duelist-2", cx: 0.84, cy: 0.80, spread: 0.09, count: 47, windows: [0.82, 0.12, 0.06] },
  ];
  const WINDOWS = ["early", "mid", "late"];
  const events = [];
  let roundSeq = 0;
  for (const p of PROFILES) {
    for (let i = 0; i < p.count; i++) {
      const r = rand();
      const window = r < p.windows[0] ? WINDOWS[0] : r < p.windows[0] + p.windows[1] ? WINDOWS[1] : WINDOWS[2];
      events.push({
        team: p.team, map: p.map, side: p.side, kind: p.kind, ability: p.ability,
        player: p.player, window,
        x: clamp01(gauss(p.cx, p.spread)), y: clamp01(gauss(p.cy, p.spread)),
        roundId: p.team + "-" + p.map + "-r" + (roundSeq++ % 96),
        seriesId: p.team + "-s" + (1 + Math.floor(rand() * 6)),
      });
    }
  }
  root.SkyLensData = { events, source: "synthetic-demo", label: "Synthetic demo data — GRID aggregates plug in here" };
})(typeof window !== "undefined" ? window : globalThis);
