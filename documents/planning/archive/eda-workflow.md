# EDA Workflow Plan

> **Archived historical plan (frozen 2026-12-22).** Superseded by `documents/planning/README.md`, `01-data-and-eda.md` and `02-modeling-and-evaluation.md`. Kept for history only.

Scope: EDA for the LaDe dataset — CSV branch (delivery + pickup + roads) and pickle
branch (event pickles + 20 s trajectory). Both branches are converted to typed Parquet
for consistency. Whether the pickle branch enters the modeling frame is undecided; do
not treat it as excluded.

Tooling: **Polars** (lazy scans). Dask deferred — data fits in memory after Parquet.
Notebook-first: every step lives in `main_notebooks/EDA.ipynb` under its section
headers; do not create `main_notebooks/scripts/`.
Layers run in order: **Definition → Modeling Lock (Intermediate) → Condition → Statistics → Synthesis**.
Every step writes a CSV/JSON artifact; no conclusions live only in a notebook.

## 0. Prerequisite: raw → typed Parquet (once)

Notebook: `main_notebooks/EDA.ipynb` → `Prerequisite` section.
Output: `data/processed/parquet/{delivery,pickup}_{city}.parquet` (CSV branch),
`roads.parquet`, `delivery_five_cities.parquet`, `pickup_five_cities.parquet`,
`courier_detailed_trajectory_20s.parquet` (pickle branch), plus
`data/manifest/raw.sha256`.

Typed schema (applied on conversion, then all later reads are Parquet):

| Field | Type | Notes |
|---|---|---|
| CSV `order_id`, `courier_id`, `region_id`, `aoi_id`, `aoi_type` | Int32/Int64 nullable | CSV branch only; keep nulls; do not coerce |
| Pickle `order_id`, `from_dipan_id`, `delivery_user_id`, `postman_id`, `aoi_id`, `typecode` | Utf8 | Pickle branch only; 32-char MD5 strings, keep as text |
| CSV `lng`, `lat`, `*_gps_lng`, `*_gps_lat`; pickle `poi_lng`, `poi_lat`, `receipt_lng`, `receipt_lat`, `sign_lng`, `sign_lat`, `got_gps_lng`, `got_gps_lat`, `accept_gps_lng`, `accept_gps_lat`, `lat`, `lng` | Float64 | Keep branch-specific CRS; `0.0` is invalid, not missing; never overlay branches |
| CSV `accept_time`, `delivery_time`, `pickup_time`, `*_gps_time`, `time_window_*`; pickle `accept_time`, `receipt_time`, `sign_time`, `got_time`, `*_gps_time`, `book_start_time`, `expect_got_time`, `gps_time` | Datetime | Parse `MM-DD HH:MM:SS`; year from `ds` (assumed 2022, mark assumption); rollover handled in parsing |
| `ds` | Utf8 (CSV) / Int32 (pickle) | Keep exact; do not cast CSV `ds` to int |
| `city` (CSV) / `from_city_name` (pickle) | Categorical | Map to `city_std` |
| `roads.geometry` | WKT Utf8 → WKB + `length_m` | EPSG:3857; parse, do not drop |
| `roads.maxspeed` | Int32 nullable | `0` → null; never `dropna()`-prune |

Read `roads.csv` with `sep='\t'` and keep `geometry` intact; never write into `data/raw/`.
The `Prerequisite` section is currently empty — implement the conversion there before
running any later layer.

## 1. Layer 1 — Data Definition

Artifacts: `documents/planning/eda/definition.md`, `schema_fields.csv`, `join_matrix.csv`.

1. **Field catalog** per source: name, dtype, unit, meaning, role (`key / time / geo /
   target / context`), null policy, provenance. Skeleton generated from Parquet schema;
   semantics filled from `data/documents/LaDe.md` and verified against values.
2. **Entity / grain map**: 1 row = 1 order for delivery and pickup; 1 row = 1 OSM way for
   roads; 1 ping @ ~20 s for trajectory. Primary keys and valid join paths below.
3. **Join matrix** — verified facts to encode (each re-checked against full data):
   - `delivery.order_id` is **globally unique across the five city files** (union is
     contiguous `0 … 4,514,660`). `pickup.order_id` is globally unique but gapped
     (max `6,161,997`). **Never join delivery↔pickup on `order_id`** — the 4,488,810
     shared integers are independent counters, not the same parcel.
   - `courier_id` is effectively **city-scoped**: cq 1,494 · hz 1,392 · jl 57 · sh 1,733 ·
     yt 205; cross-city overlap only 1–2 IDs. Use `(city_std, courier_id)` as the courier key.
   - `aoi_id`: pickup's 24,536 values are a **subset** of delivery's 60,150 — shared space.
   - `region_id`: pickup's 135 values are a subset of delivery's 168.
   - **Roads**: join by `city_std` + spatial proximity; CSV degrees → EPSG:3857 first.
   - **Forbidden**: `(courier_id, ds)` is a coarse shift-level grouping, not a parcel link.
   - Pickle branch does not join to CSV branch (IDs, CRS, days all differ).
