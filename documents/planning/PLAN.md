# Pipeverse Plan — LaDe Delivery Duration (ML-01)

Status: active. Last consolidated: 2026-12-26.
This is the single current planning document (replaces `README.md`,
`01-data-and-eda.md` and `02-modeling-and-evaluation.md`, now frozen under `archive/`).
Generated data evidence lives in `documents/planning/eda/`; numbers there are the source
of truth for data facts and are not edited by hand.

## 1. Scope

- Dataset: LaDe courier-delivery data, 5 cities (`city_std`: `cq`, `hz`, `jl`, `sh`,
  `yt`). Notebook-first workspace (no package, tests, linter or build system).
- Active cycle: **ML-01 — delivery-duration ETA**. Target
  `duration_min = delivery_time − accept_time` at decision point `accept_time`;
  trained as `log1p(duration_min)`, reported in minutes after `expm1` (clipped at 0).
- Deterministic track primary: Deterministic ANN, XGBoost, CatBoost, LightGBM.
  Probabilistic ablation: PANN and conformal GBDTs.
- ML-02 (pickup duration) and ML-03 (rollover flag) have locked datasets in
  `data/raw/modeling_datasets/` but are outside this cycle.
- References: `data/documents/LaDe.md` + `2306.10675v3.pdf` (dataset docs/paper);
  `sample_scripts/ML-01/` (converted notebooks, read-only); `sample_scripts/Final-Framework.py`
  (source of the GBDT search-space ranges).

## 2. Data foundation (closed)

### Sources

| Source family | Raw input | Grain | Key | Rows |
|---|---|---|---|---|
| delivery_csv | `data/raw/delivery/delivery_<city>.csv` | 1 delivery order | `order_id` | 4,514,661 |
| pickup_csv | `data/raw/pickup/pickup_<city>.csv` | 1 pickup order | `order_id` | 6,136,147 |
| roads | `data/raw/road_network/roads.csv` (TAB) | 1 OSM way | `osm_id` | 531,280 |
| delivery_pickle | `data/raw/data_with_trajectory_20s/delivery_five_cities.pkl` | 1 MD5-keyed event | `order_id` | 934,299 |
| pickup_pickle | `data/raw/data_with_trajectory_20s/pickup_five_cities.pkl` | 1 MD5-keyed event | `order_id` | 1,123,309 |
| trajectory | `data/raw/data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl` | 1 ping (~20 s) | `(postman_id, gps_time)` | 51,122,257 |

Windows: CSV `ds` = 184 days (`0501`–`1031`); pickle `ds` = 31 days (`321`–`420`).

### Prerequisite (implemented)

`main_notebooks/Data-Definition.ipynb` (`# Libraries & Preparations`, `# Prerequisite`)
converts raw inputs to 14 typed Parquet files in `data/processed/parquet/` (zstd):
`delivery_{cq,hz,jl,sh,yt}.parquet`, `pickup_{cq,hz,jl,sh,yt}.parquet`, `roads.parquet`,
`delivery_five_cities.parquet`, `pickup_five_cities.parquet`,
`courier_detailed_trajectory_20s.parquet`. Also written: `data/manifest/raw.sha256`
(14 inputs), `parquet_build.json` (rows, schema, NaN→null counts, time-parse counts,
library versions, assumptions), `parquet_verification.json`.

Conventions: CSV IDs `Int32`; timestamps `Datetime('us')` with year assumed 2022
(`assumed_year_verified: false`); CSV `ds` stays `Utf8` (leading zeros); missing
coordinates → `null`; `roads.maxspeed == 0` → `null`; roads geometry as WKT + WKB +
planar `length_m` in EPSG:3857. Raw inputs are never modified.

### Layer 1 — definition, joins, targets (implemented)

Artifacts in `documents/planning/eda/`: `schema_fields.csv` (94 rows), `join_matrix.csv`
(22 rows), `definition.md`, `layer1_checks.json` (`all_passed: true`).

Join facts to respect:

- `order_id` is globally unique within delivery and within pickup, but delivery ↔ pickup
  on `order_id` is **forbidden** (independent counters).
