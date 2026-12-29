/* SkyLens engine — pure tendency analytics. No DOM. Testable in Node and browser. */
(function (root) {
  "use strict";

  function wilson(k, n, z) {
    z = z || 1.96;
    if (!n) return { lo: 0, hi: 0, p: 0 };
    const p = k / n, d = 1 + (z * z) / n;
    const c = p + (z * z) / (2 * n);
    const m = z * Math.sqrt((p * (1 - p) + (z * z) / (4 * n)) / n);
    return { p, lo: Math.max(0, (c - m) / d), hi: Math.min(1, (c + m) / d) };
  }

  function confidenceLabel(n) {
    if (n >= 60) return "Strong evidence";
    if (n >= 30) return "Moderate evidence";
    if (n >= 12) return "Weak evidence";
    return "Too little data";
  }

  /* Predictability 0..100: how much of the sample sits in the hottest 5% of
     cells, rescaled so a uniform spread scores 0 and total concentration 100.
     Coach-readable: "most of their setups live in a handful of spots." */
  function predictabilityIndex(counts) {
    const total = counts.reduce((a, b) => a + b, 0);
    if (!total || !counts.length) return 0;
    const topCells = Math.max(1, Math.ceil(counts.length * 0.05));
    const sorted = [...counts].sort((a, b) => b - a);
    const share = sorted.slice(0, topCells).reduce((a, b) => a + b, 0) / total;
    const baseline = topCells / counts.length;
    return Math.round(100 * Math.max(0, (share - baseline) / (1 - baseline)));
  }

  function filterEvents(events, f) {
    return events.filter((e) =>
      (!f.team || e.team === f.team) &&
      (!f.map || e.map === f.map) &&
      (!f.side || e.side === f.side) &&
      (!f.kind || e.kind === f.kind) &&
      (!f.ability || e.ability === f.ability) &&
      (!f.window || e.window === f.window));
  }

  /* Events may carry a weight (aggregate bins); default weight is 1. */
  function weightOf(e) { return e.weight || 1; }

  /* Bin events into a cols x rows grid over normalized 0..1 coordinates. */
  function heatGrid(events, cols, rows) {
    const grid = new Array(cols * rows).fill(0);
    for (const e of events) {
      const cx = Math.min(cols - 1, Math.max(0, Math.floor(e.x * cols)));
      const cy = Math.min(rows - 1, Math.max(0, Math.floor(e.y * rows)));
      grid[cy * cols + cx] += weightOf(e);
    }
    return grid;
  }

  function zoneName(x, y) {
    const col = x < 0.34 ? "A-side" : x > 0.66 ? "B-side" : "Mid";
    const row = y < 0.34 ? "deep" : y > 0.66 ? "forward" : "central";
    return row + " " + col;
  }

  /* Top tendency cards: group by (kind, ability/weapon, zone), rank by share. */
  function tendencyCards(events, opts) {
    opts = opts || {};
    const limit = opts.limit || 5;
    const groups = new Map();
    for (const e of events) {
      const label = e.kind === "operator" ? "Operator hold" : e.ability;
      const zone = zoneName(e.x, e.y);
      const key = e.kind + "|" + label + "|" + zone + "|" + e.side;
      if (!groups.has(key)) groups.set(key, { kind: e.kind, label, zone, side: e.side, k: 0, windows: {}, players: {}, rounds: new Set() });
      const g = groups.get(key);
      const w = weightOf(e);
      g.k += w; g.windows[e.window] = (g.windows[e.window] || 0) + w;
      if (e.player) g.players[e.player] = (g.players[e.player] || 0) + w;
      if (e.roundId) g.rounds.add(e.roundId);
    }
    const denom = {};
    for (const e of events) {
      const label = e.kind === "operator" ? "Operator hold" : e.ability;
      const key = e.kind + "|" + label + "|" + e.side;
      denom[key] = (denom[key] || 0) + weightOf(e);
    }
    const cards = [...groups.values()].map((g) => {
      const n = denom[g.kind + "|" + g.label + "|" + g.side];
      const w = wilson(g.k, n);
      const topWindow = Object.entries(g.windows).sort((a, b) => b[1] - a[1])[0];
      const topPlayer = Object.entries(g.players).sort((a, b) => b[1] - a[1])[0];
      return {
        ...g, n, share: w.p, ciLo: w.lo, ciHi: w.hi,
        confidence: confidenceLabel(n),
        topWindow: topWindow ? topWindow[0] : null,
        topWindowShare: topWindow ? topWindow[1] / g.k : 0,
        topPlayer: topPlayer ? topPlayer[0] : null, // null = team-level aggregate
        roundsCovered: g.rounds.size,
      };
    });
    cards.sort((a, b) => b.share - a.share || b.k - a.k);
    return cards.slice(0, limit);
  }

  const WINDOW_TEXT = { early: "0–20s", mid: "20–40s", late: "40s+" };

  /* Rule-based anti-strat: turns a tendency into a concrete coach call. */
  function antiStrat(card) {
    const pct = Math.round(card.share * 100);
    const win = WINDOW_TEXT[card.topWindow] || "early round";
    if (card.kind === "operator") {
      return {
        headline: "Deny the " + card.zone + " Operator line",
        steps: [
          "Default a smoke/flash pair for " + card.zone + " before " + win + " — the Operator is there in " + pct + "% of sampled holds (" + card.k + "/" + card.n + ").",
          "Send a drone or recon pulse down the line first; only dry-peek after utility forces the shot or a reposition.",
          "If " + (card.topPlayer || "the Operator player") + " fires and misses, swing on the bolt cycle — do not give a free second angle.",
        ],
      };
    }
    return {
      headline: "Pre-clear the " + card.zone + " " + card.label,
      steps: [
        "Expect " + card.label + " in " + card.zone + " in " + pct + "% of sampled setups (" + card.k + "/" + card.n + "), most often in the " + win + " window.",
        "Budget one piece of break-utility (shock/grenade/drone) for that spot on every " + (card.side === "defense" ? "attack" : "defense") + " round instead of reacting to it.",
        "Route the first contact player wide of " + card.zone + " until the setup is cleared; trade from the second angle.",
      ],
    };
  }

  function windowBreakdown(events) {
    const out = { early: 0, mid: 0, late: 0 };
    for (const e of events) if (out[e.window] !== undefined) out[e.window] += weightOf(e);
    const n = out.early + out.mid + out.late;
    return Object.entries(out).map(([window, k]) => ({ window, k, share: n ? k / n : 0 }));
  }

  function summarize(events) {
    const rounds = new Set(events.map((e) => e.roundId).filter(Boolean));
    const series = new Set(events.map((e) => e.seriesId).filter(Boolean));
    return {
      events: events.reduce((a, e) => a + weightOf(e), 0),
      rounds: rounds.size, series: series.size,
    };
  }

  function coachBrief(meta, cards) {
    const lines = [
      "# Coach Brief — " + meta.team + " on " + meta.map + " (" + meta.side + ")",
      "",
      "Sample: " + meta.summary.events + " events · " + meta.summary.rounds + " rounds · " + meta.summary.series + " series. Predictability index: " + meta.predictability + "/100.",
      "",
    ];
    cards.forEach((c, i) => {
      const a = antiStrat(c);
      lines.push("## " + (i + 1) + ". " + a.headline);
      lines.push("Tendency: " + c.label + " in " + c.zone + " — " + Math.round(c.share * 100) + "% (" + c.k + "/" + c.n + ", 95% CI " +
        Math.round(c.ciLo * 100) + "–" + Math.round(c.ciHi * 100) + "%, " + c.confidence.toLowerCase() + ").");
      a.steps.forEach((s) => lines.push("- " + s));
      lines.push("");
    });
    lines.push("Generated by SkyLens. Verify against VOD before match day.");
    return lines.join("\n");
  }

  const api = { wilson, confidenceLabel, predictabilityIndex, filterEvents, heatGrid, zoneName, tendencyCards, antiStrat, windowBreakdown, summarize, coachBrief, WINDOW_TEXT };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.SkyLensEngine = api;
})(typeof window !== "undefined" ? window : globalThis);
