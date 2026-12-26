# 02 — ML-01 Modeling and Evaluation Plan

> **Archived historical plan (frozen 2026-12-26).** Superseded by `documents/planning/PLAN.md`. Kept for history only.

Status: active (at archive time). ML-01 delivery duration (ETA), deterministic track primary; probabilistic
track is an ablation. ML-02/ML-03 are not part of this cycle.

## Scope and inputs

- Problem: predict `duration_min` for a delivery order at the decision point `accept_time`.
- Training/dev data: `data/processed/ML-01/modeling.parquet` (May–Sep, 3,403,096 rows).
- Out-of-time holdout: `data/processed/ML-01/external.parquet` (October, 1,082,108 rows).
- Splits and fitted preprocessors: `data/processed/ML-01/ml01_processed.pkl`
  (positions only + encoders/scalers + `meta`).
- Target: `log1p(duration_min)` for all models; all reported metrics in minutes after
  `expm1`. Do not mix log-target and raw-target training across candidates.

## Feature set and preprocessing

Features (18) are the columns in `splits['meta']['columns']`:
`city_std`, `courier_id`, `aoi_id`, `aoi_type`, `region_id`, `dist_km`, `bearing_deg`,
`bearing_sin`, `bearing_cos`, `is_weekday`, `min_sin/cos`, `hour_sin/cos`,
`day_of_week_sin/cos`, `month_sin/cos`.

- Feature list is locked to the contract: only the Intermediate layer's permitted fields
  (derived from `order_id`-free, post-decision-free inputs). Adding raw coordinates, GPS
  lag, or restoring `accept_time`/`ds` is a contract revision, not a default.
- Two preprocessing paths:
  - ANN/PANN: use per-fold `TargetEncoder`, `OneHotEncoder`, `StandardScaler` from the
    pickle.
  - GBDTs: native categorical handling (`categorical_feature` / `cat_features`) is
    preferred over one-hot + target encoding; if target encoding is kept, it must stay
    fold-local.
- Do not use the pandas index for selection; use stored positions with `.iloc`.

## Split design

- **Development (`modeling.parquet`)**: random outer split 64/16/20 (train / validate /
  test) with `EXTERNAL_SEED=21`; 7-fold `KFold` on the outer train for tuning.
- **External (`external.parquet`)**: chronological October holdout; untouched until final
  evaluation. Never used for tuning, early stopping, encoder fitting or model selection.
- Rationale: the modeling problem is posed as row-level (each row is a task with its own
  time context) and `courier_id` behaves as an organization/dispatch pool rather than an
  individual worker. Random CV estimates in-distribution performance; the chronological
  holdout estimates out-of-time generalization.
- Outer `validate` and `test` are both part of the development period: use `validate`
  for post-tuning comparison if needed; keep `test` and `external` for the final report.
- Caveat: rows repeat `courier_id`/`aoi_id`/`region_id`; random CV measures new tasks for
  seen organizations/areas. A grouped stress test is optional, not required.

## Models

Primary (deterministic):
- Deterministic ANN (single output, MSE, same ResidualBlock backbone as PANN)
- XGBoost
- CatBoost
- LightGBM

Ablation (probabilistic / later):
- PANN (existing probabilistic head)
- Conformal prediction versions of the gradient boosting models

## Tuning protocol

- Optuna per model; **one** hyperparameter set per model.
- Objective: mean validation loss across the 7 CV folds (minimize). Use the same loss
  scale across models for comparability (log-scale MSE or minutes-based MAE — state the
  choice in the result artifact).
- Folds are built and transformed once before the Optuna study; the cached arrays
  (float32) are reused across trials.
- Early stopping: carve a small slice (10%) from each fold's training set on the fly during
  fold loading. Score on the fold validation set only.
  - Leakage note (accepted, owner decision 2026-12-22): the stored encoders/scalers in the
    pickle were fit on the full fold train set before the carve, so the stop slice has
    faint encoder leakage. Accepted in exchange for simplicity: tuning is isolated from the
    final training/evaluation pipeline, and the carved slice is used only for early
    stopping. Documented explicitly; no refit on the post-carve subset.
- Record per-trial params, per-fold losses, mean loss, duration and state.
- Artifacts from tuning (`output/Deterministic-ANN/optuna_optimization/`): `optuna_trials.csv`
  (adds `fold_rmse_1..7`, `fold_epochs_1..7` and seed), `runtime.csv` (per-trial duration,
  fit seconds, epochs run, samples seen, train samples/s, batch size), `best_params.json`,
  `tuning_summary.json` (best value, best fold RMSE/epochs/fit seconds, n_trials, `EPOCHS`,
  seed, `tune_seconds`, peak RSS/VRAM, device, early-stopping config, metric note) and
  `locked_config.pkl`. Per-fold epochs use `trainer.current_epoch` (verified = epochs
  actually trained).
- Metric note: the tuning objective is mean fold RMSE in minutes after `expm1`;
  `EarlyStopping` monitors log-space MSE; the evaluated weights are the stopping-point
  model (no best-epoch restoration). State the same objective for all candidate models.
