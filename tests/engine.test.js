const assert = require("assert");
const E = require("../engine.js");

let passed = 0;
function check(name, fn) { fn(); passed++; console.log("ok -", name); }

check("wilson interval contains p and stays in [0,1]", () => {
  const w = E.wilson(60, 100);
  assert.ok(w.lo < 0.6 && w.hi > 0.6 && w.lo >= 0 && w.hi <= 1);
  assert.deepStrictEqual(E.wilson(0, 0), { lo: 0, hi: 0, p: 0 });
});

check("confidence labels downgrade small samples", () => {
  assert.strictEqual(E.confidenceLabel(100), "Strong evidence");
  assert.strictEqual(E.confidenceLabel(30), "Moderate evidence");
  assert.strictEqual(E.confidenceLabel(12), "Weak evidence");
  assert.strictEqual(E.confidenceLabel(3), "Too little data");
});

check("predictability: concentrated > uniform", () => {
  assert.strictEqual(E.predictabilityIndex([100, 0, 0, 0]), 100);
  assert.ok(E.predictabilityIndex([25, 25, 25, 25]) < 5);
  assert.ok(E.predictabilityIndex([70, 10, 10, 10]) > E.predictabilityIndex([40, 30, 20, 10]));
});

const ev = (over) => Object.assign({ team: "T", map: "M", side: "defense", kind: "utility", ability: "Trapwire", player: "p1", window: "early", x: 0.1, y: 0.1, roundId: "r1", seriesId: "s1" }, over);

check("filter + heat grid", () => {
  const events = [ev({}), ev({ x: 0.9, y: 0.9, kind: "operator", ability: "Operator" }), ev({ side: "attack" })];
  assert.strictEqual(E.filterEvents(events, { side: "defense" }).length, 2);
  const grid = E.heatGrid(events, 4, 4);
  assert.strictEqual(grid.reduce((a, b) => a + b, 0), 3);
  assert.strictEqual(grid[0], 2);
});

check("tendency cards rank by share with evidence", () => {
  const events = [];
  for (let i = 0; i < 30; i++) events.push(ev({ roundId: "r" + i }));
  for (let i = 0; i < 10; i++) events.push(ev({ x: 0.9, y: 0.9, window: "late", roundId: "x" + i }));
  const cards = E.tendencyCards(events, { limit: 2 });
  assert.strictEqual(cards[0].k, 30);
  assert.strictEqual(cards[0].n, 40);
  assert.ok(Math.abs(cards[0].share - 0.75) < 1e-9);
  assert.strictEqual(cards[0].topWindow, "early");
  assert.strictEqual(cards[0].roundsCovered, 30);
});

check("anti-strat mentions zone, share and sample", () => {
  const events = Array.from({ length: 20 }, (_, i) => ev({ roundId: "r" + i }));
  const [card] = E.tendencyCards(events);
  const a = E.antiStrat(card);
  assert.ok(a.headline.includes(card.zone));
  assert.ok(a.steps.join(" ").includes("20/20"));
  const op = E.antiStrat({ ...card, kind: "operator", label: "Operator hold" });
  assert.ok(op.headline.includes("Operator"));
});

check("window breakdown + summary + brief", () => {
  const events = [ev({}), ev({ window: "mid", roundId: "r2", seriesId: "s2" }), ev({ window: "late", roundId: "r3" })];
  const wb = E.windowBreakdown(events);
  assert.strictEqual(wb.reduce((a, w) => a + w.k, 0), 3);
  assert.deepStrictEqual(E.summarize(events), { events: 3, rounds: 3, series: 2 });
  const brief = E.coachBrief({ team: "T", map: "M", side: "defense", summary: E.summarize(events), predictability: 42 }, E.tendencyCards(events));
  assert.ok(brief.includes("Coach Brief") && brief.includes("42/100"));
});

console.log(`\n${passed} tests passed`);
