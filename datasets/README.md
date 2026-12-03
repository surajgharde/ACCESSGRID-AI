# Datasets

## `labeled_reports.json`

Deterministic AI-labelled cases used by `backend/tests/test_ai.py`. Cases cover potholes, broken footpaths, garbage,
waterlogging, missing ramps, blocked crossings, broken streetlights, irrelevant images/descriptions, ambiguous
infrastructure, multiple issues in one submission, multilingual English/Marathi/Hindi text and a prompt-injection
attempt. Expected categories/subcategories follow the application taxonomy. These are test fixtures for offline analysis,
not real Gemini evaluation results.

## `demo_graph.json`

A synthetic pedestrian graph used by `backend/app/geo/demo_graph.py` and `scripts/load_demo_graph.py`. It includes
accessible and inaccessible segments (stairs, narrow width, no ramp), a blocked crossing candidate area, unknown
conditions and essential destinations. It is intentionally independent of public OSM availability so routing tests are
deterministic. It is not real infrastructure and is labelled synthetic/demo.

## `repair_benchmark.json` (documentation-only benchmark)

The benchmark recorded in `BUILD_PROGRESS.md` uses a documented synthetic dependency scenario:
two cheap repairs are required together to restore a hospital connection, while one expensive high-severity decoy repair
has no modelled connectivity benefit within a 150-unit budget. The executable benchmark is
`scripts/benchmark_repair_optimizer.py`; outputs are synthetic and are not real repair costs or population counts.

## Data licensing

Any live OpenStreetMap import must retain attribution to © OpenStreetMap contributors under ODbL. Synthetic datasets in
this directory are original demo fixtures and must remain clearly labelled as synthetic; they do not represent real
municipal records or officials.