- ANN: a single global `EPOCHS` training budget is shared by tuning and the final
  refit; `EarlyStopping` (on log-space val loss) ends a fit early when it plateaus.
  No `ModelCheckpoint` is saved and no best-epoch is tracked or averaged; the trained
  model at the end of the run is evaluated directly.
- Seeds: model seed fixed; Optuna sampler seed fixed. Doc/keep `INNER_SEED=42`,
  `EXTERNAL_SEED=21` and add any new seed to the result metadata.

## Model selection after tuning

Goal: choose the final candidate(s) from the four deterministic models.

- **Naive path**: if the best-trial mean CV losses of the models are clearly distinct
  (best beats runner-up by more than a pre-defined practical margin, and the corrected
  paired test is significant), choose the best performer.
- **Formal path**: when losses are indistinguishable or the gap is slim, run pairwise
  significance tests and retain at most two models whose difference is not statistically
  distinguishable.

Recommended statistics:
- Practical-significance margin defined *before* looking at results (e.g. ≥0.5–1.0 min
  in MAE, or ~1% of the 105-min median).
- Primary: Nadeau–Bengio corrected resampled paired t-test across folds, pairwise, with
  Holm–Bonferroni correction across the 6 model pairs; report mean difference and 95% CI.
  Correction factor for k folds: `1/k + n_test/n_train`.
- Secondary/sensitivity: Wilcoxon signed-rank across folds (exact, low power with 7
  folds); paired bootstrap on the common outer validation set (group by `city_std`) for
  CI on ΔMAE/ΔRMSE. Row-level p-values will over-call tiny differences — rely on effect
  size and CI.
- Optional: Friedman + Nemenyi as an omnibus check; not the primary rule.
- Never use `external` or `outer.test` for selection. The best-trial CV loss is
  optimistic because hyperparameters were selected on those folds; compare tuned models on
  a common held-out set (`outer.validation`) for a less biased comparison.

## Final evaluation

- Evaluate selected model(s) on outer `test` and `external` (and `outer.validation` for
  reference). Report all splits separately.
- Point metrics in minutes: MAE, RMSE, R², mean bias, median / P90 / P99 absolute error,
  and `ACC@30` per `LaDe.md` §4.2. Log-scale metrics only secondary.
- Baselines: global median, per-city median, constant-speed / distance heuristic floor.
  LaDe paper numbers are reference only, not a direct benchmark.
- Segments: per city (note the tiny `jl` external sample), month, distance bucket,
  duration bucket, `aoi_type`, `is_weekday`. Time-of-day requires reconstructing from
  cyclic features or restoring `accept_time` upstream.
- Error behavior: under/over-prediction rates, residual skew and tails,
  heteroscedasticity, worst segments.
- Uncertainty/statistical: bootstrap CIs for metrics and model differences.
- Ablation: PANN and conformal GBDTs — coverage at nominal levels (e.g. 90/95%),
  interval width, coverage by city/duration bucket, pinball/CRPS, clipping at zero.
- Cost: tuning time, refit time, inference latency, model size, peak RAM/VRAM.

## Artifacts and output layout

Follow the existing shape under `output/`:

```text
output/<Model>/
  optuna_optimization/          # tuning artifacts (written by the tuning cells)
    optuna_trials.csv
    runtime.csv                 # per-trial tuning cost/throughput
    best_params.json
    tuning_summary.json
    locked_config.pkl
  artifacts/
    evaluation/metrics.csv, metrics.json
    evaluation/baselines.csv, segments.csv, worst_segments.csv
    predictions/{outer_val,outer_test,external}.parquet
    runtime.csv                 # refit + inference cost/throughput
  prediction_vs_target/        # plots: pred_vs_target_<split>.png, residuals_<split>.png, per_city_mae_<split>.png
  trained_model/               # trained_model.pt + feature_names.json + preprocessors.pkl
output/model_selection/
  cv_fold_metrics.csv
  paired_tests.csv
  selection_decision.json / .md
```

Predictions parquet columns: `position`, `split`, `y_true`, `y_pred`, `city_std`,
`dist_km`, `abs_error`, `squared_error`; ablation adds `lower`, `upper`,
`interval_width`, `covered`. Record a `run_config.json` per run: split metadata, input
hashes/versions, seed, library versions, target transform.

Deployed/frozen artifact needs a **single preprocessor fit on the full development set**
(not fold-specific); store it with the model.

## Ablation track (PANN + conformal)

- PANN: probabilistic head (mu, sigma) trained with NLL; report point metrics + interval
  coverage/width.
- Conformal: quantile GBDTs or interval regressors with split-conformal calibration on a
  held-out slice disjoint from training; report empirical coverage and width.
- Purpose: show UQ behavior/limitations relative to the deterministic models, not to
  compete for the headline model.

## Deployment outlook

Deferred until after model selection and final evaluation. Known requirements to capture
then: serving contract with Backend/Frontend (required point ETA; optional uncertainty
fields), feature parity between training and service, no post-decision fields at
inference, `expm1` + sanity clipping, frozen full-dev preprocessor, and a `ds`-driven
replay/monitoring plan (October `external` is a natural replay month). Specifics will be
planned separately and should not block current evaluation.
