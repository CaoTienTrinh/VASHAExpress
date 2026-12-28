# Intermediate Layer Plan — Modeling Definition & Dataset Locking

> **Archived historical plan (frozen 2026-12-22).** Superseded by `documents/planning/README.md`, `01-data-and-eda.md` and `02-modeling-and-evaluation.md`. Kept for history only.

Status: planned, not implemented. Scope: fill §2 of `documents/planning/eda-workflow.md`
("Intermediate Layer — Modeling Definition & Dataset Locking") and make §3–§5
dataset-driven. Inputs: `documents/planning/eda/{definition.md,schema_fields.csv,join_matrix.csv,layer1_checks.json}`,
`data/processed/parquet/`, `data/documents/LaDe.md`, `data/documents/2306.10675v3.pdf`.
Numbers below cite `layer1_checks.json`; anything not yet computed is marked *(to compute
in the build cell)*.

Purpose: lock the ML problems as **materialized modeling datasets**, so Layer 2 (data
structure examination) and Layer 3 (statistical examination) operate on a specific
problem's dataset instead of the whole catalog. This is the gate between "what the data
is" (Layer 1) and "what condition the data is in" (Layer 2).

---

## 1. Scope and outputs

### Modeling datasets — `data/raw/modeling_datasets/` (owner-designated folder, created)

One Parquet per locked problem: candidate features + target + keys/flags/split.

| problem | dataset file | source | rows (baseline) | target |
|---|---|---|---|---|
| ML-01 | `ml01_delivery_duration.parquet` | `delivery_csv` (5 city Parquet) | 4,514,661 | `duration_min` |
| ML-02 | `ml02_pickup_duration.parquet` | `pickup_csv` (5 city Parquet) | 6,136,147 | `pickup_duration_min` |
| ML-03 | `ml03_delivery_rollover.parquet` | `delivery_csv` (5 city Parquet) | 4,514,661 | `rollover_flag` |

- `data/raw/modeling_datasets/modeling_features.csv` — travels with the datasets: one
  row per source field × problem (`problem_id, dataset_file, source_family, field, role,
  rationale`). Roles: `identifier`, `feature`, `target`, `flag`, `split`, or excluded
  (`forbidden_post_decision`, `not_included`). It is the allow/deny boundary and the
  data dictionary for the exported datasets.

### Documentation — `documents/planning/eda/`

Bundled into two files rendered from the same registry:

- `modeling_problems.csv` — one row per locked problem: ID, problem, source family,
  dataset file, rows, grain/key, target, task type, decision point, framing, primary /
  secondary metrics, split method, split cut dates and per-split row counts, status.
- `modeling_contracts.md` — human-readable bundle: locked-problem summary, dataset
  inventory (file, rows, columns, target, split cut dates), feature-role summary
  referencing `modeling_features.csv`, per-problem contract sheets (permitted vs
  excluded fields, flags), scope exclusions, revision triggers, verification evidence.

Not in this layer: null rates, duplicates, value-validity scans, distributions, plots,
quarantine, model training. Those stay in Layer 2/3/Synthesis — now run per modeling
dataset.

**Location note:** the owner designated `data/raw/modeling_datasets/` for the exports
although it sits under `data/raw/`. These are derived outputs, not immutable raw
inputs; `data/manifest/raw.sha256` does not include them and the original raw inputs are
untouched. The "raw is immutable" wording in `AGENTS.md` needs a carve-out for this
folder (open item, §7).

---

## 2. Locked problems

The owner confirmed the problem list: delivery duration, pickup duration, rollover
flagging. TG-04 (pickup window compliance) is **rule-derived** and stays a Layer 2
condition, not a prediction target. The pickle branch and trajectory remain separate
candidate sources and are **not** part of these three datasets.

| ID | problem | source family | grain / key | target | decision point | framing |
|---|---|---|---|---|---|---|
| ML-01 | Delivery duration (ETA) | `delivery_csv` | 1 row = 1 delivery order / `order_id` | `duration_min = delivery_time − accept_time` (minutes) | `accept_time` | regression, point + probabilistic |
| ML-02 | Pickup duration | `pickup_csv` | 1 row = 1 pickup order / `order_id` | `pickup_duration_min = pickup_time − accept_time` (minutes) | `accept_time` | regression, point + probabilistic |
| ML-03 | Rollover flag | `delivery_csv` | 1 row = 1 delivery order / `order_id` | `rollover_flag = delivery_time` date > `ds` date | `accept_time` | binary classification, calibrated probability |