- Courier is city-scoped: use `(city_std, courier_id)`; `(courier_id, ds)` is a
  shift-level grouping, not a parcel link.
- Pickup `aoi_id` / `region_id` are subsets of delivery's: reference dictionaries only.
- CSV branch and pickle branch must never be joined (integer IDs vs MD5, different CRS,
  disjoint date windows); `courier_id` ↔ `postman_id` forbidden.
- `typecode` (pickle) ≠ `aoi_type` (CSV); no mapping.
- Roads join only by `city_std` + spatial proximity after transforming CSV degrees
  (spatial join not run).

Target candidates: TG-01 `duration_min`, TG-02 `rollover_flag`, TG-03
`pickup_duration_min` (TG-04 rule-derived, never a target). Year 2022 assumed; negative
durations are invalid, not dropped silently.

### Intermediate lock (implemented)

Artifacts: `documents/planning/eda/modeling_problems.csv`,
`documents/planning/eda/modeling_contracts.md`, datasets in `data/raw/modeling_datasets/`
(derived outputs by owner decision, excluded from `raw.sha256`):

| ID | Problem | Source | Rows | Target |
|---|---|---|---|---|
| ML-01 | Delivery duration (ETA) | delivery_csv | 4,514,661 | `duration_min` |
| ML-02 | Pickup duration | pickup_csv | 6,136,147 | `pickup_duration_min` |
| ML-03 | Rollover flag | delivery_csv | 4,514,661 | `rollover_flag` |

Feature roles live per problem in `ML-01_features.csv`, `ML-02_features.csv`,
`ML-03_features.csv`. Rules carried forward: `order_id` is identifier only;
post-decision fields (`delivery_time`, `pickup_time`, their GPS columns) are forbidden
features; `duration_min` is forbidden as an ML-03 feature; pickle branch, trajectory,
roads and TG-04 are outside the locked datasets.

**Superseded in the lock artifacts:** the chronological 6:2:2 split and the "point +
probabilistic" primary framing recorded in `modeling_contracts.md` /
`modeling_problems.csv` are replaced by this document; the datasets remain valid inputs.

## 3. ML-01 data preparation (done)

### Cleaning, features and outputs

`main_notebooks/ML-01/ML-01-Analytics&Preprocessing.ipynb` reads
`data/raw/modeling_datasets/ml01_delivery_duration.parquet` (Dask), cleans and engineers
features, and writes:

- `data/processed/ML-01/modeling.parquet` — May–Sep, 3,403,096 rows
- `data/processed/ML-01/external.parquet` — Oct, 1,082,108 rows
- plots in `data/processed/eda/plots/` (`ml01_duration_distribution.png`,
  `ml01_spearman_heatmap.png`, `ml01_pearson_heatmap.png`)

Cleaning: drop nulls and duplicate rows; `0 < duration_min < 3406`; latitude/longitude
bounds checks; lat/lng swap fix; drop null-island rows. Rows with `duration_min` 0 or
negative are removed (4,485,204 rows before the month split, below the locked 4,514,661).

Derived features replace raw location/time columns:

- `dist_km`, `bearing_deg`, `bearing_sin`, `bearing_cos` (accept GPS → stop)
- `is_weekday`, `min_sin/cos`, `hour_sin/cos`, `day_of_week_sin/cos`, `month_sin/cos`,
  `month` (from `accept_time`)
- dropped after derivation: `lng`, `lat`, `accept_gps_lng/lat`, `accept_gps_time`,
  `accept_time` (absolute stop coordinates and GPS lag remain permitted by the lock but
  are not used)

Distribution (May–Sep): median 105 min, mean 161.5, SD 224.5, P90 317, P99 1058; per-city
medians: cq 146, hz 115, jl 172, sh 73, yt 207. External (Oct): mean 170.8, median 105;
`jl` is tiny in external (~1,060 rows).

### Feature set and contract

Features (18) are `splits['meta']['columns']`: `city_std`, `courier_id`, `aoi_id`,
`aoi_type`, `region_id`, `dist_km`, `bearing_deg`, `bearing_sin`, `bearing_cos`,
`is_weekday`, `min_sin/cos`, `hour_sin/cos`, `day_of_week_sin/cos`, `month_sin/cos`.
`month` is in the parquet for segmentation only. The feature list is locked to the
contract: adding raw coordinates, GPS lag, or restoring `accept_time`/`ds` is a contract
revision, not a default. Candidate expansions are recorded in §6 (deferred until the
current setup is baselined).

