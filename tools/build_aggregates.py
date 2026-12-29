#!/usr/bin/env python3
"""Build aggregate statistics from the official GRID starter data.

Input : STL_DATA_DIR (or --data-dir) pointing at a checkout of
        cloud9esports/stl-hackathon-2026-grid-starter, kept OUTSIDE this repo.
        The checkout must include val/, val-ability-supplements/ and meta/.
Output: data/aggregates.json  (documented schema below)
        data/aggregates.js    (compact encoding of the same aggregates,
                               loaded by the static app; see adapter.js)

Licence: raw GRID events/positions are never copied into this repository.
Only aggregate counts are written ("aggregate results are fine to commit",
starter README). Positions are binned into a coarse grid and individual
events, players and rounds are not recoverable from the output.

Method
------
- Ability bins: GRID `player-used-ability` events joined to the ability
  supplement on grid_event_id. The binned position is the *caster* position
  (supplement `interpolated`, or the nearer frame when quality is
  `gap_exceeded`, per the supplement README). Landing locations are not in
  the data and are not estimated.
- Operator bins: `player-killed-player` events whose kill weapon is the
  Operator. In the real feed (verified 2026-12-16) the weapon is the key
  incremented in `actor.stateDelta.round.weaponKills`; the killer position
  comes from the delta player state. Fallback: killer inventory contains an
  Operator with no named weapon, counted separately in
  totals.operator_kills_weapon_unverified.
- Operator summary: at each round start with a full state, whether each
  team had a player holding an Operator.
- Round-clock windows: seconds since `round-ended-freezetime` (fallback:
  `game-started-round`), bucketed early 0-20s / mid 20-40s / late 40s+.
  Casts before the barriers drop count as early and are tallied in
  totals.pre_round_casts. Events with no round anchor get window "unknown"
  rather than a guessed window.
- Side: `actor.state.side` ("attacker"/"defender") on player events when
  present; else team side from the event state; otherwise derived from the
  roster starting side and the round number (rounds 1-12 starting side,
  13-24 swapped; overtime is left "unknown"). Source counts are in
  totals.side_source.
- Coordinates: normalized 0..1 with the game's `map.bounds` from the feed.
  If bounds for a map cannot be parsed from the data, that map's events are
  excluded and counted (totals.excluded.no_map_bounds) — never guessed.
- Rolled-back games (`series-!started-game`) and games whose meta
  session_valid is false are excluded and counted.

Aggregate schema (aggregates.json):
{
  "source": "GRID starter aggregates",
  "generated": "YYYY-MM-DD",
  "series_scanned": int,
  "bin_grid": {"cols": int, "rows": int},
  "totals": {...measured counters, incl. excluded reasons...},
  "map_bounds": {map: {"min_x","min_y","max_x","max_y","variants"}},
  "bins": [ {"team","map","side","kind","ability","window",
             "cx","cy",            # bin centre, normalized 0..1 per map bounds
             "count", "rounds", "series"} ],
  "slices": [ {"team","map","side","kind","window",
               "events","rounds","series"} ],   # "" = rolled up over that axis
  "operator_summary": [ {"team","map","side","rounds_observed",
                         "rounds_with_operator","operator_kills"} ]
}
kind is "utility" (ability casts) or "operator" (Operator kills).
side is "attack" / "defense" / "unknown"; window is
"early" / "mid" / "late" / "unknown".

Usage:
  STL_DATA_DIR=../stl-hackathon-2026-grid-starter python3 tools/build_aggregates.py
  python3 tools/build_aggregates.py --self-test   # synthetic fixture, no GRID data
  python3 tools/build_aggregates.py --limit-series 5   # smoke run
"""
import argparse
import collections
import csv
import datetime
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time

PROJECT_DIR = pathlib.Path(__file__).resolve().parent.parent
SIDES = ("attack", "defense", "unknown")
WINDOWS = ("early", "mid", "late", "unknown")
KINDS = ("utility", "operator")


# --------------------------------------------------------------------------
# Input helpers
# --------------------------------------------------------------------------

def open_jsonl(path):
    """Stream JSON Lines from a plain .jsonl or .jsonl.zst file."""
    path = pathlib.Path(path)
    if path.suffix != ".zst":
        return open(path, "rt", encoding="utf-8")
    try:
        from compression import zstd  # Python 3.14+
        return zstd.open(path, "rt", encoding="utf-8")
    except ImportError:
        pass
    try:
        import zstandard
        return zstandard.open(path, "rt", encoding="utf-8")
    except ImportError:
        pass
    # Fallback from the starter README: pipe the decompressed stream.
    proc = subprocess.Popen(["zstd", "-dc", str(path)],
                            stdout=subprocess.PIPE, text=True, encoding="utf-8")

    class _ProcStream:
        def __iter__(self):
            return iter(proc.stdout)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            proc.stdout.close()
            proc.wait()

    return _ProcStream()