4. **Unified modeling frame spec**: grain = 1 row = 1 delivery order; columns; target
   definition. Pickle-branch inclusion and any exclusions remain an open decision — do
   not assume `sign_*` or the trajectory branch are excluded. Finalized per problem in
   §2 before any conditioning work.
5. **Target definition**: candidate targets listed in a structured table (TG-01
   `duration_min`, TG-02 `rollover_flag`, TG-03 `pickup_duration_min`, TG-04
   `pickup_window_compliance`). `duration_min`/`pickup_duration_min` are
   `delivery_time`/`pickup_time` minus `accept_time`; parse dates relative to `ds`; flag
   rollover (completion on `ds+1` or later); negative durations are invalid. TG-04 is
   rule-derived and not a prediction target.

## 2. Intermediate Layer — Modeling Definition & Dataset Locking

Notebook: `main_notebooks/EDA.ipynb` → `# Intermediate - Modeling Definition & Dataset
Locking` (inserted between Layer 1 and Layer 2).
Plan: `documents/planning/layerintermediate-plan.md`.

**Primary outputs — materialized modeling datasets** in
`data/raw/modeling_datasets/` (owner-designated folder; derived outputs, excluded from
`raw.sha256`), each containing candidate features + target + keys/flags/`split`:

| problem | dataset file | source | rows | target |
|---|---|---|---|---|
| ML-01 | `ml01_delivery_duration.parquet` | `delivery_csv` | 4,514,661 | `duration_min` |
| ML-02 | `ml02_pickup_duration.parquet` | `pickup_csv` | 6,136,147 | `pickup_duration_min` |
| ML-03 | `ml03_delivery_rollover.parquet` | `delivery_csv` | 4,514,661 | `rollover_flag` |

- `modeling_features.csv` lives in the same folder: one row per source field × problem
  (`problem_id, dataset_file, source_family, field, role, rationale`; roles
  `identifier / feature / target / flag / split / forbidden_post_decision /
  not_included`), the allow/deny boundary and data dictionary for the datasets.

**Documentation** in `documents/planning/eda/`: `modeling_problems.csv` (one row per
locked problem: ID, source, dataset file, rows, grain/key, target, task type, decision
point, framing, metrics, split cut dates and row shares, status) and
`modeling_contracts.md` (bundle: dataset inventory, contract sheets, feature-role
summary, exclusions, revision triggers, verification evidence).

Three locked problems:

| ID | problem | source family | grain | target | decision point | framing |
|---|---|---|---|---|---|---|
| ML-01 | Delivery duration (ETA) | `delivery_csv` | 1 row = 1 order | `duration_min = delivery_time − accept_time` | `accept_time` | regression, point + probabilistic |
| ML-02 | Pickup duration | `pickup_csv` | 1 row = 1 pickup order | `pickup_duration_min = pickup_time − accept_time` | `accept_time` | regression, point + probabilistic |
| ML-03 | Rollover flag | `delivery_csv` | 1 row = 1 order | `rollover_flag = delivery_time` date > `ds` date | `accept_time` | binary classification, calibrated probability |

- **Dataset layout**: same rows as the source (nothing dropped; invalid/flagged rows
  stay with flags); post-decision fields (`delivery_time`/`pickup_time`, their GPS
  fields) are not written; `order_id` is an identifier only; every dataset carries
  `ds`, `city_std`, and a `split` column.
- **Feature boundary per contract**: everything known at the decision point is a
  permitted feature; full allow/deny list in `modeling_features.csv`.
- **Split lock**: chronological 6:2:2 by `ds` (contiguous date blocks; shared across
  ML-01/ML-03); cut dates and row shares written into the `split` column and
  `modeling_problems.csv`.
- **Scope exclusions (explicit)**: pickle branch, trajectory, roads, and TG-04
  (rule-derived condition) are not part of these datasets.
- **Revision triggers**: a Layer 2/3 finding that removes a locked feature, changes a
  target's handling, or adds a source/feature/problem returns to the lock rather than
  being patched later.

This gate is passed before Layer 2 begins; every later layer operates on the locked
modeling datasets and cites their problem IDs.

## 3. Layer 2 — Data Condition (full scan)

Notebook: `main_notebooks/EDA.ipynb` → `Layer 2 - Data Condition` (full scan).
Dataset-driven: conditioning runs per locked modeling dataset (ML-01..ML-03) using
`modeling_features.csv` roles, with catalog-wide checks on the source families kept as
the baseline.
Output: `data/processed/eda/condition_report.json` + `condition_rules.csv`.
Every rule reports `count_violating / total / %`, with sample rows and the problem ID(s)
it affects; violating rows go to `data/processed/quarantine/<problem>_<rule>.parquet`.

- **Per-dataset checks (priority)**: run on each modeling dataset — target validity
  and flag counts against Layer 1 baselines (ML-01: negative 3, zero 12,930, rollover
  65,189; ML-02: negative 0, invalid window 0; ML-03: rollover 65,189), feature
  availability (null rates, bbox, `lat/lng == 0`), split integrity (cut dates
  contiguous, shares as recorded). Findings that would remove a locked feature are
  revision triggers (§2).
