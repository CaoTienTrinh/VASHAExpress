# Layer 1 Plan — Data Definition

> **Archived historical plan (frozen 2026-12-22).** Superseded by `documents/planning/README.md`, `01-data-and-eda.md` and `02-modeling-and-evaluation.md`. Kept for history only.

Status: implemented and verified 2026-12-16. `main_notebooks/EDA.ipynb` →
`# Layer 1 - Data Definition` (7 code cells, executed end-to-end with zero errors).
Artifacts: `documents/planning/eda/{schema_fields.csv,join_matrix.csv,definition.md,layer1_checks.json}`;
`layer1_checks.json` has `verification` + `all_passed: true`. All four owner decisions
applied per §9.
Scope: fill the Layer 1 section only, following `documents/planning/eda-workflow.md` §1.
All numbers marked *(probe)* come from read-only inspection of the converted Parquet;
implementation cells must re-verify them and record them as artifacts.

Prerequisite inputs are in place and verified (`data/manifest/parquet_verification.json`,
`all_passed: true`).

---

## 1. Scope and outputs

Layer 1 is definition, not profiling: describe what each field means, what one row is,
which joins are valid, and what the target is. It reads `data/processed/parquet/` only;
it does not modify raw or Parquet.

Outputs (per `documents/planning/eda-workflow.md`):

- `documents/planning/eda/schema_fields.csv` — field catalog, one row per source-family
  × column.
- `documents/planning/eda/join_matrix.csv` — join paths with allowed/forbidden status and
  evidence.
- `documents/planning/eda/definition.md` — human-readable entity/grain map, field
  catalog summary, join matrix, unified modeling frame spec, target definition, open
  decisions.
- `documents/planning/eda/layer1_checks.json` — machine-readable verification evidence
  for every numeric claim in `definition.md` and `join_matrix.csv` (added so each claim
  cites a checked artifact, per working conventions).

Expected `schema_fields.csv` size: **94 rows** (confirmed by implementation) —
delivery CSV 18, pickup CSV 20, roads 15, delivery pickle 16, pickup pickle 20,
trajectory 5.

Not in Layer 1: null rates, duplicates, value-validity rules, distributions, plots,
quarantine. Those belong to Layer 2/3.

---

## 2. Field catalog (`schema_fields.csv`)

One row per source-family × column. Source families: `delivery_csv`, `pickup_csv`,
`roads`, `delivery_pickle`, `pickup_pickle`, `trajectory`.

Columns:

`source_family, field, dtype, unit, meaning, role, null_policy, provenance, verified`

- `dtype` is taken from the actual Parquet schema, not hand-written, so catalog and
  Parquet cannot drift.
- `role` is one of `key`, `time`, `geo`, `target`, `context`.
- `unit` examples: `id`, `minutes`/`datetime`, `decimal degrees (WGS84-like, datum
  unverified)`, `EPSG:3857 metres`, `anonymous metric coordinate (pickle CRS)`,
  `km/h`, `boolean T/F/B`, `categorical integer`, `md5 hex string`.
