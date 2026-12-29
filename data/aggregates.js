/* SkyLens aggregate statistics loader.
   The generated aggregates payload (tools/build_aggregates.py; aggregate
   statistics only, raw GRID data is never bundled) is split across
   data/aggregates-part-*.js so each file stays small enough to publish.
   This loader reassembles it into window.SKYLENS_AGGREGATES. */
window.SKYLENS_AGGREGATES = JSON.parse((window.__SKYLENS_AGG_PARTS || []).join(""));
delete window.__SKYLENS_AGG_PARTS;