### Split design and preprocessing

`main_notebooks/ML-01/ML-01-Data-Preparation.ipynb`:

- Target `log1p(duration_min)` for all models; all reported metrics in minutes after
  `expm1`. Do not mix log-target and raw-target training across candidates.
- **Development (`modeling.parquet`)**: random outer split 64/16/20
  (train / validate / test), `EXTERNAL_SEED=21` → train 2,177,980, validate 544,496,
  test 680,620; 7-fold `KFold` (`EXTERNAL_SEED=21`) on outer train for tuning.
- **External (`external.parquet`)**: chronological October holdout, untouched until final
  evaluation; never used for tuning, early stopping, encoder fitting or model selection.
- Per fold and for the outer split: `TargetEncoder` (`aoi_id`, `region_id`,
  `courier_id`; `smooth="auto", cv=5`), `OneHotEncoder` (`aoi_type`, `city_std`),
  `StandardScaler` (`dist_km`) fit on the respective train subset → 37 encoded columns.
- Pickle `data/processed/ML-01/ml01_processed.pkl` (~84 MB) holds positions, encoders and
  `meta` only: `folds` (fold_splits 1..7 with `train_set`/`validation_set` positions),
  `outer` (train/validate/test/external positions + outer encoders), `meta` (feature
  columns, parquet paths, target, target transform). Frames reload from Parquet.
- **Position semantics**: `splits['outer'][part]['position']` indexes the full
  `modeling.parquet` (or `external.parquet` for `external`); fold positions index the
  outer-train slice. Never mix the two frames. Use stored positions with `.iloc`.

Rationale and caveats: the problem is row-level (each row is a task with its own time
context) and `courier_id` behaves as an organization/dispatch pool. Random CV estimates
in-distribution performance; the chronological holdout estimates out-of-time
generalization. Rows repeat `courier_id`/`aoi_id`/`region_id`, so random CV measures new
tasks for seen organizations/areas; a grouped stress test is optional. `outer.validate`
and `outer.test` are both part of the development period: use `validate` for post-tuning
comparison, keep `test` and `external` for the final report.

Preprocessing practice: all deterministic notebooks currently use the pickle's per-fold
encoded arrays (37 columns). Native categorical handling for GBDTs is a possible future
direction (if adopted, target encoding must stay fold-local).

## 4. ML-01 modeling plan (active)

### Tuning protocol

- Optuna per model, **one** hyperparameter set per model, `N_TRIALS = 30`, sampler seed
  `INNER_SEED=42`.
- Objective: mean fold RMSE in `log1p` space (no `expm1`) across the 7 CV folds
  (minimize); same objective across all candidate models. Training loss is Huber in
  `log1p` space with tuned `huber_delta`; the Optuna objective stays RMSE because Huber's
  scale depends on `huber_delta` and is not comparable across trials or models.
- Folds are built and transformed once before the study; cached float32 arrays are reused
  across trials.
- Early stopping: carve 10% from each fold's training set (`_carve_stopping`, seed
  `INNER_SEED`); early stop on the carved slice using RMSE in `log1p` space; score on the
  fold validation set only. ANN: `EarlyStopping(val_rmse, patience=10, min_delta=1e-5)`,
  global `EPOCHS = 150` budget, no checkpoint saving, stopping-point model evaluated
  directly. GBDTs: `early_stopping_rounds=10` on the carved slice with log-space RMSE
  eval metric; GBDT equivalents use `eval_set`/`callbacks`; the stopping-point model is
  evaluated directly.
- Record per-trial params, per-fold loss (`fold_log_rmse_1..7`), per-fold fit seconds and
  per-fold rounds (ANN: `fold_epochs_1..7`; GBDTs: `fold_rounds_1..7`), mean loss,
  duration, state, runtime/throughput (`runtime.csv`: duration, fit seconds,
  rounds/epochs, samples seen, train samples/s).
