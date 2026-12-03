# Geospatial Data, Routing and Limitations

## Data sources

1. **OpenStreetMap** via OSMnx (`backend/requirements-geo.txt`, `scripts/import_osm.py`). OSM data is © OpenStreetMap
   contributors, licensed ODbL. Imports must respect Overpass API usage policies.
2. **Synthetic demo graph** (`datasets/demo_graph.json`, `scripts/load_demo_graph.py`) so automated tests and offline
   demos do not depend on public OSM service availability. It is explicitly synthetic.
3. Municipal boundary/ward/jurisdiction polygons from the configured seed. The current Pune demo boundary is simplified
   and synthetic; it is not an authoritative municipal boundary.

## Import conventions

- Script bbox is `min_lon,min_lat,max_lon,max_lat`; OSMnx 2 treats bbox as `(left, bottom, right, top)`.
- Nodes/edges are persisted in PostGIS `geography` (WGS84) with GiST indexes.
- Import is idempotent by OSM node ID / way endpoint combination; existing records are not silently overwritten.
- OSM tags are mapped conservatively:
  - stairs: `highway=steps` or explicit stairs tags;
  - ramp: `wheelchair`/`ramp` tags when present, otherwise **unknown**;
  - width: parsed only when a source width tag exists;
  - condition: always `UNKNOWN` on import — never inferred from missing tags;
  - verification: `UNVERIFIED`; evidence timestamps absent unless independently verified.
- Missing sidewalk/ramp information is **not** treated as evidence that a sidewalk or ramp exists.
- Essential destinations are imported from hospital/school/clinic/pharmacy/bus stop/railway station/government office/park
  tags and linked to the nearest graph node (within 800 m) where possible.

## Mobility profiles

Implemented profiles: `GENERAL`, `WHEELCHAIR`, `ELDERLY`, `STROLLER`.

Hard barriers (not included in a compatible route):
- stairs for wheelchair/stroller (and any profile with `avoid_stairs=true`);
- known width below the profile minimum;
- known missing ramp at a crossing for profiles requiring ramps;
- impassable edges;
- active blocked crossings or road obstructions;
- active missing-ramp defects for ramp-requiring profiles;
- high/critical active broken/missing footpath defects for ramp-requiring profiles;
- known slope above the profile limit where sourced.

Soft penalties and warnings:
- unknown surface/condition/width/ramp;
- unverified or disputed verification status;
- stale evidence beyond profile freshness expectation;
- rough surfaces;
- non-blocking active infrastructure issues;
- preferences can add additional penalties or hard barriers.

## Routing and explanation

- Dijkstra over the profile-weighted graph; the edge cost is primarily distance multiplied by condition, uncertainty,
  issue and surface factors. The result includes segment-level cost factors, issues on the route, unknown/unverified
  segments and barriers avoided relative to the distance-only baseline.
- A distance baseline is always labelled non-accessibility-aware. A no-compatible-route response has a reason; no route is
  invented.
- Alternatives are distinct paths found by bounded penalty re-runs (factors 4, 25, 1000), not a full K-shortest-path
  enumeration.
- The snapping radius is configurable (`ROUTING_MAX_SNAP_METERS`); snapping failure returns `NO_NEARBY_GRAPH_NODE`.

## Mobility impact

- Computed deterministically by copying/weighting the operational graph per profile.
- Observed facts: linked confirmed edges, graph/destination counts, sampled origins.
- Modelled estimates: newly unreachable destinations, restored/affected origin–destination pairs, detours, component
  changes. These are graph samples, not population counts or actual journeys.
- Assumptions are returned with every impact response.
- The operational graph is never modified by impact or simulation calculations.

## Known limitations

- OSM coverage and attributes can be incomplete, outdated or wrong.
- The synthetic demo graph is only for demonstration/testing; it must not be presented as real infrastructure.
- Unknown conditions are not proof of safety; routes are never guaranteed.
- Ward accessibility summaries depend on sampled origin nodes inside the imported ward boundary; a malformed/missing
  boundary falls back to nearest nodes.
- No live traffic, temporary construction feed or real-time disruption integration is implemented.
- User-provided accessibility preferences are not a substitute for an individual accessibility assessment.