Baselines from `layer1_checks.json` (`target` block): delivery rows 4,514,661 (positive
4,501,728, zero 12,930, negative 3, delivery after `ds` day 65,189, accept after `ds`
day 16); pickup rows 6,136,147 (negative 0, invalid window 0, before window start
1,526,474, after window end 113,651).

Notes locked into the contracts:

- **ML-03 semantics**: delivery has no promised deadline (time windows exist only for
  pickup), so the label is an **operating-day breach** (task unfinished past its `ds`
  day), not a customer-SLA breach. Positive rate 65,189 / 4,514,661 ≈ 1.44%, so report
  precision/recall or PR-AUC alongside calibration, not accuracy.
- **TG-04**: `pickup_window_compliance` is a deterministic function of `pickup_time`
  and `time_window_start/end`; it is a Layer 2 condition/descriptive rule and is not a
  modeling dataset.
- **Uncertainty framing**: all three problems lock a probabilistic framing
  (`P(Y | X)` / quantiles or calibrated probability). Point metrics stay secondary for
  paper comparability (`LaDe.md` §4.2: MAE/RMSE/ACC@20).
- **Time assumption**: year 2022 remains `verified: no`; target formulas follow the
  Layer 1 definitions exactly (no redefinition here).

---

## 3. Modeling dataset layout

Each dataset is a projection of the source Parquet: same rows as the source family
(no rows dropped; invalid/flagged rows stay with flags for Layer 2 to treat), in a
deterministic order (city order `cq, hz, jl, sh, yt`, then `order_id`). Post-decision
raw fields (`delivery_time`, `pickup_time`, their GPS fields) are **not written** to the
dataset; only the target derived from them.

Shared columns in every dataset:

| column | role | note |
|---|---|---|
| `order_id` | identifier | primary key; never a feature |
| `ds` | identifier / time | 4-char `'0501'`–`'1031'` |
| `city_std` | feature | Enum `['cq','hz','jl','sh','yt']` |
| `split` | split | `train` / `val` / `test` from the chronological `ds` cut dates |

### ML-01 `ml01_delivery_duration.parquet`

- **Features** (known at `accept_time`): `city_std`, `courier_id`, `aoi_id`, `aoi_type`,
  `region_id`, `lng`, `lat`, `accept_time`, `accept_gps_time`, `accept_gps_lng`,
  `accept_gps_lat`.
- **Target**: `duration_min` (Float64, minutes).
- **Flags**: `flag_zero_duration` (12,930), `flag_negative_duration` (3),
  `flag_rollover` (65,189), `flag_accept_after_ds_day` (16).
- **Not included**: `delivery_time`, `delivery_gps_time`, `delivery_gps_lng`,
  `delivery_gps_lat` (`forbidden_post_decision`), `delivery_*`-derived columns other
  than the target.

### ML-02 `ml02_pickup_duration.parquet`

- **Features**: `city_std`, `courier_id`, `aoi_id`, `aoi_type`, `region_id`, `lng`,
  `lat`, `accept_time`, `accept_gps_time`, `accept_gps_lng`, `accept_gps_lat`,
  `time_window_start`, `time_window_end`.
- **Target**: `pickup_duration_min` (Float64, minutes).
- **Flags**: `flag_negative_duration` (0), `flag_invalid_window` (0).
- **Not included**: `pickup_time`, `pickup_gps_time`, `pickup_gps_lng`,
  `pickup_gps_lat` (`forbidden_post_decision`).

### ML-03 `ml03_delivery_rollover.parquet`

- **Features**: same permitted delivery fields as ML-01.
- **Target**: `rollover_flag` (Boolean: `delivery_time` date > `ds` date).
- **Flags**: `flag_zero_duration`, `flag_negative_duration`,
  `flag_accept_after_ds_day`.
- **Not included**: same post-decision delivery fields as ML-01.

### Split lock

- Chronological 6:2:2 by `ds`, contiguous date blocks (`delivery_csv` shared by
  ML-01/ML-03; `pickup_csv` for ML-02).
- Cut dates computed at build time: sort distinct `ds`, choose the two cut dates whose
  cumulative row shares are closest to 60% / 80%; day counts and row shares recorded in
  `modeling_problems.csv` and `modeling_contracts.md`.
- `split` column written into every dataset; no random split.

### Scope exclusions (explicit, not silent)

- `delivery_pickle`, `pickup_pickle`, `trajectory`: not in ML-01..ML-03 datasets; kept
  as separate candidate sources (prior decision, unchanged).