- Seeds: `INNER_SEED=42`, `EXTERNAL_SEED=21`; `seed_everything` before tuning and before
  the final refit (GBDT notebooks mirror the ANN helper); record seeds in artifacts.
- Metric note: tuning objective is mean fold RMSE in `log1p` space (no `expm1`);
  training loss is Huber in `log1p` space with tuned `huber_delta`; early stopping
  monitors RMSE in `log1p` space; evaluated weights are the stopping-point model (no
  best-epoch restoration). State the same objective for all candidate models.
- Leakage note (accepted 2026-12-22): stored encoders/scalers were fit on the full fold
  train set before the 10% carve, so the stop slice has faint encoder leakage; accepted
  for simplicity, no refit on the post-carve subset.

### Search spaces (implemented)

- **Deterministic ANN**: `num_layers` 1–6; per-layer `n_units_l*` 16–512; `dropout`
  0.0–0.5; `residual_activation`, `head_activation` ∈ {ReLU, LeakyReLU, GELU, Tanh};
  `lr` 1e-5–1e-2; `weight_decay` 1e-6–1e-2 (log); `optimizer` ∈ {Adam, AdamW};
  `batch_size` ∈ {32, 64, 128}; `huber_delta` 0.1–2.0 (log); training loss Huber in
  `log1p` space; `EPOCHS = 150`.
- **XGBoost**: `n_estimators` 100–1500; `learning_rate` 0.01–0.4; `max_depth` 1–10;
  `subsample` 0.1–1.0; `colsample_bytree` 0.1–1.0; `min_child_weight` 1–15 (int);
  `reg_alpha` 1e-8–10.0 (log); `reg_lambda` 1e-8–10.0 (log); `huber_delta` 0.1–2.0 (log)
  mapped to `huber_slope`; fixed `tree_method='hist'`,
  `objective='reg:pseudohubererror'`, `eval_metric='rmse'`, `device` string, `verbosity=0`;
  `base_score` is set to the fold-train mean during tuning and the outer-train mean in
  the refit (pseudo-Huber initialisation workaround).
- **CatBoost**: `iterations` 100–1500; `learning_rate` 0.01–0.4; `depth` 1–10;
  `random_strength` 1e-8–1.0 (log); `l2_leaf_reg` 0.1–10.0 (log, floor added because
  Huber is unstable at very small values); `huber_delta` 0.1–2.0 (log); fixed
  `loss_function='Huber:delta=<huber_delta>'`, `eval_metric='RMSE'`,
  `task_type='GPU' if cuda_available else 'CPU'`, `logging_level='Silent'`,
  `allow_writing_files=False`; the target is centered by the train log1p mean during
  fitting and the mean is restored before prediction (Huber stability workaround).
- **LightGBM**: `n_estimators` 100–1500; `learning_rate` 0.01–0.4; `max_depth` 1–10;
  `num_leaves` 2–256; `bagging_fraction` 0.1–1.0; `feature_fraction` 0.1–1.0;
  `min_child_samples` 1–15 (int); `reg_alpha` 1e-8–10.0 (log); `reg_lambda` 1e-8–10.0
  (log); `huber_delta` 0.1–2.0 (log) mapped to `alpha`; fixed `bagging_freq=1`,
  `objective='huber'`, `metric='rmse'`, `device='gpu' if cuda_available else 'cpu'`,
  `verbosity=-1`.
- GBDT ranges follow `sample_scripts/Final-Framework.py`; Huber is adopted as the training
  loss in `log1p` space while RMSE in `log1p` space remains the common tuning/evaluation
  objective. `random_state`/`random_seed` are passed at model construction, not in the
  space.

### Model selection after tuning

Goal: choose the final candidate(s) from the four deterministic models.

- **Naive path**: if the best-trial mean CV losses of the models are clearly distinct
  (best beats runner-up by more than a pre-defined practical margin, and the corrected
  paired test is significant), choose the best performer.
- **Formal path**: when losses are indistinguishable or the gap is slim, run pairwise
  significance tests and retain at most two models whose difference is not statistically
  distinguishable.