- `null_policy` states the expected missingness semantics (e.g. "nullable GPS; null is
  meaningful missingness, not 0.0"; "geometry always present"; "maxspeed 0 was converted
  to null in Prerequisite").
- `provenance` names the source: `data/raw/delivery/*.csv` → Parquet, etc., plus
  `LaDe.md`/paper Table 7/8/9/10 for documented meanings.
- `verified` is `yes` only where a value check on the Parquet confirms the meaning or a
  documented fact. Pickle-branch fields are **not documented** in `LaDe.md` or the
  paper's field tables (those describe `package_id` CSV fields). Their meanings are
  inferred from names and marked `verified: no` unless checked; the known drop-in
  equivalents are recorded explicitly:
  - pickup pickle `got_time` / `got_gps_time` / `got_gps_lng/lat` correspond to CSV
    `pickup_time` / `pickup_gps_time` / `pickup_gps_lng/lat` (equivalent role, mapping
    marked inferred).
  - delivery pickle `receipt_time` / `sign_time` and the `receipt_*` / `sign_*`
    coordinates: meaning inferred, not documented; do not assert which event is
    "delivery".
  - `from_dipan_id`, `delivery_user_id`, `typecode`, `book_start_time`,
    `expect_got_time`: meaning inferred; `typecode` ≠ CSV `aoi_type` (hashed string vs
    integer 0–15), no mapping assumed.
  - `ds` in pickle is bare integer MMDD (`321`–`420`); in CSV it is 4-char string
    (`'0501'`–`'1031'`).
  - Pickle coordinates are anonymous metric coordinates, not EPSG:3857 (ranges roughly
    ±6–11 million per source *(probe)*); never overlay on roads/CSV.
- Duplicate columns that exist in both CSV and pickle branches get distinct entries per
  family; no cross-branch equivalence is asserted.

Implementation detail: a Python annotation spec keyed by `(source_family, field)` supplies
`unit`, `meaning`, `role`, `null_policy`, `provenance`, `verified`; the cell builds rows
from the actual Parquet schemas and asserts every schema column has an annotation and no
annotation is orphaned.

---

## 3. Entity / grain map

| Entity | Source family | Grain | Primary key | Verification |
|---|---|---|---|---|
| Delivery task | `delivery_csv` (5 city files) | 1 row = 1 delivery order | `order_id` | unique across all five files; union contiguous `0 … 4,514,660` *(probe)* |
| Pickup task | `pickup_csv` (5 city files) | 1 row = 1 pickup order | `order_id` | unique across all five files; gapped, max `6,161,997` *(probe)* |
| Road segment | `roads` | 1 row = 1 OSM way | `osm_id` | 531,280 rows, 531,280 distinct `osm_id` *(probe)*; 13 duplicate geometries exist (not a PK violation) |
| Delivery event (pickle branch) | `delivery_pickle` | 1 row = 1 MMD5-keyed delivery record | `order_id` | 934,299 unique 32-char MD5 strings *(probe)*; only 3 cities (cq/hz/sh) |
| Pickup event (pickle branch) | `pickup_pickle` | 1 row = 1 MD5-keyed pickup record | `order_id` | 1,123,309 unique 32-char MD5 strings *(probe)*; all 5 cities |
| Trajectory ping | `trajectory` | 1 row = 1 ping ≈ 20 s | `(postman_id, gps_time)` composite | 51,122,257 rows, 2,076 distinct `postman_id`, 31 `ds` days *(probe)*; composite uniqueness to verify in cell |
| AOI / region | embedded in task rows | spatial container | `aoi_id`, `region_id` | pickup IDs are subsets of delivery IDs *(probe)* |

Definitions recorded alongside the table: `city_std` is the canonical join key for city
(CSV English names and pickle/roads Chinese names both mapped in Prerequisite); `ds` is
MMDD within each branch, disjoint windows (CSV 184 days `0501`–`1031`, pickle 31 days
`321`–`420` *(probe)*).

Verification cell:
- `order_id` uniqueness, min/max, and contiguity for delivery (count == max − min + 1);
  pickup uniqueness and max; contiguity false documented.
- `osm_id` uniqueness; `(postman_id, gps_time)` duplicate check on trajectory (full
  scan; if expensive, isolated lazy scan and recorded timing).
- MD5 format check (`str.len_chars() == 32`) for pickle `order_id`, `aoi_id`, etc.
- `city_std` value sets and row counts per city for all families.

---

## 4. Join matrix (`join_matrix.csv`)

One row per candidate join path, with columns:
`left_source, left_field, right_source, right_field, relationship, cardinality, allowed, reason, evidence`
(`allowed` = `yes` / `no` / `conditional`).

Rows to encode and re-verify on the full Parquet:

1. **Within delivery files** — `delivery_<A>.order_id` ↔ `delivery_<B>.order_id`:
   unique across the five files, union contiguous; allowed as a global key.
2. **Within pickup files** — same: unique across five files, gapped max 6,161,997;
   allowed as a global key.
3. **Delivery ↔ pickup on `order_id`** — **FORBIDDEN**: 4,488,810 shared integer values
   are independent counters, not the same parcel. Record count and `allowed=no`.
4. **Courier scope** — `courier_id` is city-scoped: use `(city_std, courier_id)`.
   Re-verify per-city distinct counts (delivery: cq 1,494 · hz 1,392 · jl 57 · sh 1,733 ·
   yt 205; pickup values from probe, to be recorded) and cross-city overlaps (delivery
   1–2 shared IDs; pickup 2–9 pairs *(probe)*). `allowed=conditional` only with city key.
5. **AOI / region referential** — pickup `aoi_id` 24,536 ⊂ delivery 60,150; pickup
   `region_id` 135 ⊂ delivery 168 *(probe)*. Record subset counts; shared ID space allowed
   as dictionary/reference, not as parcel join.
6. **`(courier_id, ds)`** — **FORBIDDEN** as a parcel link; shift-level grouping only.
7. **Roads** — join by `city_std` + spatial proximity; CSV degrees must be transformed to
   EPSG:3857 (pyproj available) before comparing with `roads.geometry_wkb` (EPSG:3857).
   **Decided depth**: Layer 1 records the path, CRS, and city coverage (all 5 cities
   present in roads); it does **not** run the full nearest-road join or a sample proximity
   check (full spatial work is Layer 3).
8. **CSV ↔ pickle branches** — **FORBIDDEN**: integer IDs vs 32-char MD5, degrees vs
   anonymous metric coordinates, disjoint windows (184 vs 31 days). Record evidence.
9. **Trajectory `postman_id` ↔ CSV `courier_id`** — **FORBIDDEN**: MD5 strings vs
   integers, different key spaces/types.
10. **Pickle `delivery_user_id` ↔ trajectory `postman_id`** — **FORBIDDEN as a join key
    (decided)**: candidate only, `allowed=no`, `verified: no`. Evidence to re-check and
    record: delivery pickle 2,079 users, 860 shared with 2,076 trajectory postmen;
    pickup pickle 10,484 users, 1,136 shared; delivery∩pickup = 0, triple overlap = 0;
    80 trajectory postmen appear in neither event table *(probe)*. Not a reliable ID
    space (unknown hashing, partial overlap, zero event-to-event overlap); do not join.
11. **`typecode` ↔ `aoi_type`** — **no mapping (decided)**: hashed string (15 distinct
    non-null + null in delivery pickle; 15 non-null in pickup pickle) vs integer 0–15
    (16 distinct in CSV) *(probe)*. Documented as separate codings in
    `schema_fields.csv`; if the pickle branch enters modeling, `typecode` stays its own
    categorical, never reconciled with `aoi_type`.
12. **City name map** — CSV English ↔ pickle/roads Chinese via `city_std`; all 5 cities
    mapped, verified in Prerequisite.

The cell computes every count and writes `join_matrix.csv` with `evidence` pointing to
`layer1_checks.json`.

---

## 5. Unified modeling frame spec and target definition

Written into `definition.md` (and the checks JSON). The four Layer 1 decisions are
resolved (§9); the only remaining open question is whether the pickle branch / trajectory
enters the modeling frame (deferred to the frame-spec step):

- **Grain**: 1 row = 1 delivery order (CSV branch), primary key `order_id`, time column
  `ds`.
- **Candidate columns**: keys (`order_id`, `(city_std, courier_id)`, `aoi_id`,
  `region_id`), location (`lng`, `lat`), time (`accept_time`, `delivery_time`, `ds`),
  GPS (`accept_gps_*`, `delivery_gps_*`), context (`city_std`, `aoi_type`).
- **Target definition**: `duration_min = (delivery_time − accept_time)` in minutes,
  computed from parsed timestamps directly (same assumed year 2022; no year boundary in
  the window). Rollover flag: delivery date `> ds` date (completion on `ds+1` or later);
  `accept_time` may be on the day before `ds` (recorded as a flag, not invalid).
  Negative durations are invalid. The exact date comparison uses `ds` parsed as
  `2022-MM-DD` vs `delivery_time` date; provisional checks across all delivery cities
  count negative durations (probe: 3 in `delivery_cq`), rollover, and accept-day offset,
  recorded in `layer1_checks.json` — no distribution profiling here.
- **Pickle branch / trajectory role** — **decided**: kept as separate candidate
  sources in the definition (their own grain and fields, not excluded, not joined to
  the CSV frame); whether either enters the modeling frame remains an open decision for
  the frame-spec step, not decided by assumption here.
- **Exclusions**: none decided at Layer 1 except structurally invalid rows to be handled
  by Layer 2 rules (e.g. negative durations); do not silently drop.

---

## 6. Notebook implementation cells

Under existing header `# Layer 1 - Data Definition` in `main_notebooks/EDA.ipynb`
(notebook-first, no scripts). Proposed cells:

1. **Layer 1 setup** — `EDA_DIR = ROOT / "documents" / "planning" / "eda"`, mkdir;
   source-family registry (file globs → family), schema reader helper, `checks` dict.
2. **Field catalog** — annotation spec for all 6 families; build `schema_fields.csv` from
   actual schemas; assert 94 rows and full column coverage; print missing/orphan check.
3. **Entity/grain verification** — full-scan PK uniqueness/contiguity, MD5 length, city
   sets, trajectory composite key check; write into `layer1_checks.json`.
4. **Join matrix verification** — all facts in §4; write `join_matrix.csv` and checks.
5. **Target definition checks** — delivery CSV full scan: negative durations, rollover
   fraction, accept-day offsets; pickup equivalents as reference; write checks.
6. **Write `definition.md`** — render entity/grain map, catalog summary, join matrix,
   frame spec, target definition, decisions (resolved vs deferred), each number citing
   the checks artifact.
7. **Layer 1 verification** — assert files exist, expected row counts in
   `schema_fields.csv` (94), join matrix has required rows with expected `allowed`
   values, `definition.md` contains required sections, `layer1_checks.json` exists with
   `all_passed: true`.

All paths via `Path.cwd()`-based `ROOT` from the existing setup cell; imports at top;
explicit verification asserts. Cells can run in ~seconds to a minute (trajectory
uniqueness may be the slowest; use lazy scan and record runtime).

---

## 7. Verification criteria (gate for Layer 1)

- `schema_fields.csv` has 94 rows, every Parquet schema column of all 14 outputs is
  covered, no orphan annotations, dtypes match Parquet schemas.
- `join_matrix.csv` contains the allowed/forbidden paths in §4; every count matches a
  fresh full-data verification stored in `layer1_checks.json`.
- Entity facts re-verified: delivery `order_id` unique + contiguous `0…4,514,660`; pickup
  unique, max `6,161,997`; share 4,488,810; roads `osm_id` unique; pickle order IDs
  unique 32-char MD5; trajectory composite key result recorded.
- AOI/region subset counts, courier per-city counts and cross-city overlaps, city row
  counts match.
- Target definition executed on full delivery CSV: formula, rollover flag, negative
  duration count recorded; no rows dropped.
- `definition.md` exists with entity/grain map, field catalog summary, join matrix, frame
  spec, target definition, decisions, and citation lines to artifacts.
- `layer1_checks.json` has `all_passed: true`; raw/Parquet inputs unchanged.

---

## 8. Risks and notes

- **Trajectory composite-key check** on 51.1 M rows is the only heavy step; lazy scan
  with `group_by(['postman_id','gps_time']).len().filter(len>1)` can be memory-heavy.
  Use `is_duplicated()` on the two columns (or per-`ds`/courier streaming) and record
  runtime; if it exceeds comfortable memory, report as `verified: no` rather than
  forcing it.
- **Pickle-field semantics are undocumented** in `LaDe.md`/paper tables; keep
  `verified: no` where inferred and do not fabricate meanings.
- **Coordinate datum for CSV degrees is unverified** (could be GCJ-02 vs WGS84); Layer 1
  records datum as unverified and does not assert CRS equality with roads beyond the
  EPSG:3857 transform path.
- **`ds` has no year**; year 2022 remains `assumed_year_verified: false` from
  Prerequisite.
- No commits; no raw/Parquet mutation. Any future edits to existing notebook code get
  `# Updated:` comments.

---

## 9. Decisions (resolved 2026-12-16)

1. **Pickle-branch inclusion in the modeling frame** — keep as separate candidate
   sources in the definition and leave inclusion open. *Agreed.*
2. **`delivery_user_id` ↔ `postman_id` partial overlap** — treat as an unreliable
   candidate, `allowed=no`, `verified: no`; do not join. *Agreed.*
3. **`typecode` ↔ `aoi_type` mapping** — leave unmapped and document as different
   codings. *Agreed.*
4. **Roads join verification depth** — Layer 1 defines the join path + CRS + city
   coverage only; no proximity check (Layer 3 spatial work). *Agreed.*