- **Completeness**: null % per column, per dataset, per city. Known to verify: delivery
  GPS ≈ 0%; pickup accept ~47%, pickup ~27% (full scan, not sample).
- **Uniqueness / duplication**: `order_id` uniqueness per dataset; duplicate full rows;
  duplicate `(order_id, ds)`.
- **Validity**: `ds` in range; time parse failures; `delivery_time <= accept_time` (3 found
  in delivery_cq string compare); `time_window_start < time_window_end`; coordinates inside
  per-city bbox (56 cq rows outside); `lat/lng == 0`; `maxspeed == 0`; geometry parseable.
- **Referential**: `aoi_id` membership; city map completeness; courier cross-city overlap;
  road `city` covers the five cities.
- **Special values**: empty strings, whitespace, sentinel tokens, mixed-type columns,
  category cardinalities, unexpected `fclass` / `oneway` values.
- **Consistency**: `*_gps_time` vs event time lag (`gps_lag`), rollover rate, duration
  distribution sanity.
- **Rule-derived conditions (not targets)**: TG-04 pickup window compliance
  (before/inside/after `[time_window_start, time_window_end]`) is recorded as a
  condition rule; pickle branch and trajectory are conditioned as catalog-wide baseline
  only (outside locked datasets).

## 4. Layer 3 — Statistical Attributes

Notebook: `main_notebooks/EDA.ipynb` → `Layer 3 - Statistical Attributes`.
Dataset-driven: profiling runs on each modeling dataset (ML-01..ML-03) for the fields
named in `modeling_features.csv` (per problem role), with catalog-wide summaries kept
lighter.
Output: `data/processed/eda/stats/*.csv` + `plots/`.

- **Univariate** per dataset and per city, restricted to locked contract fields: count,
  null %, min, p25, p50, p75, p90, p99, max, mean, std for numerics; top-k frequencies
  and cardinality for categoricals.
- **Temporal**: rows per `ds`, hour-of-day distribution, weekday, rollover fraction;
  per-split (`train/val/test` from the dataset `split` column) volume checks.
- **Spatial**: coordinate ranges by city; accept→delivery distance; parcel→GPS distance;
  road segment `length_m` distribution; distance to nearest road segment (locks the road
  feature question before Synthesis).
- **Target**: duration distribution by city for ML-01/ML-02; tail and outliers; naive
  baselines (median duration per city / constant-speed) as error floor; ML-03 positive
  rate by city/`ds`.
- **Uncertainty profiling**: residual/dispersion by city, hour, AOI, courier workload
  for ML-01/ML-02 — supports the locked probabilistic framing and decides whether
  conditional quantiles are needed.
- **Bivariate**: Spearman correlation of locked targets with permitted features only;
  duration vs great-circle distance; by city. No post-decision field enters bivariate
  analysis.
- Sampling allowed for plots; full scans for tails and rare events (Polars lazy scan took
  0.11 s for `delivery_cq` counts).

## 5. Synthesis → Modeling Readiness

- Decision table: finding → treatment (`keep / flag / quarantine / drop`) → artifact,
  scoped by modeling dataset ID (ML-01..ML-03).
- Build the final per-problem modeling frame from `data/raw/modeling_datasets/` and
  `modeling_features.csv` after applying Layer 2/3 treatments:
  `data/processed/model/delivery_frame.parquet` (ML-01 + ML-03, shared `ds` split),
  `data/processed/model/pickup_frame.parquet` (ML-02), each with target, permitted
  features (treated), `ds`, and the `split` column; no forbidden post-decision field
  may appear in a feature column.
- Probabilistic readiness: reserve a calibration slice disjoint from training (rule
  recorded; protocol finalized here) and define UQ evaluation (pinball/CRPS, interval
  coverage/width for ML-01/ML-02; Brier/log-loss + calibration for ML-03) alongside
  paper-comparable secondary metrics.
- Write `documents/planning/eda/findings.md` — one table, every number citing its
  notebook cell/artifact and dataset ID.
- Gate: only after this, move to preprocessing / feature engineering / model design.

## Execution order

| Step | Notebook section | Output |
|---|---|---|
| 0 | `Prerequisite` | typed Parquet (CSV + pickle + roads) + raw sha256 manifest |
| 1 | `Layer 1 - Data Definition` | field catalog, join matrix, frame spec, target table |
| 2 | `Intermediate - Modeling Definition & Dataset Locking` | 3 modeling datasets + `modeling_features.csv` in `data/raw/modeling_datasets/`; `modeling_problems.csv` + `modeling_contracts.md` |
| 3 | `Layer 2 - Data Condition` | per-dataset condition report + quarantine |
| 4 | `Layer 3 - Statistical Attributes` | per-dataset stats tables + plots |
| 5 | `Synthesis → Modeling Readiness` (new section when reached) | final frames + split + UQ readiness + findings |

One notebook cell group = one step; fixed seed; writes files. Raw inputs stay
read-only; `data/raw/modeling_datasets/` holds derived outputs and is excluded from
`raw.sha256`.