- Practical-significance margin defined before looking at results (e.g. ≥0.5–1.0 min in
  MAE, or ~1% of the 105-min median).
- Primary: Nadeau–Bengio corrected resampled paired t-test across folds, pairwise, with
  Holm–Bonferroni correction across the 6 model pairs; report mean difference and 95% CI.
  Correction factor for k folds: `1/k + n_test/n_train`.
- Secondary/sensitivity: Wilcoxon signed-rank across folds (exact, low power with 7
  folds); paired bootstrap on the common outer validation set (group by `city_std`) for
  CI on ΔMAE/ΔRMSE. Row-level p-values over-call tiny differences — rely on effect size
  and CI. Optional: Friedman + Nemenyi as an omnibus check.
- Never use `external` or `outer.test` for selection. The best-trial CV loss is
  optimistic because hyperparameters were selected on those folds; compare tuned models
  on a common held-out set (`outer.validation`). Accepted 2026-12-26: `outer.validation`
  is also monitored by early stopping in the final refit (optimistic); `outer.test` and
  `external` remain untouched.

### Final evaluation

- Evaluate selected model(s) on outer `test` and `external` (and `outer.validation` for
  reference); report all splits separately.
- Point metrics in minutes: MAE, RMSE, R², mean bias, median / P90 / P99 absolute error,
  `ACC@30` per `LaDe.md` §4.2; log-scale metrics only secondary.
- Baselines: global median, per-city median, constant-speed / distance heuristic floor.
  LaDe paper numbers are reference only, not a direct benchmark.
- Segments: per city (note tiny `jl` external sample), month, distance bucket, duration
  bucket, `aoi_type`, `is_weekday`. Time-of-day requires reconstructing from cyclic
  features or restoring `accept_time` upstream.
- Error behavior: under/over-prediction rates, residual skew and tails,
  heteroscedasticity, worst segments.
- Uncertainty: bootstrap CIs for metrics and model differences.
- Ablation: PANN and conformal GBDTs — coverage at nominal levels (e.g. 90/95%),
  interval width, coverage by city/duration bucket, pinball/CRPS, clipping at zero.
- Cost: tuning time, refit time, inference latency, model size, peak RAM/VRAM.

### Artifacts and output layout

```text
output/<Model>/
  optuna_optimization/
    optuna_trials.csv          # per-trial params + fold_log_rmse_1..7 + fold_rounds/epochs + seed
    runtime.csv                # per-trial tuning cost/throughput
    best_params.json
    tuning_summary.json
    locked_config.pkl          # {'hyperparameters': ..., ...}
  artifacts/
    evaluation/metrics.csv, metrics.json
    evaluation/baselines.csv, segments.csv, worst_segments.csv
    predictions/{outer_val,outer_test,external}.parquet
    runtime.csv                # refit + inference cost/throughput
    run_config.json            # split metadata, input hashes, seeds, library versions, target transform
  prediction_vs_target/        # pred_vs_target_<split>.png, residuals_<split>.png, per_city_mae_<split>.png
  trained_model/               # model file + feature_names.json + preprocessors.pkl
output/model_selection/
  cv_fold_metrics.csv
  paired_tests.csv
  selection_decision.json / .md
```

Model files: ANN `trained_model.pt`; XGBoost `trained_model.json`; CatBoost
`trained_model.cbm`; LightGBM `trained_model.txt`. Predictions parquet columns:
`position`, `split`, `y_true`, `y_pred`, `city_std`, `dist_km`, `abs_error`,
`squared_error`; ablation adds `lower`, `upper`, `interval_width`, `covered`. Deployed /
frozen artifact needs a single preprocessor fit on the full development set (not
fold-specific), stored with the model.

### Ablation track (PANN + conformal)

- PANN: probabilistic head (mu, sigma) trained with NLL; report point metrics + interval
  coverage/width.
- Conformal: quantile GBDTs or interval regressors with split-conformal calibration on a
  held-out slice disjoint from training; report empirical coverage and width.
- Purpose: show UQ behavior/limitations relative to the deterministic models, not to
  compete for the headline model.

### Deployment outlook

