const assert = require("assert");
const E = require("../engine.js");
const A = require("../adapter.js");

let passed = 0;
function check(name, fn) { fn(); passed++; console.log("ok -", name); }

/* Compact aggregates.js encoding, as written by tools/build_aggregates.py. */
const compact = {
  v: 1, source: "GRID starter aggregates", generated: "2026-12-16",
  series_scanned: 856,
  teams: ["Cloud9 GC", "Opponent A"], maps: ["Ascent"],
  abilities: ["Operator", "toxic-screen"],
  sides: ["attack", "defense", "unknown"],
  kinds: ["utility", "operator"],
  windows: ["early", "mid", "late", "unknown"],
  bins: [
    // team, map, side, kind, ability, window, cx, cy, count, rounds, series
    [1, 0, 1, 0, 1, 0, 0.28, 0.29, 60, 55, 20],
    [1, 0, 1, 0, 1, 2, 0.84, 0.79, 20, 19, 12],
    [1, 0, 1, 1, 0, 0, 0.53, 0.71, 40, 38, 18],
    [0, 0, 1, 0, 1, 0, 0.31, 0.42, 10, 10, 4],
  ],
  slices: [
    [1, 0, "", "", "", 120, 80, 25],
    [1, 0, "defense", "", "", 120, 80, 25],
    [0, 0, "", "", "", 10, 10, 4],
  ],
  operator_summary: [],
};

check("compact aggregates convert to weighted team-level events", () => {
  const d = A.convertAggregates(compact);
  assert.strictEqual(d.source, "grid-aggregates");
  assert.ok(d.label.includes("GRID starter aggregates"));
  assert.ok(d.label.includes("856 series"));
  assert.strictEqual(d.defaultTeam, "Opponent A");
  assert.strictEqual(d.defaultMap, "Ascent");
  const ev = d.events[0];
  assert.strictEqual(ev.kind, "utility");
  assert.strictEqual(ev.ability, "Toxic Screen");
  assert.strictEqual(ev.player, null);
  assert.strictEqual(ev.weight, 60);
  assert.strictEqual(d.events[2].kind, "operator");
  assert.strictEqual(d.slices["Opponent A|Ascent|||"].rounds, 80);
});

check("weighted events drive cards, heat grid and summary", () => {
  const d = A.convertAggregates(compact);
  const events = E.filterEvents(d.events, { team: "Opponent A", map: "Ascent", side: "defense" });
  assert.strictEqual(E.summarize(events).events, 120);
  const grid = E.heatGrid(events, 16, 12);
  assert.strictEqual(grid.reduce((a, b) => a + b, 0), 120);
  const cards = E.tendencyCards(events, { limit: 5 });
  const toxic = cards.find((c) => c.label === "Toxic Screen");
  assert.strictEqual(toxic.k, 60);
  assert.strictEqual(toxic.n, 80);
  assert.strictEqual(toxic.topPlayer, null);
  const op = cards.find((c) => c.kind === "operator");
  assert.ok(E.antiStrat(op).steps.join(" ").includes("the Operator player"));
  const wb = E.windowBreakdown(events);
  assert.strictEqual(wb.find((w) => w.window === "early").k, 100);
});

check("documented aggregates.json object shape also converts", () => {
  const d = A.convertAggregates({
    source: "GRID starter aggregates", generated: "2026-12-16", series_scanned: 3,
    bins: [{ team: "T", map: "M", side: "attack", kind: "utility",
             ability: "recon-dart", window: "mid", cx: 0.5, cy: 0.5,
             count: 7, rounds: 7, series: 3 }],
    slices: [{ team: "T", map: "M", side: "", kind: "", window: "",
               events: 7, rounds: 7, series: 3 }],
  });
  assert.strictEqual(d.events[0].ability, "Recon Dart");
  assert.strictEqual(d.events[0].weight, 7);
  assert.strictEqual(d.defaultTeam, "T");
});

check("missing or empty aggregates keep the synthetic demo", () => {
  assert.strictEqual(A.convertAggregates(undefined), null);
  assert.strictEqual(A.convertAggregates({ bins: [] }), null);
  const scope = { SkyLensData: { source: "synthetic-demo" } };
  assert.strictEqual(A.applyAggregates(scope), null);
  assert.strictEqual(scope.SkyLensData.source, "synthetic-demo");
  scope.SKYLENS_AGGREGATES = compact;
  A.applyAggregates(scope);
  assert.strictEqual(scope.SkyLensData.source, "grid-aggregates");
});

console.log(`\n${passed} tests passed`);