- `roads`: not a locked feature source here; spatial road joins are Layer 3 work.
- `TG-04` and pickup window compliance: rule-derived condition, not a dataset.

---

## 4. Notebook implementation cells

Insert a new section `# Intermediate - Modeling Definition & Dataset Locking` in
`main_notebooks/EDA.ipynb` between `# Layer 1 - Data Definition` and
`# Layer 2 - Data Condition` (notebook-first; no scripts). Proposed cells:

1. **Setup / registry** — constants (`MODELING_DATASETS_DIR = ROOT / "data" / "raw" /
   "modeling_datasets"`, `EDA_DIR`), problem registry (ML-01..ML-03) and field-role
   registry; read `schema_fields.csv` and `layer1_checks.json`; verify field names exist
   in the source schemas and feature/excluded sets are disjoint.
2. **Split computation** — per source family, scan distinct `ds` with row counts, pick
   the two cut dates nearest 60% / 80%, record day counts and row shares.
3. **Export datasets** — for each problem, lazy-scan the source Parquet, derive
   target(s) and flags, attach `split`, select the dataset columns, write Parquet to
   `data/raw/modeling_datasets/`; write `modeling_features.csv` in the same folder.
4. **Write documentation** — `modeling_problems.csv` and `modeling_contracts.md` from the
   same registry and computed values (dataset inventory, contract sheets, split table,
   exclusions, verification).
5. **Verification cell** — assert for each dataset: file exists, row count matches
   `layer1_checks.json`, column set matches `modeling_features.csv` roles, target counts
   match Layer 1 baselines (e.g. `flag_negative_duration` 3, `flag_rollover` 65,189,
   `flag_zero_duration` 12,930), split values ⊆ {train,val,test}, split cut dates
   contiguous and within `0501`–`1031`, no forbidden post-decision field present, TG-04
   absent from targets, pickle/trajectory absent from dataset sources; write a
   verification section into `modeling_contracts.md`.

Owner runs final notebook execution; agent may smoke-test cell logic on bounded
single-city reads and verify written artifacts.

---

## 5. Verification criteria (gate)

- `data/raw/modeling_datasets/` contains 3 Parquet datasets + `modeling_features.csv`.
- Each dataset has exactly the columns whose `modeling_features.csv` role is not
  `forbidden_post_decision` / `not_included`; every included field exists in
  `schema_fields.csv` for its source family; no forbidden field appears.
- Row counts equal Layer 1 baselines (ML-01/ML-03 4,514,661; ML-02 6,136,147); target
  and flag counts match `layer1_checks.json` (e.g. ML-01 negative 3, zero 12,930,
  rollover 65,189; ML-02 negative 0, invalid window 0).
- `split` column present in every dataset; cut dates chronological, contiguous, shared
  by ML-01/ML-03; per-split row shares recorded.
- `modeling_problems.csv` has exactly 3 rows (ML-01..ML-03) and references the dataset
  files; `modeling_contracts.md` exists with dataset inventory, contract sheets,
  feature-role summary, exclusions, revision triggers, verification.
- TG-04 is recorded as rule-derived, not a target; pickle branch / trajectory / roads
  are explicitly out of locked scope.
- Raw inputs and source Parquet unchanged (`raw.sha256`, manifest).

---

## 6. Revision triggers and open items

Revision triggers — a Layer 2/3 finding that changes these must return to the lock
(recorded in `modeling_contracts.md`), not be patched silently in the later layer:

- a locked target has invalid rows exceeding the agreed handling (e.g. negative
  durations, unresolvable rollover arithmetic under the assumed year);
- a locked feature has condition findings that remove it (e.g. pickup accept GPS null
  45.3% / pickup GPS null 29.2% — decide drop / impute / model missingness);
- spatial/road features are added or rejected after Layer 3;
- any new problem, source, dataset, or split change.

Open items to confirm with the owner:

1. **`data/raw/modeling_datasets/` vs raw-immutability convention** — the folder is
   under `data/raw/` but holds derived outputs. Add an exception note in `AGENTS.md`
   (or move the folder under `data/processed/`); datasets are excluded from `raw.sha256`.
2. **ML-03 naming/semantics** — record as operating-day rollover breach; the owner
   described it as SLA-breach detection. Confirm whether the contract label keeps
   `rollover_flag` with the operating-day note, or is renamed.
3. **Probabilistic metrics** — framing is locked now; the exact metric set
   (pinball/CRPS, interval coverage/width for ML-01/02; Brier/log-loss/calibration for
   ML-03) and calibration-slice protocol can be finalized in Synthesis.