def parse_ts(value):
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(
            str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def normalize_side(value):
    if not value:
        return None
    v = str(value).strip().lower()
    if "att" in v:
        return "attack"
    if "def" in v:
        return "defense"
    return None


def parse_bounds(bounds):
    """Return (min_x, min_y, max_x, max_y) from a map.bounds value, or None.

    The exact bounds shape is not documented in the starter README, so the
    common shapes are tried and anything else is reported as unparseable
    instead of guessed.
    """
    if bounds is None:
        return None
    try:
        if isinstance(bounds, (list, tuple)) and len(bounds) == 4:
            vals = tuple(float(v) for v in bounds)
        elif isinstance(bounds, dict):
            def pt(d):
                return float(d["x"]), float(d["y"])
            if "min" in bounds and "max" in bounds:
                (x0, y0), (x1, y1) = pt(bounds["min"]), pt(bounds["max"])
                vals = (x0, y0, x1, y1)
            elif "x" in bounds and "y" in bounds and isinstance(bounds["x"], dict):
                vals = (float(bounds["x"]["min"]), float(bounds["y"]["min"]),
                        float(bounds["x"]["max"]), float(bounds["y"]["max"]))
            else:
                lower = {str(k).lower().replace("_", ""): v for k, v in bounds.items()}
                vals = (float(lower["minx"]), float(lower["miny"]),
                        float(lower["maxx"]), float(lower["maxy"]))
        else:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    min_x, min_y, max_x, max_y = vals
    if max_x <= min_x or max_y <= min_y:
        return None
    return vals


def find_by_id(obj, target_id, want_keys=()):
    """Best dict with id == target_id inside obj (most want_keys present)."""
    if target_id is None:
        return None
    best, best_score = None, -1
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            if str(cur.get("id")) == str(target_id):
                score = sum(1 for k in want_keys if k in cur)
                if score > best_score:
                    best, best_score = cur, score
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)
    return best


def strings_under(obj, key_hints):
    """All string values in subtrees stored under keys matching key_hints."""
    out = []

    def collect(node):
        if isinstance(node, str):
            out.append(node)
        elif isinstance(node, dict):
            for v in node.values():
                collect(v)
        elif isinstance(node, list):
            for v in node:
                collect(v)

    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            for k, v in cur.items():
                if any(h in str(k).lower() for h in key_hints):
                    collect(v)
                else:
                    stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)
    return out


def inventory_has_operator(player):
    if not player:
        return False
    names = strings_under(player, ("inventory", "item", "weapon", "equipment"))
    return any("operator" in n.lower() for n in names)


def weapon_name(event):
    names = strings_under(
        {k: event.get(k) for k in ("weapon", "item", "damageSource", "cause")
         if event.get(k) is not None},
        ("weapon", "item", "damage", "cause", "name", "id", "type"))
    if names:
        return names[0]
    # Real GRID feed (verified 2026-12-16 on the starter data): the kill
    # weapon is the key incremented in actor.stateDelta.<segment>.weaponKills.
    delta = (event.get("actor") or {}).get("stateDelta") or {}
    for segment in ("round", "game", "series"):
        wk = (delta.get(segment) or {}).get("weaponKills") or {}
        if wk:
            return next(iter(wk))
    return None


def position_of(node):
    if not isinstance(node, dict):
        return None
    pos = node.get("position")
    if isinstance(pos, dict) and "x" in pos and "y" in pos:
        try:
            return float(pos["x"]), float(pos["y"])
        except (TypeError, ValueError):
            return None
    return None


def cast_position(cast):
    """Caster position per supplement quality rules; None if unusable."""
    quality = cast.get("quality")
    interp = cast.get("interpolated") or {}
    frames = [f for f in (cast.get("frame_before"), cast.get("frame_after")) if f]
    nearer = min(frames, key=lambda f: abs(f.get("offset_ms", 10 ** 9))) if frames else None
    if quality == "missing_both":
        return None
    if quality == "gap_exceeded":
        return position_of(nearer) if nearer else None
    pos = position_of(interp)
    if pos:
        return pos
    return position_of(nearer) if nearer else None


# --------------------------------------------------------------------------
# Metadata
# --------------------------------------------------------------------------

