# AGENTS.md — Pipeverse

Notebook-first analysis and modeling workspace for the **LaDe** courier-delivery dataset
(5 Chinese cities: `cq`, `hz`, `jl`, `sh`, `yt`). No Python package, scripts module, tests,
linter, or build system. Current cycle: **ML-01** (delivery-duration ETA), deterministic
track primary (Deterministic ANN, XGBoost, CatBoost, LightGBM), probabilistic ablation
(PANN + conformal GBDTs). ML-02/ML-03 locked datasets exist but are not in this cycle.

Read before editing: `documents/planning/PLAN.md` (single current plan: data
foundation, ML-01 tuning, selection, evaluation, artifact layout). Generated evidence is
in `documents/planning/eda/`; `archive/` is frozen history (superseded plans and the
pre-consolidation `README.md`, `01-data-and-eda.md`, `02-modeling-and-evaluation.md`);
`data/documents/LaDe.md` + `2306.10675v3.pdf` are the dataset docs/paper.

## Current state (2026-12-26)

- ML-01 data prep done: `data/processed/ML-01/{modeling,external}.parquet` +
  `ml01_processed.pkl` (positions-only pickle, ~84 MB; keys `folds`, `outer`, `meta`).
- Notebooks in `main_notebooks/ML-01/`: `ML-01-Analytics&Preprocessing.ipynb` and
  `ML-01-Data-Preparation.ipynb` executed; `ML-01-Deterministic-ANN.ipynb` drafted
  (tuning/training/evaluation cells not executed; no `run_config.json`);
  `ML-01-XGBoost.ipynb` fixed and search space aligned to
  `sample_scripts/Final-Framework.py` (not executed); `ML-01-CatBoost.ipynb` and
  `ML-01-LightGBM.ipynb` drafted from the XGBoost template (not executed);
  `ML-01-PANN-(ablation).ipynb` still has the old `X_raw` fold loader, to adapt.
- `output/*` is empty (no model artifacts yet). `output/model_selection/` not created.
- Pipeline pattern: Optuna 30 trials, one hyperparameter set per model, 7-fold mean
  RMSE-in-minutes objective (`expm1`, clipped at 0), folds cached once with a 10%
  carved early-stopping slice, `EarlyStopping` on log-space loss, global `EPOCHS`
  budget, no checkpoint saving. Selection: naive if clear gap, else formal
  (Nadeau–Bengio corrected paired t-test + Holm on `outer.validation`); never
  `external` or `outer.test` for selection.

## Locked facts (ML-01)

- Target: `duration_min = delivery_time − accept_time` at decision point `accept_time`;
  trained as `log1p(duration_min)`, reported in minutes after `expm1`.
- Data: `modeling.parquet` May–Sep, 3,403,096 rows; `external.parquet` Oct, 1,082,108
  rows (chronological holdout, untouched until final evaluation).
- 18 features = `splits['meta']['columns']`: `city_std`, `courier_id`, `aoi_id`,
  `aoi_type`, `region_id`, `dist_km`, `bearing_*`, `is_weekday`, cyclic time terms.
  `order_id` is identifier only; post-decision fields (`delivery_time`, `pickup_time`,
  GPS columns) are forbidden features; do not expand the feature set without a
  contract revision.
- Split: random outer 64/16/20 with `EXTERNAL_SEED=21` (train 2,177,980 / validate
  544,496 / test 680,620); 7-fold `KFold` on outer train; `external` is the untouched
  chronological holdout.
- Preprocessing (per fold and outer): `TargetEncoder(aoi_id, region_id, courier_id)`,
  `OneHotEncoder(aoi_type, city_std)`, `StandardScaler(dist_km)` → 37 encoded columns.
- Join rules: delivery↔pickup on `order_id` forbidden (independent counters); courier is
  city-scoped `(city_std, courier_id)`; CSV branch and pickle branch never joined;
  CSV `ds` is a 4-char string — never cast to int; year assumed 2022 (unverified).
- Position semantics: `splits['outer'][part]['position']` indexes the full
  `modeling.parquet` (or `external.parquet` for `external`); fold positions index the
  outer-train slice. Never mix the two frames.

## Execution split

- The owner runs final notebook execution and artifact regeneration (local GPU/CUDA and
  packages). Agents may run bounded smoke tests (temp copies/scripts) but must never
  claim un-executed changes as verified.
- Notebooks have no single cwd convention: check the first code cell's `ROOT`/`project_root`
  setup before running (ML-01 notebooks run from `main_notebooks/ML-01/`).
- Python 3.11.2. Set `MPLCONFIGDIR` to a writable dir for headless matplotlib. When the
  shell blocks multiline commands, write a temp script (workspace root) and delete it.
- Verify library behavior/API assumptions against the installed package via a smoke test
  before relying on them (e.g. PyTorch Lightning 2.6.1, XGBoost 3.2, scikit-learn 1.6).

## ML-01 notebook rules (owner)

Edit `main_notebooks/ML-01/*.ipynb` (not `Data-Definition.ipynb`) directly;
`sample_scripts/` is read-only reference.
- Match the owner's existing coding style; use straightforward, interpretable logic.
- Change only parts that are inaccurate, inconsistent, or required; leave the rest untouched.
- Comment only where changes occur or are genuinely required; keep comments succinct.
- Mark each edit with `# UPDATE: <comment.>` (not `# UPDATED:`).
- If a genuine error surfaces while fixing something else, flag it; do not fix it outside the
  current scope.
- Verification is assertion cells + written CSV/JSON artifacts (`all_passed` where present).

## Non-negotiables

- **Never `git add data/` or `git add output/`** — data is not gitignored (~7 GB parquet/pickle).
- `data/raw/` is immutable. `data/raw/modeling_datasets/` holds derived outputs by owner
  decision (excluded from `raw.sha256`).
- Do not use the pandas index as row identity: reset after `compute()` (Dask resets per
  partition) and index with positions via `.iloc`, never labels via `.loc`.
- `Path.cwd()`-based paths only; no absolute paths.
- Seeds: `INNER_SEED=42`, `EXTERNAL_SEED=21`; call `seed_everything` with an explicit seed
  and record it in result metadata (PANN notebook's default `7` is legacy).
- Unverified facts are labelled `verified: no`; every numeric claim cites an artifact.
- Ignore `.ipynb_checkpoints/` (Jupyter recreates them; checkpoints are never current).
- Raw/Parquet/trajectory are large (~7 GB, trajectory ~51M rows): use Polars lazy scans,
  avoid re-running Prerequisite/trajectory conversion unless needed.
- `.github/workflows/ci.yml` is empty; no CI gates.
