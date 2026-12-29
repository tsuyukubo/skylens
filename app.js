(function () {
  "use strict";
  const E = window.SkyLensEngine, D = window.SkyLensData;
  const $ = (id) => document.getElementById(id);
  const COLS = 16, ROWS = 12;
  let current = { events: [], cards: [], meta: null };

  function uniq(key) { return [...new Set(D.events.map((e) => e[key]))].sort(); }
  function fillSelect(el, values) {
    el.innerHTML = values.map((v) => `<option>${v}</option>`).join("");
  }
  fillSelect($("fTeam"), uniq("team"));
  fillSelect($("fMap"), uniq("map"));
  // Default to the richest slice so first paint already tells a story.
  if (D.defaultTeam && uniq("team").includes(D.defaultTeam)) $("fTeam").value = D.defaultTeam;
  else if (uniq("team").includes("Opponent A")) $("fTeam").value = "Opponent A";
  if (D.defaultMap && uniq("map").includes(D.defaultMap)) $("fMap").value = D.defaultMap;
  else if (uniq("map").includes("Harbor")) $("fMap").value = "Harbor";
  $("dataBadge").textContent = D.label;

  function filters() {
    return { team: $("fTeam").value, map: $("fMap").value, side: $("fSide").value, kind: $("fKind").value, window: $("fWindow").value };
  }

  function heatColor(t) {
    if (t <= 0) return "rgba(21,50,86,0.25)";
    const stops = [[13,33,56],[21,94,134],[34,184,240],[165,236,255]];
    const x = Math.min(0.999, t) * (stops.length - 1), i = Math.floor(x), f = x - i;
    const c = stops[i].map((a, j) => Math.round(a + (stops[i + 1][j] - a) * f));
    return `rgba(${c[0]},${c[1]},${c[2]},${0.35 + 0.65 * t})`;
  }

  function drawMap(events) {
    const grid = E.heatGrid(events, COLS, ROWS);
    const max = Math.max(1, ...grid);
    const W = 640, H = 480, cw = W / COLS, ch = H / ROWS;
    let s = "";
    // Original schematic: two sites, mid corridor, spawn bands.
    s += `<rect x="0" y="0" width="${W}" height="${H}" fill="#081426"/>`;
    s += `<rect x="30" y="40" width="170" height="150" rx="14" fill="none" stroke="#2b4a7d" stroke-width="2"/>`;
    s += `<rect x="440" y="40" width="170" height="150" rx="14" fill="none" stroke="#2b4a7d" stroke-width="2"/>`;
    s += `<path d="M200 115 H440 M320 115 V330 M120 190 V400 M520 190 V400 M120 400 H520" stroke="#2b4a7d" stroke-width="26" stroke-linecap="round" fill="none" opacity="0.55"/>`;
    s += `<text x="48" y="70" fill="#7dd8fc" font-size="20" font-weight="700">A</text>`;
    s += `<text x="458" y="70" fill="#7dd8fc" font-size="20" font-weight="700">B</text>`;
    s += `<text x="330" y="250" fill="#93a7c9" font-size="14">MID</text>`;
    s += `<text x="48" y="452" fill="#93a7c9" font-size="13">DEFENSE SPAWN</text>`;
    s += `<text x="470" y="452" fill="#93a7c9" font-size="13">ATTACK SPAWN</text>`;
    for (let y = 0; y < ROWS; y++) for (let x = 0; x < COLS; x++) {
      const v = grid[y * COLS + x];
      s += `<rect class="cell" data-x="${x}" data-y="${y}" data-v="${v}" x="${x * cw + 1}" y="${y * ch + 1}" width="${cw - 2}" height="${ch - 2}" rx="4" fill="${heatColor(v / max)}" style="cursor:pointer"><title>${v} events</title></rect>`;
    }
    $("mapSvg").innerHTML = s;
    $("mapSvg").querySelectorAll(".cell").forEach((cell) => {
      cell.addEventListener("click", () => {
        const v = Number(cell.dataset.v), total = events.length || 1;
        const zone = E.zoneName((Number(cell.dataset.x) + 0.5) / COLS, (Number(cell.dataset.y) + 0.5) / ROWS);
        $("cellReadout").textContent = `${zone}: ${v} of ${events.length} sampled events (${Math.round(100 * v / total)}%).`;
      });
    });
    return grid;
  }

  function confClass(label) {
    return label.startsWith("Strong") ? "strong" : label.startsWith("Moderate") ? "moderate" : label.startsWith("Weak") ? "weak" : "low";
  }

  function render() {
    const f = filters();
    const events = E.filterEvents(D.events, f);
    const cards = E.tendencyCards(events, { limit: 5 });
    let summary = E.summarize(events);
    // Aggregate mode: exact distinct rounds/series come from slice totals
    // (bins alone cannot de-duplicate rounds across cells).
    if (D.slices) {
      const slice = D.slices[[f.team, f.map, f.side, f.kind, f.window].join("|")];
      if (slice) summary = { events: slice.events, rounds: slice.rounds, series: slice.series };
    }
    const grid = drawMap(events);
    const pred = E.predictabilityIndex(grid);
    current = { events, cards, meta: { team: f.team, map: f.map, side: f.side || "both sides", summary, predictability: pred } };

    $("mapTitle").textContent = `${f.team} · ${f.map} · ${f.side || "both sides"}`;
    $("kpis").innerHTML = [
      [summary.events, "Events sampled", ""],
      [summary.rounds, "Rounds covered", ""],
      [summary.series, "Series covered", ""],
      [pred + "/100", "Predictability index", pred >= 55 ? "good" : "accent"],
    ].map(([v, l, c]) => `<div class="kpi"><div class="v ${c}">${v}</div><div class="l">${l}</div></div>`).join("");

    $("windows").innerHTML = E.windowBreakdown(events).map((w) =>
      `<div class="win"><strong>${E.WINDOW_TEXT[w.window]}</strong> <span>${w.k} events · ${Math.round(w.share * 100)}%</span><div class="bar"><i style="width:${Math.round(w.share * 100)}%"></i></div></div>`).join("");

    $("cards").innerHTML = cards.length ? cards.map((c) => {
      const a = E.antiStrat(c);
      return `<article class="tcard">
        <div class="row"><h3>${c.label} — ${c.zone}</h3><span class="tag ${c.kind}">${c.kind}</span></div>
        <div class="row"><div class="share">${Math.round(c.share * 100)}%</div>
        <div class="evidence">${c.k}/${c.n} sampled · 95% CI ${Math.round(c.ciLo * 100)}–${Math.round(c.ciHi * 100)}%<br>
        <span class="conf ${confClass(c.confidence)}">${c.confidence}</span> · mostly ${E.WINDOW_TEXT[c.topWindow] || c.topWindow} (${Math.round(c.topWindowShare * 100)}%) · ${c.topPlayer || "team-level aggregate"}</div></div>
        <div class="anti"><h4><i data-lucide="swords"></i>Anti-strat: ${a.headline}</h4>
        <ul>${a.steps.map((s) => `<li>${s}</li>`).join("")}</ul></div>
      </article>`;
    }).join("") : `<div class="card empty">No events match these filters yet. Widen the sample to see tendencies.</div>`;
    if (window.lucide) lucide.createIcons();
  }

  ["fTeam", "fMap", "fSide", "fKind", "fWindow"].forEach((id) => $(id).addEventListener("change", render));

  $("briefBtn").addEventListener("click", () => {
    $("briefText").value = E.coachBrief(current.meta, current.cards);
    $("briefDialog").showModal();
  });
  $("briefClose").addEventListener("click", () => $("briefDialog").close());
  $("briefCopy").addEventListener("click", async () => {
    await navigator.clipboard.writeText($("briefText").value);
    $("briefCopy").textContent = "Copied";
    setTimeout(() => { $("briefCopy").innerHTML = '<i data-lucide="copy"></i>Copy'; lucide.createIcons(); }, 1500);
  });
  $("briefDownload").addEventListener("click", () => {
    const blob = new Blob([$("briefText").value], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "skylens-coach-brief.md"; a.click();
    URL.revokeObjectURL(a.href);
  });

  render();
})();