def load_meta(data_dir):
    games, rosters, roster_by_player = {}, {}, {}
    meta = data_dir / "meta"
    games_csv = meta / "games.csv"
    if games_csv.exists():
        with open(games_csv, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("title") != "val":
                    continue
                games[(row["series_id"], row["game_id"])] = row
    rosters_csv = meta / "rosters.csv"
    if rosters_csv.exists():
        with open(rosters_csv, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("title") != "val":
                    continue
                rosters[(row["series_id"], row["game_id"], row["player_id"])] = row
                roster_by_player[(row["series_id"], row["player_id"])] = row
    return games, rosters, roster_by_player


def discover_series(data_dir):
    """[(series_id, feed_path, supplement_path_or_None)] from val/series.csv,
    falling back to globbing val/ (used by the self-test fixture)."""
    val_dir = data_dir / "val"
    series_csv = val_dir / "series.csv"
    out = []
    if series_csv.exists():
        with open(series_csv, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                feed = data_dir / row["file"]
                supp = row.get("ability_supplement") or ""
                out.append((row["series_id"], feed,
                            (data_dir / supp) if supp else None))
        return out
    for feed in sorted(val_dir.glob("events_*_grid.jsonl*")):
        sid = feed.name.split("_")[1]
        supp = None
        for cand in (data_dir / "val-ability-supplements" / f"{sid}.jsonl.zst",
                     data_dir / "val-ability-supplements" / f"{sid}.jsonl"):
            if cand.exists():
                supp = cand
                break
        out.append((sid, feed, supp))
    return out


# --------------------------------------------------------------------------
# Aggregation
# --------------------------------------------------------------------------

class Aggregator:
    def __init__(self, cols=16, rows=12, min_bin_count=1):
        self.cols, self.rows = cols, rows
        self.min_bin_count = min_bin_count
        self.bins = {}          # key -> {count, rounds:set, series:set}
        self.slices = {}        # (team,map,side,kind,window) -> {...}
        self.operator = {}      # (team,map,side) -> counters + round sets
        self.bounds_votes = collections.defaultdict(collections.Counter)
        self.totals = collections.Counter()
        self.excluded = collections.Counter()
        self.side_source = collections.Counter()
        self.quality = collections.Counter()
        self.teams, self.maps = set(), set()

    def bounds_for(self, map_name):
        votes = self.bounds_votes.get(map_name)
        if not votes:
            return None
        return votes.most_common(1)[0][0]

    def add(self, rec):
        """rec: team,map,side,kind,ability,window,x,y (raw),series,round_id"""
        bounds = self.bounds_for(rec["map"])
        if bounds is None:
            self.excluded["no_map_bounds"] += 1
            return False
        min_x, min_y, max_x, max_y = bounds
        nx = (rec["x"] - min_x) / (max_x - min_x)
        ny = (rec["y"] - min_y) / (max_y - min_y)
        if not (-0.05 <= nx <= 1.05 and -0.05 <= ny <= 1.05):
            self.excluded["position_outside_bounds"] += 1
            return False
        cx_i = min(self.cols - 1, max(0, int(nx * self.cols)))
        cy_i = min(self.rows - 1, max(0, int(ny * self.rows)))
        key = (rec["team"], rec["map"], rec["side"], rec["kind"],
               rec["ability"], rec["window"], cx_i, cy_i)
        b = self.bins.setdefault(key, {"count": 0, "rounds": set(), "series": set()})
        b["count"] += 1
        if rec.get("round_id"):
            b["rounds"].add(rec["round_id"])
        b["series"].add(rec["series"])
        self.teams.add(rec["team"])
        self.maps.add(rec["map"])
        # Slice totals with rollups over side/kind/window ("" = all).
        for side in (rec["side"], ""):
            for kind in (rec["kind"], ""):
                for window in (rec["window"], ""):
                    skey = (rec["team"], rec["map"], side, kind, window)
                    s = self.slices.setdefault(
                        skey, {"events": 0, "rounds": set(), "series": set()})
                    s["events"] += 1
                    if rec.get("round_id"):
                        s["rounds"].add(rec["round_id"])
                    s["series"].add(rec["series"])
        return True

    def operator_round(self, team, map_name, side, round_id, has_operator):
        o = self.operator.setdefault((team, map_name, side), {
            "rounds_observed": set(), "rounds_with_operator": set(),
            "operator_kills": 0})
        o["rounds_observed"].add(round_id)
        if has_operator:
            o["rounds_with_operator"].add(round_id)

    def operator_kill(self, team, map_name, side):
        o = self.operator.setdefault((team, map_name, side), {
            "rounds_observed": set(), "rounds_with_operator": set(),
            "operator_kills": 0})
        o["operator_kills"] += 1

    def finish(self, series_scanned):
        bins, pruned_bins, pruned_events = [], 0, 0
        for (team, map_name, side, kind, ability, window, cx_i, cy_i), b in \
                sorted(self.bins.items()):
            if b["count"] < self.min_bin_count:
                pruned_bins += 1
                pruned_events += b["count"]
                continue
            bins.append({
                "team": team, "map": map_name, "side": side, "kind": kind,
                "ability": ability, "window": window,
                "cx": round((cx_i + 0.5) / self.cols, 4),
                "cy": round((cy_i + 0.5) / self.rows, 4),
                "count": b["count"], "rounds": len(b["rounds"]),
                "series": len(b["series"]),
            })
        slices = [{
            "team": t, "map": m, "side": s, "kind": k, "window": w,
            "events": v["events"], "rounds": len(v["rounds"]),
            "series": len(v["series"]),
        } for (t, m, s, k, w), v in sorted(self.slices.items())]
        operator_summary = [{
            "team": t, "map": m, "side": s,
            "rounds_observed": len(v["rounds_observed"]),
            "rounds_with_operator": len(v["rounds_with_operator"]),
            "operator_kills": v["operator_kills"],
        } for (t, m, s), v in sorted(self.operator.items())]
        map_bounds = {}
        for map_name, votes in sorted(self.bounds_votes.items()):
            (min_x, min_y, max_x, max_y), _ = votes.most_common(1)[0]
            map_bounds[map_name] = {
                "min_x": min_x, "min_y": min_y, "max_x": max_x, "max_y": max_y,
                "variants": len(votes)}
        totals = dict(self.totals)
        totals.update({
            "bins": len(bins),
            "bin_events": sum(b["count"] for b in bins),
            "pruned_bins": pruned_bins,
            "pruned_events": pruned_events,
            "teams": len(self.teams),
            "maps": len(self.maps),
            "excluded": dict(self.excluded),
            "side_source": dict(self.side_source),
            "supplement_quality": dict(self.quality),
        })
        return {
            "source": "GRID starter aggregates",
            "generated": datetime.date.today().isoformat(),
            "series_scanned": series_scanned,
            "bin_grid": {"cols": self.cols, "rows": self.rows},
            "min_bin_count": self.min_bin_count,
            "totals": totals,
            "map_bounds": map_bounds,
            "bins": bins,
            "slices": slices,
            "operator_summary": operator_summary,
        }


def compact_js(payload):
    """Compact encoding for the static app (adapter.js decodes it)."""
    teams = sorted({b["team"] for b in payload["bins"]})
    maps = sorted({b["map"] for b in payload["bins"]})
    abilities = sorted({b["ability"] for b in payload["bins"]})
    ti = {t: i for i, t in enumerate(teams)}
    mi = {m: i for i, m in enumerate(maps)}
    ai = {a: i for i, a in enumerate(abilities)}
    compact = {
        "v": 1,
        "source": payload["source"],
        "generated": payload["generated"],
        "series_scanned": payload["series_scanned"],
        "bin_grid": payload["bin_grid"],
        "totals": payload["totals"],
        "teams": teams, "maps": maps, "abilities": abilities,
        "sides": list(SIDES), "kinds": list(KINDS), "windows": list(WINDOWS),
        "bins": [[ti[b["team"]], mi[b["map"]], SIDES.index(b["side"]),
                  KINDS.index(b["kind"]), ai[b["ability"]],
                  WINDOWS.index(b["window"]), b["cx"], b["cy"],
                  b["count"], b["rounds"], b["series"]]
                 for b in payload["bins"]],
        "slices": [[ti[s["team"]], mi[s["map"]], s["side"], s["kind"],
                    s["window"], s["events"], s["rounds"], s["series"]]
                   for s in payload["slices"] if s["team"] in ti and s["map"] in mi],
        "operator_summary": payload["operator_summary"],
    }
    return ("/* Generated by tools/build_aggregates.py — aggregate statistics only.\n"
            "   Raw GRID data is never bundled. Do not edit by hand. */\n"
            "window.SKYLENS_AGGREGATES = "
            + json.dumps(compact, ensure_ascii=False, separators=(",", ":"))
            + ";\n")


# --------------------------------------------------------------------------
# Per-series processing
# --------------------------------------------------------------------------

class SeriesProcessor:
    def __init__(self, agg, games, rosters, roster_by_player):
        self.agg = agg
        self.games = games
        self.rosters = rosters
        self.roster_by_player = roster_by_player

    def game_row(self, series_id, game_id):
        return self.games.get((series_id, game_id))

    def game_valid(self, series_id, game_id):
        row = self.game_row(series_id, game_id)
        if row is None:
            return None  # unknown to meta; include but tally
        return str(row.get("session_valid", "")).lower() == "true"

    def roster(self, series_id, game_id, player_id):
        return (self.rosters.get((series_id, game_id, player_id))
                or self.roster_by_player.get((series_id, player_id)))

    def resolve_side(self, state, team_id, roster_row, round_index, side_hint=None):
        # Real feed: actor.state.side is "attacker"/"defender" on player events.
        hinted = normalize_side(side_hint)
        if hinted:
            self.agg.side_source["actor_state"] += 1
            return hinted
        if team_id is not None:
            team = find_by_id(state, team_id, want_keys=("side", "name"))
            side = normalize_side(team.get("side")) if team else None
            if side:
                self.agg.side_source["state"] += 1
                return side
        start = normalize_side(roster_row.get("side")) if roster_row else None
        if start and round_index:
            if round_index <= 12:
                self.agg.side_source["derived_regulation"] += 1
                return start
            if round_index <= 24:
                self.agg.side_source["derived_regulation"] += 1
                return "defense" if start == "attack" else "attack"
        self.agg.side_source["unknown"] += 1
        return "unknown"

    def window_for(self, round_state, ts):
        if not round_state or ts is None:
            return "unknown"
        anchor = round_state.get("freeze_end") or round_state.get("round_start")
        if anchor is None:
            return "unknown"
        elapsed = ts - anchor
        if elapsed < 0:
            self.agg.totals["pre_round_casts"] += 1
            return "early"
        if elapsed < 20:
            return "early"
        if elapsed < 40:
            return "mid"
        return "late"

    def collect_bounds(self, state):
        if not isinstance(state, dict):
            return
        for game in state.get("games") or []:
            if not isinstance(game, dict):
                continue
            map_info = game.get("map") or {}
            name = map_info.get("name")
            bounds = parse_bounds(map_info.get("bounds"))
            if name and bounds:
                self.agg.bounds_votes[name][bounds] += 1

    def operator_snapshot(self, series_id, game_id, state, round_index, round_id):
        """Round-start Operator holdings from a full state, if structure allows."""
        if not isinstance(state, dict):
            return
        for game in state.get("games") or []:
            if not isinstance(game, dict) or str(game.get("id")) != str(game_id):
                continue
            map_row = self.game_row(series_id, game_id)
            map_name = (map_row or {}).get("map") or (game.get("map") or {}).get("name")
            if not map_name:
                continue
            for team in game.get("teams") or []:
                if not isinstance(team, dict):
                    continue
                players = team.get("players") or []
                if not players:
                    continue
                roster_row = None
                for p in players:
                    roster_row = self.roster(series_id, game_id, p.get("id"))
                    if roster_row:
                        break
                team_name = (roster_row or {}).get("team_name") or team.get("name")
                if not team_name:
                    continue
                side = self.resolve_side(state, team.get("id"), roster_row, round_index)
                has_op = any(inventory_has_operator(p) for p in players)
                self.agg.operator_round(team_name, map_name, side, round_id, has_op)

    def process(self, series_id, feed_path, supplement_path):
        agg = self.agg
        casts = {}
        if supplement_path and pathlib.Path(supplement_path).exists():
            agg.totals["series_with_supplement"] += 1
            with open_jsonl(supplement_path) as f:
                for line in f:
                    if not line.strip():
                        continue
                    cast = json.loads(line)
                    agg.totals["supplement_casts"] += 1
                    agg.quality[cast.get("quality") or "unknown"] += 1
                    if cast.get("in_grid") and cast.get("grid_event_id"):
                        casts[cast["grid_event_id"]] = cast
                    else:
                        agg.excluded["supplement_not_in_grid"] += 1
        else:
            agg.totals["series_without_supplement"] += 1

        buffered = []       # records held until series end (rollback safety)
        rolled_back = set()
        rounds = {}         # game_id -> {index, round_start, freeze_end}
        current_game = None

        with open_jsonl(feed_path) as f:
            for line in f:
                if not line.strip():
                    continue
                env = json.loads(line)
                agg.totals["envelopes"] += 1
                ts = parse_ts(env.get("occurredAt"))
                for event in env.get("events") or []:
                    agg.totals["events_total"] += 1
                    etype = event.get("type") or ""
                    state = event.get("seriesState") or {}
                    self.collect_bounds(state)
                    actor = event.get("actor") or {}
                    target = event.get("target") or {}

                    if etype == "grid-started-feed":
                        agg.totals["feed_sessions"] += 1
                        current_game = None
                        continue
                    if etype == "series-started-game":
                        current_game = target.get("id") or current_game
                        continue
                    if etype == "series-!started-game":
                        gid = target.get("id")
                        if gid:
                            rolled_back.add(str(gid))
                        continue
                    if etype == "game-started-round":
                        gid = str(actor.get("id") or current_game or "")
                        current_game = gid or current_game
                        r = rounds.setdefault(gid, {"index": 0})
                        r["index"] += 1
                        r["round_start"] = ts
                        r["freeze_end"] = None
                        if event.get("includesFullState") and gid:
                            self.operator_snapshot(
                                series_id, gid, state, r["index"],
                                (series_id, gid, r["index"]))
                        continue
                    if etype == "round-ended-freezetime":
                        gid = str(current_game or "")
                        r = rounds.setdefault(gid, {"index": 0})
                        r["freeze_end"] = ts
                        continue
                    if etype == "round-started-freezetime":
                        gid = str(current_game or "")
                        r = rounds.setdefault(gid, {"index": 0})
                        if r.get("round_start") is None:
                            r["round_start"] = ts
                        continue

                    if etype == "player-used-ability":
                        agg.totals["ability_events_grid"] += 1
                        cast = casts.pop(event.get("id"), None)
                        if cast is None:
                            agg.excluded["ability_without_supplement"] += 1
                            continue
                        agg.totals["joined_casts"] += 1
                        pos = cast_position(cast)
                        if pos is None:
                            agg.excluded["cast_without_position"] += 1
                            continue
                        rec = self.make_record(
                            series_id, cast.get("game_id") or current_game,
                            cast.get("player_id") or actor.get("id"),
                            "utility", cast.get("ability") or cast.get("slot")
                            or "unknown-ability",
                            pos, state, rounds, ts,
                            side_hint=(actor.get("state") or {}).get("side"))
                        if rec:
                            buffered.append(rec)
                        continue

                    if etype == "player-killed-player":
                        agg.totals["kills_total"] += 1
                        killer_id = actor.get("id")
                        player = (find_by_id(state, killer_id,
                                             want_keys=("inventory", "position"))
                                  or actor.get("state") or {})
                        weapon = weapon_name(event)
                        if weapon is not None and "operator" not in weapon.lower():
                            continue
                        if not inventory_has_operator(player) and weapon is None:
                            continue
                        if weapon is None:
                            agg.totals["operator_kills_weapon_unverified"] += 1
                        else:
                            agg.totals["operator_kills_weapon_confirmed"] += 1
                        pos = position_of(player) or position_of(actor.get("state") or {})
                        if pos is None:
                            agg.excluded["operator_kill_without_position"] += 1
                            continue
                        rec = self.make_record(
                            series_id, current_game, killer_id,
                            "operator", "Operator", pos, state, rounds, ts,
                            side_hint=(actor.get("state") or {}).get("side"))
                        if rec:
                            buffered.append(rec)
                        continue

        agg.excluded["supplement_cast_without_grid_event"] += len(casts)
        for rec in buffered:
            if str(rec["game_id"]) in rolled_back:
                agg.excluded["rolled_back_game"] += 1
                continue
            valid = self.game_valid(series_id, rec["game_id"])
            if valid is False:
                agg.excluded["invalid_session_game"] += 1
                continue
            if valid is None:
                agg.totals["events_game_not_in_meta"] += 1
            if agg.add(rec):
                agg.totals["binned_events"] += 1
                if rec["kind"] == "operator":
                    agg.totals["operator_kills_binned"] += 1
                    agg.operator_kill(rec["team"], rec["map"], rec["side"])
                else:
                    agg.totals["ability_casts_binned"] += 1

    def make_record(self, series_id, game_id, player_id, kind, ability,
                    pos, state, rounds, ts, side_hint=None):
        agg = self.agg
        roster_row = self.roster(series_id, game_id, player_id)
        if not roster_row:
            agg.excluded["player_not_in_roster"] += 1
            return None
        game_row = self.game_row(series_id, game_id)
        map_name = (game_row or {}).get("map")
        if not map_name:
            game = find_by_id(state, game_id, want_keys=("map",))
            map_name = ((game or {}).get("map") or {}).get("name")
        if not map_name:
            agg.excluded["no_map"] += 1
            return None
        round_state = rounds.get(str(game_id)) or rounds.get(str(game_id or ""))
        round_index = (round_state or {}).get("index") or 0
        side = self.resolve_side(state, roster_row.get("team_id"),
                                 roster_row, round_index, side_hint=side_hint)
        return {
            "team": roster_row["team_name"], "map": map_name, "side": side,
            "kind": kind, "ability": ability,
            "window": self.window_for(round_state, ts),
            "x": pos[0], "y": pos[1], "series": series_id,
            "game_id": game_id,
            "round_id": (series_id, str(game_id), round_index) if round_index else None,
        }


def build(data_dir, cols=16, rows=12, min_bin_count=1, limit_series=None,
          only_series=None, progress=True):
    data_dir = pathlib.Path(data_dir)
    if not (data_dir / "val").exists():
        raise SystemExit(
            f"No val/ directory under {data_dir}. The sparse checkout must "
            "include val, val-ability-supplements and meta (see starter README).")
    games, rosters, roster_by_player = load_meta(data_dir)
    series = discover_series(data_dir)
    if only_series:
        wanted = set(only_series)
        series = [s for s in series if s[0] in wanted]
    if limit_series:
        series = series[:limit_series]
    agg = Aggregator(cols=cols, rows=rows, min_bin_count=min_bin_count)
    proc = SeriesProcessor(agg, games, rosters, roster_by_player)
    started = time.time()
    for i, (sid, feed, supp) in enumerate(series, 1):
        if not pathlib.Path(feed).exists():
            agg.excluded["feed_file_missing"] += 1
            continue
        proc.process(sid, feed, supp)
        if progress and (i % 50 == 0 or i == len(series)):
            print(f"[{i}/{len(series)}] series {sid} "
                  f"binned={agg.totals['binned_events']} "
                  f"elapsed={time.time() - started:.0f}s", flush=True)
    return agg.finish(series_scanned=len(series))


# --------------------------------------------------------------------------
# Self-test on a synthetic fixture (no GRID data involved)
# --------------------------------------------------------------------------

def self_test():
    assert parse_bounds({"min": {"x": -1000, "y": -500},
                         "max": {"x": 1000, "y": 500}}) == (-1000, -500, 1000, 500)
    assert parse_bounds({"x": {"min": 0, "max": 10},
                         "y": {"min": 0, "max": 20}}) == (0, 0, 10, 20)
    assert parse_bounds({"minX": 0, "minY": 0, "maxX": 5, "maxY": 5}) == (0, 0, 5, 5)
    assert parse_bounds({"weird": True}) is None
    assert parse_bounds(None) is None

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        (root / "meta").mkdir()
        (root / "val").mkdir()
        (root / "val-ability-supplements").mkdir()
        (root / "meta" / "games.csv").write_text(
            "title,series_id,game_id,game_number,map,patch,started_at,finished,"
            "winner_team_id,team1_id,team1_name,team1_side,team1_score,team2_id,"
            "team2_name,team2_side,team2_score,session,session_valid\n"
            "val,111,g1,1,TestMap,1,,,,t1,Team Alpha,defense,13,t2,Team Beta,attack,9,1,True\n"
            "val,111,g2,2,TestMap,1,,,,t1,Team Alpha,defense,0,t2,Team Beta,attack,0,1,True\n"
            "val,222,g3,1,TestMap,1,,,,t1,Team Alpha,defense,0,t2,Team Beta,attack,0,1,False\n")
        (root / "meta" / "rosters.csv").write_text(
            "title,series_id,game_id,game_number,team_id,team_name,side,player_id,"
            "player_name,character_id,character_name,participation_status,session\n"
            "val,111,g1,1,t1,Team Alpha,defense,p1,alpha1,c1,AgentA,active,1\n"
            "val,111,g1,1,t2,Team Beta,attack,p2,beta1,c2,AgentB,active,1\n"
            "val,111,g2,2,t1,Team Alpha,defense,p1,alpha1,c1,AgentA,active,1\n"
            "val,222,g3,1,t1,Team Alpha,defense,p1,alpha1,c1,AgentA,active,1\n")

        state = {"games": [{"id": "g1",
                            "map": {"name": "TestMap",
                                    "bounds": {"min": {"x": -1000, "y": -500},
                                               "max": {"x": 1000, "y": 500}}},
                            "teams": [
                                {"id": "t1", "name": "Team Alpha", "side": "defense",
                                 "players": [{"id": "p1",
                                              "inventory": [{"name": "Operator"}],
                                              "position": {"x": 500, "y": 250}}]},
                                {"id": "t2", "name": "Team Beta", "side": "attack",
                                 "players": [{"id": "p2", "inventory": [],
                                              "position": {"x": 0, "y": 0}}]}]}]}

        def env(seq, ts, events):
            return json.dumps({"id": f"env{seq}", "occurredAt": ts,
                               "seriesId": "111", "sequenceNumber": seq,
                               "events": events})

        def ev(eid, etype, actor, action, target, full=False, st=None):
            return {"id": eid, "type": etype, "actor": actor, "action": action,
                    "target": target, "includesFullState": full,
                    "seriesState": st or {}}

        lines = [
            env(1, "2026-01-01T00:00:00.000Z", [
                ev("a1", "series-started-game", {"type": "series", "id": "111"},
                   "started", {"type": "game", "id": "g1"}, full=True, st=state)]),
            env(2, "2026-01-01T00:00:05.000Z", [
                ev("a2", "game-started-round", {"type": "game", "id": "g1"},
                   "started", {"type": "round", "id": "r1"}, full=True, st=state)]),
            env(3, "2026-01-01T00:00:35.000Z", [
                ev("a3", "round-ended-freezetime", {"type": "round", "id": "r1"},
                   "ended", {"type": "freezetime", "id": "f1"})]),
            # e1: 10s after barriers -> early
            env(4, "2026-01-01T00:00:45.000Z", [
                ev("e1", "player-used-ability", {"type": "player", "id": "p1"},
                   "used", {"type": "ability", "id": "toxic-screen"}, st=state)]),
            # operator kill 15s after barriers -> early, killer at (500,250)
            env(5, "2026-01-01T00:00:50.000Z", [
                ev("k1", "player-killed-player", {"type": "player", "id": "p1"},
                   "killed", {"type": "player", "id": "p2"}, st=state)]),
            # e2: 50s after barriers -> late, gap_exceeded supplement
            env(6, "2026-01-01T00:01:25.000Z", [
                ev("e2", "player-used-ability", {"type": "player", "id": "p1"},
                   "used", {"type": "ability", "id": "toxic-screen"}, st=state)]),
            # e4: missing_both -> excluded
            env(7, "2026-01-01T00:01:30.000Z", [
                ev("e4", "player-used-ability", {"type": "player", "id": "p1"},
                   "used", {"type": "ability", "id": "toxic-screen"}, st=state)]),
            # rolled-back game g2 with a cast that must be dropped
            env(8, "2026-01-01T00:02:00.000Z", [
                ev("a4", "series-started-game", {"type": "series", "id": "111"},
                   "started", {"type": "game", "id": "g2"})]),
            env(9, "2026-01-01T00:02:10.000Z", [
                ev("e3", "player-used-ability", {"type": "player", "id": "p1"},
                   "used", {"type": "ability", "id": "toxic-screen"})]),
            env(10, "2026-01-01T00:02:20.000Z", [
                ev("a5", "series-!started-game", {"type": "series", "id": "111"},
                   "!started", {"type": "game", "id": "g2"})]),
        ]
        (root / "val" / "events_111_grid.jsonl").write_text("\n".join(lines) + "\n")

        def cast(eid, game, quality, interp=None, before=None, after=None,
                 in_grid=True):
            return json.dumps({
                "series_id": "111", "game_id": game, "grid_event_id": eid,
                "in_grid": in_grid, "occurred_at": "2026-01-01T00:00:45.000Z",
                "player_id": "p1", "ability": "toxic-screen", "slot": "ABILITY_2",
                "interpolated": interp, "frame_before": before,
                "frame_after": after, "quality": quality, "charges_consumed": 1})

        supp = [
            cast("e1", "g1", "ok",
                 interp={"position": {"x": -500, "y": -250, "z": 0}, "weight": 0.5}),
            cast("e2", "g1", "gap_exceeded",
                 interp={"position": {"x": 0, "y": 0, "z": 0}, "weight": 0.5},
                 before={"offset_ms": -900, "position": {"x": 0, "y": 0, "z": 0}},
                 after={"offset_ms": 100, "position": {"x": 1000, "y": 500, "z": 0}}),
            cast("e3", "g2", "ok",
                 interp={"position": {"x": 0, "y": 0, "z": 0}, "weight": 0.5}),
            cast("e4", "g1", "missing_both"),
            cast(None, "g1", "ok", in_grid=False,
                 interp={"position": {"x": 0, "y": 0, "z": 0}, "weight": 0.5}),
        ]
        (root / "val-ability-supplements" / "111.jsonl").write_text(
            "\n".join(supp) + "\n")

        # Series 222: invalid session game; its cast must be excluded.
        lines222 = [
            json.dumps({"id": "x1", "occurredAt": "2026-01-01T00:00:00.000Z",
                        "seriesId": "222", "sequenceNumber": 1, "events": [
                            ev("b1", "series-started-game",
                               {"type": "series", "id": "222"}, "started",
                               {"type": "game", "id": "g3"}, full=True, st=state),
                            ev("e9", "player-used-ability",
                               {"type": "player", "id": "p1"}, "used",
                               {"type": "ability", "id": "toxic-screen"}, st=state)]}),
        ]
        (root / "val" / "events_222_grid.jsonl").write_text("\n".join(lines222) + "\n")
        (root / "val-ability-supplements" / "222.jsonl").write_text(
            cast("e9", "g3", "ok",
                 interp={"position": {"x": 0, "y": 0, "z": 0}, "weight": 0.5}) + "\n")

        payload = build(root, progress=False)
        t = payload["totals"]
        assert payload["series_scanned"] == 2, payload["series_scanned"]
        assert t["joined_casts"] == 5, t          # e1 e2 e3 e4 e9
        assert t["ability_casts_binned"] == 2, t  # e1, e2 only
        assert t["operator_kills_binned"] == 1, t
        assert t["excluded"]["cast_without_position"] == 1, t
        assert t["excluded"]["supplement_not_in_grid"] == 1, t
        assert t["excluded"]["rolled_back_game"] == 1, t
        assert t["excluded"]["invalid_session_game"] == 1, t
        bins = {(b["kind"], b["window"]): b for b in payload["bins"]}
        assert bins[("utility", "early")]["cx"] == round((4 + 0.5) / 16, 4), bins
        assert bins[("utility", "early")]["cy"] == round((3 + 0.5) / 12, 4), bins
        # gap_exceeded uses the nearer frame (1000,500) -> last cell
        assert bins[("utility", "late")]["cx"] == round((15 + 0.5) / 16, 4), bins
        assert bins[("operator", "early")]["count"] == 1, bins
        assert bins[("operator", "early")]["side"] == "defense", bins
        slice_all = [s for s in payload["slices"]
                     if s["team"] == "Team Alpha" and s["side"] == ""
                     and s["kind"] == "" and s["window"] == ""][0]
        assert slice_all["events"] == 3 and slice_all["rounds"] == 1, slice_all
        op = [o for o in payload["operator_summary"]
              if o["team"] == "Team Alpha"][0]
        assert op["rounds_observed"] == 1 and op["rounds_with_operator"] == 1, op
        assert op["operator_kills"] == 1, op
        assert payload["map_bounds"]["TestMap"]["variants"] == 1
        js = compact_js(payload)
        assert "SKYLENS_AGGREGATES" in js and "Team Alpha" in js
        print("self-test ok:", json.dumps(t, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir",
                    default=os.environ.get("STL_DATA_DIR",
                                           "../stl-hackathon-2026-grid-starter"))
    ap.add_argument("--out-dir", default=str(PROJECT_DIR / "data"))
    ap.add_argument("--grid", default="16x12", help="bin grid COLSxROWS")
    ap.add_argument("--min-bin-count", type=int, default=1,
                    help="drop bins below this count (reported in totals)")
    ap.add_argument("--limit-series", type=int, default=None)
    ap.add_argument("--series", default=None,
                    help="comma-separated series IDs to process only")
    ap.add_argument("--self-test", action="store_true",
                    help="run on a synthetic fixture; touches no GRID data")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    cols, rows = (int(v) for v in args.grid.lower().split("x"))
    payload = build(args.data_dir, cols=cols, rows=rows,
                    min_bin_count=args.min_bin_count,
                    limit_series=args.limit_series,
                    only_series=args.series.split(",") if args.series else None)
    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "aggregates.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "aggregates.js").write_text(compact_js(payload), encoding="utf-8")
    t = payload["totals"]
    print(f"series_scanned={payload['series_scanned']} bins={t['bins']} "
          f"bin_events={t['bin_events']} teams={t['teams']} maps={t['maps']} "
          f"ability_casts_binned={t.get('ability_casts_binned', 0)} "
          f"operator_kills_binned={t.get('operator_kills_binned', 0)}")
    print(f"excluded={t['excluded']}")
    print(f"wrote {out_dir / 'aggregates.json'} and {out_dir / 'aggregates.js'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