Deferred until after model selection and final evaluation. Requirements to capture then:
serving contract with Backend/Frontend (required point ETA; optional uncertainty fields),
feature parity between training and service, no post-decision fields at inference,
`expm1` + sanity clipping, frozen full-dev preprocessor, and a `ds`-driven
replay/monitoring plan (October `external` is a natural replay month).

## 5. Current status (2026-12-26)

| Area | State |
|---|---|
| EDA: Prerequisite, Layer 1, Intermediate lock | complete; evidence in `documents/planning/eda/` and `data/manifest/` |
| Data prep outputs (`modeling.parquet`, `external.parquet`, `ml01_processed.pkl`) | generated; `ML-01-Analytics&Preprocessing.ipynb` and `ML-01-Data-Preparation.ipynb` executed |
| `ML-01-Deterministic-ANN.ipynb` | tuning → training → evaluation pipeline drafted; tuning/training/evaluation cells not executed; no `run_config.json` in this notebook |
| `ML-01-XGBoost.ipynb` | 21-cell notebook drafted; runtime bugs fixed; search space aligned to `Final-Framework.py`; not executed |
| `ML-01-CatBoost.ipynb` | 21-cell notebook drafted from the XGBoost template; not executed |
| `ML-01-LightGBM.ipynb` | 21-cell notebook drafted from the XGBoost template; not executed |
| `ML-01-PANN-(ablation).ipynb` | stale old `X_raw` fold loader; needs positions-only pickle adaptation |
| `output/` | empty; `output/model_selection/` not created |
| Model selection | not started |

Next steps: run the deterministic notebooks (tuning → training → evaluation) and verify
artifacts; adapt the PANN notebook to the positions-only pickle; then run model selection
on `outer.validation` and the final evaluation on `outer_test` + `external`. Deployment is
planned after that.

## 6. Decisions, accepted caveats, open items

Accepted:

- 2026-12-22 — tuning stop-slice encoder leakage (encoders fit on full fold train before
  the carve); documented, no refit.
- 2026-12-26 — `outer.validation` is used as the early-stopping `eval_set` in the final
  refit (metrics marked optimistic); `outer.test` and `external` stay untouched.
- 2026-12-31 — Huber training loss with tuned `huber_delta`; tuning objective and early
  stopping use RMSE in `log1p` space. XGBoost `base_score` is set to the train mean and
  CatBoost centers the log1p target (with `l2_leaf_reg >= 0.1`) because the installed
  libraries' Huber implementations are numerically unstable otherwise.
- GBDT search spaces follow `Final-Framework.py` ranges; Huber is the training loss in
  `log1p` space while RMSE in `log1p` space is the common objective; device switches as
  listed above.
- CatBoost uses `task_type='GPU'/'CPU'`; LightGBM uses `device='gpu'/'cpu'`; XGBoost uses
  `device='cuda'/'cpu'`.
- GBDT notebooks write `run_config.json` with input hashes (chunked SHA-256), seeds and
  library versions; `peak_vram_mb` reports `NaN` for GBDTs (PyTorch allocator cannot
  observe them); the `n_boosted_rounds` runtime key holds GBDT tree counts.

Open:

- Training-row target encodings use the full-fit `TargetEncoder.transform` (not
  cross-fitted `fit_transform`); rare categories (AOI support ≤5: ~1.5% of rows) leak
  their own target into training features. Options: cross-fitted encodings, accept and
  document, or native categoricals for GBDTs. Shared across Data-Preparation, ANN and the
  GBDT notebooks.
- `ML-01-Deterministic-ANN.ipynb` does not write `run_config.json` (gap vs the artifact
  layout above); GBDT notebooks do.
- `device` vocabulary differs across models (`cuda` vs `gpu`); optional cross-model
  cleanup.
- GPU paths are unverified locally (`cuda_available` is False).

### Deferred: feature-expansion candidates (post-baseline)

Decision (2026-12-31): run and evaluate the current 18-feature setup first; these
candidates are recorded for review afterwards, not adopted now. Each is a contract
revision and requires rebuilding `modeling.parquet`/`external.parquet` (and therefore
`ml01_processed.pkl`, whose positions index that row order).

| Candidate | Status | Evidence / constraint | Cost to adopt |
|---|---|---|---|
| Raw stop coords `lng`, `lat` | permitted by lock (`role=feature`), dropped after derivation | not present in processed parquet; coarse spatial signal already absorbed by `aoi_id`/`region_id` target encoding | re-derive + re-encode; retune all models |
| Accept GPS `accept_gps_lng`, `accept_gps_lat` | permitted by lock, dropped after derivation | 3,377 nulls in the locked 4,514,661 rows (~0.075%) | as above; null handling needed |
| `accept_time` (absolute / day-level) | permitted by lock, dropped after cyclic derivation | extrapolates poorly to the October `external` holdout by construction | re-derive + re-encode; time-aware validation |
| `accept_gps_time` / GPS lag | permitted by lock, unused | empirically vacuous: identical to `accept_time` in 4,514,661 / 4,514,661 rows (lag = 0, no nulls) | rule out; no signal to extract |
| `month` | in processed parquet, segmentation only | not in `meta['columns']` | already available; add only if for segmentation, not as feature |
| Road features (Layer 3 spatial join: network distance, `fclass`, `maxspeed`) | outside locked datasets; join permitted (`city_std` + proximity after CRS transform), never run | largest unused source of travel-time signal, but a new feature family | new spatial-join pipeline; road graph distance |
| Courier workload / queue at accept (point-in-time) | derived, not in lock | needs historical orders per `(city_std, courier_id)` strictly before `accept_time`; leak-free construction required | new pipeline + contract revision |
| Second-harmonic / interaction time terms (hour × city, weekday × hour) | derived from existing raw fields | representation choice within the current contract | lowest cost; derived features only |
| Native categoricals for GBDTs | noted in §3 preprocessing practice | encoding lever on existing fields; fold-local target encoding mandatory | model-side change only |

Not candidates (hard exclusions, not oversights): post-decision fields (`delivery_time`,
`delivery_gps_*`), `flag_*` columns (target-derived), `order_id` (identifier), `city`
(redundant with `city_std`), and the pickle/trajectory branches (not joinable to the CSV
branch by contract).

## 7. Superseded records

Where archived or generated records disagree with this document, this document wins:

| Old statement | Where | Current |
|---|---|---|
| Notebook is `main_notebooks/EDA.ipynb` | archived plans | `main_notebooks/Data-Definition.ipynb` |
| Intermediate layer "planned, not implemented" | archived `layerintermediate-plan.md` | implemented; datasets and contracts exist |
| Chronological 6:2:2 split by `ds` for ML-01 | `eda/modeling_contracts.md`, `eda/modeling_problems.csv` | random development split of May–Sep `modeling.parquet` (outer 64/16/20) + chronological October `external.parquet` holdout; 7-fold CV on outer train |
| "point + probabilistic" framing as primary | `eda/modeling_contracts.md`, `eda/modeling_problems.csv` | deterministic modeling primary; probabilistic (PANN + conformal) ablation |
| Layer 2/3/Synthesis in `Data-Definition.ipynb` | archived `eda-workflow.md` | conditioning and feature work in `main_notebooks/ML-01/` notebooks |

`eda/modeling_contracts.md` and `eda/modeling_problems.csv` are generated Intermediate
artifacts kept as the record of the lock; they are not edited by hand. Some archived and
generated files cite the pre-consolidation document names (`README.md`, `01-data-and-eda.md`,
`02-modeling-and-evaluation.md`); they are frozen history.

## 8. Working conventions

- Notebook-first; one cell group = one step; explicit `assert` verification; every step
  writes an artifact. Ignore `.ipynb_checkpoints/`.
- Do not use the pandas index as row identity: reset after `compute()` and index with
  positions via `.iloc`, never labels via `.loc`.
- Never mutate `data/raw/`; `data/raw/modeling_datasets/` is the owner-designated derived
  output folder. Never `git add data/` or `git add output/`.
- Seeds: `INNER_SEED=42`, `EXTERNAL_SEED=21`; `seed_everything` with an explicit seed and
  record it in result metadata.
- Unverified facts are labelled `verified: no`; every numeric claim cites an artifact.
- Notebook edit rules and agent execution boundaries: see `AGENTS.md`.
