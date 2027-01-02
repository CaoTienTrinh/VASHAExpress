#!/usr/bin/env python
# coding: utf-8

# ## Initial Preparation

# ### Import & Variables

# In[ ]:


from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import train_test_split
from typing import Union
from pathlib import Path
import lightgbm as lgb
# UPDATE: torch provides the CUDA VRAM/cache helpers used below.
import torch
import pandas as pd
import numpy as np
import logging
import optuna
import json
import pickle
import random
import time
import os
import gc
import re
# UPDATE: run_config input hashing, interpreter, and library versions.
import hashlib
import sys
import sklearn
# UPDATE: headless plotting for evaluation artifacts.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import warnings
warnings.filterwarnings("ignore", category=UserWarning)


# In[ ]:


project_root = Path(os.environ.get('ML-01', Path.cwd().parent.parent)).resolve()
data_path = project_root / "data" / "processed" / "ML-01" / "ml01_processed.pkl"

with open(data_path, 'rb') as file:
    splits = pickle.load(file)

# UPDATE: deterministic model output directory.
output_dir = project_root / "output" / "LightGBM"

tuning_dir = output_dir / "optuna_optimization"
tuning_dir.mkdir(parents=True, exist_ok=True)

model_out_dir = output_dir / "prediction_vs_target"
model_out_dir.mkdir(parents=True, exist_ok=True)

# UPDATE: evaluation, prediction, and trained-model output dirs.
artifacts_dir = output_dir / "artifacts"
eval_dir = artifacts_dir / "evaluation"
eval_dir.mkdir(parents=True, exist_ok=True)
pred_dir = artifacts_dir / "predictions"
pred_dir.mkdir(parents=True, exist_ok=True)
trained_model_dir = output_dir / "trained_model"
trained_model_dir.mkdir(parents=True, exist_ok=True)

cuda_available = torch.cuda.is_available()
# UPDATE: LightGBM uses "gpu"/"cpu" device strings.
device = "gpu" if cuda_available else "cpu"
print(f"Device: {device}")

N_TRIALS = 30

ONEHOT_COLUMS = ['aoi_type', 'city_std']
TARGET_ENC_COLUMNS = ['aoi_id', 'region_id', 'courier_id']
TRANSFORM_COLUMNS = ['dist_km']

INNER_SEED = 42
EXTERNAL_SEED = 21

DIVERGENCE_LIMIT = 100

K_FOLDS = 7


# ### Helper functions

# In[ ]:


def _peak_rss_mb():
    # UPDATE: VmHWM is the kernel high-water mark; process-wide and not resettable
    try:
        with open('/proc/self/status') as fh:
            for line in fh:
                if line.startswith('VmHWM:'):
                    return int(line.split()[1]) / 1024
    except OSError:
        return float('nan')
    return float('nan')


def _cpu_model():
    try:
        with open('/proc/cpuinfo') as fh:
            for line in fh:
                if line.startswith('model name'):
                    return line.split(':', 1)[1].strip()
    except OSError:
        return ''
    return ''


def _physical_cores():
    # UPDATE: logical cores double-count SMT, so count distinct (socket, core) pairs
    try:
        with open('/proc/cpuinfo') as fh:
            pairs = set()
            socket = core = None
            for line in fh:
                if line.startswith('physical id'):
                    socket = line.split(':')[1].strip()
                elif line.startswith('core id'):
                    core = line.split(':')[1].strip()
                    if socket is not None and core is not None:
                        pairs.add((socket, core))
            return len(pairs) if pairs else float('nan')
    except OSError:
        return float('nan')


def _ram_total_mb():
    try:
        with open('/proc/meminfo') as fh:
            for line in fh:
                if line.startswith('MemTotal:'):
                    return int(line.split()[1]) / 1024
    except OSError:
        return float('nan')
    return float('nan')


def _peak_vram_mb():
    # UPDATE: PyTorch allocator does not track LightGBM CUDA memory; report unmeasured.
    return float('nan')


# UPDATE: chunked SHA-256 for run_config input hashes.
def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


# UPDATE: mirror the ANN seeding helper for run reproducibility.
def seed_everything(seed: int = 42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


# In[ ]:


# UPDATE: frames are reloaded from Parquet; the pickle stores positions only.
def _load_raw(splits: dict) -> tuple[pd.DataFrame, np.ndarray]:
    meta = splits['meta']
    columns = meta['columns'] + [meta['target']]
    df = pd.read_parquet(project_root / meta['modeling_path'], columns=columns)
    position = splits['outer']['train']['position']

    assert meta['target_transform'] == 'log1p'
    X_raw = df.drop(columns=meta['target']).iloc[position].reset_index(drop=True)
    y_raw = np.log1p(df[meta['target']].to_numpy()[position])
    assert len(X_raw) == len(y_raw) == len(position)
    return X_raw, y_raw


# UPDATE: outer train/validate/test positions index the full modeling frame; external indexes external.parquet.
def _load_raw_frame(splits: dict, part: str) -> tuple[pd.DataFrame, np.ndarray]:
    meta = splits['meta']
    columns = meta['columns'] + [meta['target']]
    path = meta['modeling_path'] if part in ('train', 'validate', 'test') else meta['external_path']
    df = pd.read_parquet(project_root / path, columns=columns)

    assert meta['target_transform'] == 'log1p'
    X_raw = df.drop(columns=meta['target']).reset_index(drop=True)
    y_raw = np.log1p(df[meta['target']].to_numpy())
    return X_raw, y_raw


def _build_fold(splits: dict, X_raw: pd.DataFrame, y_raw: np.ndarray,
                fold_id: int, part: str) -> tuple[pd.DataFrame, np.ndarray]:
    # part is 'train_set' or 'validation_set'
    fold = splits['folds']['fold_splits'][fold_id]
    position = fold[part]['position']
    target_encoder = fold['target_encoder']
    ohe_encoder = fold['onehot_encoder']
    scaler  = fold['X_scaler']

    X_fold = X_raw.iloc[position].copy()
    y_fold = y_raw[position]
    assert len(X_fold) == len(position) == len(y_fold)

    target_enc = target_encoder.transform(X_fold[TARGET_ENC_COLUMNS])
    target_enc_df = pd.DataFrame(
        target_enc,
        columns=target_encoder.get_feature_names_out(TARGET_ENC_COLUMNS),
        index=X_fold.index,
    )
    X_fold = pd.concat([X_fold.drop(TARGET_ENC_COLUMNS, axis=1), target_enc_df], axis=1)

    ohe_enc = ohe_encoder.transform(X_fold[ONEHOT_COLUMS])
    ohe_enc_df = pd.DataFrame(
        ohe_enc,
        # UPDATE: missing columns= keyword made the feature names bind to index.
        columns=ohe_encoder.get_feature_names_out(ONEHOT_COLUMS),
        index=X_fold.index,
    )
    X_fold = pd.concat([X_fold.drop(ONEHOT_COLUMS, axis=1), ohe_enc_df], axis=1)

    X_fold[TRANSFORM_COLUMNS] = scaler.transform(X_fold[TRANSFORM_COLUMNS])
    return np.asarray(X_fold, dtype=np.float32), np.asarray(y_fold, dtype=np.float32)


def _build_train_test(splits: dict, X_raw: pd.DataFrame, y_raw: np.ndarray, 
                      part: str) -> tuple[pd.DataFrame, np.ndarray]:
    position = splits['outer'][part]['position']
    target_encoder = splits['outer']['target_encoder']
    ohe_encoder = splits['outer']['onehot_encoder']
    scaler = splits['outer']['X_scaler']

    X = X_raw.iloc[position].copy()
    y = y_raw[position]
    # UPDATE: guard that outer positions match the frame they index.
    assert position.max() < len(X_raw)
    assert len(X) == len(position) == len(y)

    target_enc = target_encoder.transform(X[TARGET_ENC_COLUMNS])
    target_enc_df = pd.DataFrame(
        target_enc,
        columns=target_encoder.get_feature_names_out(TARGET_ENC_COLUMNS),
        index=X.index,
    )
    X = pd.concat([X.drop(TARGET_ENC_COLUMNS, axis=1), target_enc_df], axis=1)

    ohe_enc = ohe_encoder.transform(X[ONEHOT_COLUMS])
    ohe_enc_df = pd.DataFrame(
        ohe_enc,
        # UPDATE: missing columns= keyword made the feature names bind to index.
        columns=ohe_encoder.get_feature_names_out(ONEHOT_COLUMS),
        index=X.index,
    )
    X = pd.concat([X.drop(ONEHOT_COLUMS, axis=1), ohe_enc_df], axis=1)
    X[TRANSFORM_COLUMNS] = scaler.transform(X[TRANSFORM_COLUMNS])
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.float32)


# UPDATE: carve the early-stopping slice from each fold's training set.
def _carve_stopping(X_temp, y_temp, test_size=0.10, seed=42):
    X_train, X_stop, y_train, y_stop = train_test_split(
        X_temp, y_temp, test_size=test_size, random_state=seed
    )
    return X_train, X_stop, y_train, y_stop


# In[ ]:


X_raw, y_raw = _load_raw(splits)


# ## Traning & Evaluation

# ### Optuna optimization

# In[ ]:


def base_trial(trial):
    return {
        'n_estimators': trial.suggest_int('n_estimators', 100, 1500),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.4),
        'max_depth': trial.suggest_int('max_depth', 1, 10),
        'num_leaves': trial.suggest_int('num_leaves', 2, 256),
        'bagging_fraction': trial.suggest_float('bagging_fraction', 0.1, 1.0),
        'feature_fraction': trial.suggest_float('feature_fraction', 0.1, 1.0),
        'min_child_samples': trial.suggest_int('min_child_samples', 1, 15),
        'reg_alpha': trial.suggest_float('reg_alpha', 1e-8, 10.0, log=True),
        'reg_lambda': trial.suggest_float('reg_lambda', 1e-8, 10.0, log=True),
        'bagging_freq': 1,
        'device': device,
        'verbosity': -1,
        # UPDATE: random_state is passed explicitly at model construction.
        'objective': 'regression',
        'metric': 'rmse'
    }

def _prepare_folds(splits, X_raw, y_raw):
    folds = []
    for fold_id in range(1, K_FOLDS+1):
        X_temp, y_temp = _build_fold(splits, X_raw, y_raw, fold_id, 'train_set')
        X_train, X_stop, y_train, y_stop = _carve_stopping(X_temp, y_temp, 0.10, INNER_SEED)
        X_val, y_val = _build_fold(splits, X_raw, y_raw, fold_id, 'validation_set')
        folds.append({
            'fold_id': fold_id,
            'train': (X_train, y_train),
            'stop': (X_stop, y_stop),
            'val': (X_val, y_val),
        })
        print(f"Fold {fold_id}: train {X_train.shape}, stop {X_stop.shape}, val {X_val.shape}")
    return folds

folds_cache = _prepare_folds(splits, X_raw, y_raw)
fold_n_train = [fold['train'][0].shape[0] for fold in folds_cache]
X_raw = y_raw = None
gc.collect()
print(f"Peak RSS after fold cache: {_peak_rss_mb():.1f} MB, peak VRAM: {_peak_vram_mb():.1f} MB")

def objective(trial):
    fold_objectives = []
    fold_fit_seconds = []
    # UPDATE: track boosting rounds per fold for throughput reporting.
    fold_rounds = []
    params = base_trial(trial)

    for fold in folds_cache:
        fold_id = fold['fold_id']
        X_train, y_train = fold['train']
        X_stop, y_stop = fold['stop']
        X_val, y_val = fold['val']

        model = lgb.LGBMRegressor(**params, random_state=INNER_SEED)
        # UPDATE: time each fold fit and record rounds trained.
        fit_t0 = time.perf_counter()
        model.fit(X_train, y_train, eval_set=[(X_stop, y_stop)],
                  callbacks=[lgb.early_stopping(10, verbose=False)])
        fold_fit_seconds.append(float(time.perf_counter() - fit_t0))
        fold_rounds.append(int(model.booster_.num_trees()))

        y_pred = model.predict(X_val)

        # UPDATE: prune non-finite or diverged log-space predictions.
        if not np.isfinite(y_pred).all() or np.abs(y_pred).max() > DIVERGENCE_LIMIT:
            raise optuna.TrialPruned("Predictions diverged")

        # UPDATE: clip predictions at 0 minutes, matching the ANN pipeline.
        y_pred = np.clip(np.expm1(y_pred.reshape(-1, 1)), 0, None)
        y_val = np.expm1(y_val.reshape(-1, 1))

        fold_rmse = root_mean_squared_error(y_pred, y_val)
        fold_objectives.append(float(fold_rmse))

        del model
        gc.collect()
        if cuda_available:
            torch.cuda.empty_cache()

    trial.set_user_attr('fold_rmse', fold_objectives)
    trial.set_user_attr('fold_fit_seconds', fold_fit_seconds)
    trial.set_user_attr('fold_rounds', fold_rounds)
    trial.set_user_attr('resolved_params', params)
    return float(np.mean(fold_objectives))

# UPDATE: mirror ANN seeding before tuning.
seed_everything(seed=INNER_SEED)

study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=INNER_SEED))
t0 = time.perf_counter()
study.optimize(objective, n_trials=N_TRIALS, show_progress_bar=False)
tune_seconds = time.perf_counter() - t0
print(f"Peak RSS after tuning: {_peak_rss_mb():.1f} MB, peak VRAM: {_peak_vram_mb():.1f} MB")

trials_df = study.trials_dataframe()
trials_df.insert(0, 'seed', INNER_SEED)
fold_rmse = [t.user_attrs.get('fold_rmse') for t in study.trials]
for i in range(K_FOLDS):
    trials_df.insert(1 + i, f'fold_rmse_{i+1}', [r[i] if r is not None else None for r in fold_rmse])

# UPDATE: per-fold boosting rounds, mirroring ANN fold_epochs columns.
fold_rounds = [t.user_attrs.get('fold_rounds') for t in study.trials]
for i in range(K_FOLDS):
    trials_df.insert(1 + K_FOLDS + i, f'fold_rounds_{i+1}', [r[i] if r is not None else None for r in fold_rounds])

runtime_rows = []
for trial in study.trials:
    if trial.state != optuna.trial.TrialState.COMPLETE:
        continue
    trial_fit = trial.user_attrs.get('fold_fit_seconds', [])
    trial_rounds = trial.user_attrs.get('fold_rounds', [])
    fit_total = float(np.sum(trial_fit))
    # UPDATE: samples seen = train rows per fold times rounds trained.
    samples_seen = int(sum(n * r for n, r in zip(fold_n_train, trial_rounds)))
    runtime_rows.append({
        'trial': trial.number,
        'duration_s': float(trial.duration.total_seconds()) if trial.duration is not None else np.nan,
        'fit_seconds_total': fit_total,
        'rounds_total': int(np.sum(trial_rounds)),
        'samples_seen': samples_seen,
        'train_samples_per_s': samples_seen / fit_total if fit_total > 0 else np.nan,
    })
runtime_df = pd.DataFrame(runtime_rows)


# In[ ]:


trials_df.to_csv(tuning_dir / 'optuna_trials.csv', index=False)
runtime_df.to_csv(tuning_dir / 'runtime.csv', index=False)

best_trial = study.best_trial
best_params = study.best_trial.user_attrs['resolved_params']
# UPDATE: align artifact set with ANN (best_params.json instead of pickle).
with open(tuning_dir / 'best_params.json', 'w') as f_bp:
    json.dump(best_params, f_bp, indent=2)

tuning_summary = {
    'model': 'LightGBM',
    'objective': 'mean fold RMSE in minutes (expm1)',
    'direction': 'minimize',
    'best_value': float(study.best_value),
    'best_params': best_params,
    'best_fold_rmse': [float(v) for v in best_trial.user_attrs.get('fold_rmse', [])],
    'best_fold_fit_seconds': [float(v) for v in best_trial.user_attrs.get('fold_fit_seconds', [])],
    # UPDATE: record per-fold boosting rounds for the best trial.
    'best_fold_rounds': [int(v) for v in best_trial.user_attrs.get('fold_rounds', [])],
    'n_trials': len(study.trials),
    'seed': INNER_SEED,
    'tune_seconds': float(tune_seconds),
    'peak_rss_mb': float(_peak_rss_mb()),
    'peak_vram_mb': float(_peak_vram_mb()),
    'device': str(device),
    'early_stopping': {'monitor': 'eval_metric (log-space RMSE)', 'early_stopping_rounds': 10},
    'metric_note': 'Objective is RMSE in minutes after expm1; Early stopping monitors log-space val RMSE.',
}
with open(tuning_dir / 'tuning_summary.json', 'w') as f_ts:
    json.dump(tuning_summary, f_ts, indent=2)

# UPDATE: align artifact set with ANN (locked_config.pkl).
locked = {'hyperparameters': best_params, 'early_stopping_rounds': 10}
with open(tuning_dir / 'locked_config.pkl', 'wb') as f1:
    pickle.dump(locked, f1)


# ### Evaluation helpers

# In[ ]:


def _feature_names(splits):
    columns = splits['meta']['columns']
    encoded = TARGET_ENC_COLUMNS + ONEHOT_COLUMS
    return (
        [c for c in columns if c not in encoded]
        + list(splits['outer']['target_encoder'].get_feature_names_out(TARGET_ENC_COLUMNS))
        + list(splits['outer']['onehot_encoder'].get_feature_names_out(ONEHOT_COLUMS))
    )


def _load_split_meta(splits, part, columns=('city_std', 'dist_km', 'month', 'aoi_type', 'is_weekday')):
    meta = splits['meta']
    path = meta['modeling_path'] if part in ('train', 'validate', 'test') else meta['external_path']
    position = splits['outer'][part]['position']
    df = pd.read_parquet(project_root / path, columns=list(columns))
    return df.iloc[position].reset_index(drop=True)


def _regression_metrics(y_true, y_pred):
    y_true = np.asarray(y_true).ravel()
    y_pred = np.asarray(y_pred).ravel()
    residual = y_pred - y_true
    abs_error = np.abs(residual)
    return {
        'n': int(len(y_true)),
        'mae': float(np.mean(abs_error)),
        'rmse': float(np.sqrt(np.mean(residual ** 2))),
        'r2': float(r2_score(y_true, y_pred)),
        'mean_bias': float(np.mean(residual)),
        'median_abs_error': float(np.median(abs_error)),
        'p90_abs_error': float(np.percentile(abs_error, 90)),
        'p99_abs_error': float(np.percentile(abs_error, 99)),
        'acc30': float(np.mean(abs_error < 30)),
        'under_prediction_rate': float(np.mean(y_pred < y_true)),
        'over_prediction_rate': float(np.mean(y_pred > y_true)),
        'residual_skew': float(pd.Series(residual).skew()),
        'abs_error_vs_true_spearman': float(pd.Series(abs_error).corr(pd.Series(y_true), method='spearman')),
    }


def _bootstrap_metrics(y_true, y_pred, n_boot=200, seed=EXTERNAL_SEED):
    y_true = np.asarray(y_true).ravel()
    y_pred = np.asarray(y_pred).ravel()
    rng = np.random.default_rng(seed)
    n = len(y_true)
    mae, rmse, acc30 = [], [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        residual = y_pred[idx] - y_true[idx]
        abs_error = np.abs(residual)
        mae.append(np.mean(abs_error))
        rmse.append(np.sqrt(np.mean(residual ** 2)))
        acc30.append(np.mean(abs_error < 30))
    return {
        'mae_lo95': float(np.percentile(mae, 2.5)),
        'mae_hi95': float(np.percentile(mae, 97.5)),
        'rmse_lo95': float(np.percentile(rmse, 2.5)),
        'rmse_hi95': float(np.percentile(rmse, 97.5)),
        'acc30_lo95': float(np.percentile(acc30, 2.5)),
        'acc30_hi95': float(np.percentile(acc30, 97.5)),
    }


def _segment_table(meta, y_true, y_pred):
    y_true = np.asarray(y_true).ravel()
    y_pred = np.asarray(y_pred).ravel()
    df = pd.DataFrame({
        'city_std': meta['city_std'].astype(str).to_numpy(),
        'month': meta['month'].astype(str).to_numpy(),
        'aoi_type': meta['aoi_type'].astype(str).to_numpy(),
        'is_weekday': meta['is_weekday'].astype(str).to_numpy(),
        'dist_bucket': pd.cut(
            meta['dist_km'],
            bins=[-0.01, 1, 3, 5, 10, 20, np.inf],
            labels=['0-1', '1-3', '3-5', '5-10', '10-20', '20+'],
        # UPDATE: astype(str) on a Categorical already returns an ndarray.
        ).astype(str),
        'duration_bucket': pd.cut(
            y_true,
            bins=[-0.01, 30, 60, 120, 240, 480, np.inf],
            labels=['0-30', '30-60', '60-120', '120-240', '240-480', '480+'],
        ).astype(str),
        'y_true': y_true,
        'y_pred': y_pred,
    })
    rows = []
    for segment in ['city_std', 'month', 'aoi_type', 'is_weekday', 'dist_bucket', 'duration_bucket']:
        for value, group in df.groupby(segment, observed=True):
            residual = group['y_pred'].to_numpy() - group['y_true'].to_numpy()
            abs_error = np.abs(residual)
            rows.append({
                'segment': segment,
                'value': str(value),
                'n': int(len(group)),
                'mae': float(np.mean(abs_error)),
                'rmse': float(np.sqrt(np.mean(residual ** 2))),
                'mean_bias': float(np.mean(residual)),
                'acc30': float(np.mean(abs_error < 30)),
            })
    return pd.DataFrame(rows)


# UPDATE: single-row LightGBM inference latency (median over a small sample).
def _single_row_latency(model, X_array, n_rows=200):
    n_rows = min(n_rows, len(X_array))
    latencies = []
    for i in range(n_rows):
        x = X_array[i:i+1]
        t0 = time.perf_counter()
        _ = model.predict(x)
        latencies.append(time.perf_counter() - t0)
    return float(np.median(latencies) * 1000)


# ### Model training

# In[ ]:


with open(tuning_dir / 'locked_config.pkl', "rb") as f2:
    locked_config = pickle.load(f2)

# UPDATE: read best params from the locked config, matching ANN.
lgbm_best_params = locked_config["hyperparameters"]


# In[ ]:


folds_cache = None
gc.collect()
if cuda_available:
    torch.cuda.empty_cache()

X_modeling_raw, y_modeling_raw = _load_raw_frame(splits, 'train')
X_external_raw, y_external_raw = _load_raw_frame(splits, 'external')

X_train, y_train = _build_train_test(splits, X_modeling_raw, y_modeling_raw, 'train')
X_val, y_val = _build_train_test(splits, X_modeling_raw, y_modeling_raw, 'validate')
X_test, y_test = _build_train_test(splits, X_modeling_raw, y_modeling_raw, 'test')
X_ext, y_ext = _build_train_test(splits, X_external_raw, y_external_raw, 'external')
# UPDATE: raw frames are no longer needed after the outer splits are encoded.
X_modeling_raw = y_modeling_raw = X_external_raw = y_external_raw = None
gc.collect()

# UPDATE: mirror ANN seeding before the final refit.
seed_everything(seed=EXTERNAL_SEED)

model = lgb.LGBMRegressor(**lgbm_best_params, random_state=EXTERNAL_SEED)

fit_t0 = time.perf_counter()
model.fit(X_train, y_train, eval_set=[(X_val, y_val)],
          callbacks=[lgb.early_stopping(10, verbose=False)])
fit_seconds = float(time.perf_counter() - fit_t0)

infer_t0 = time.perf_counter()
y_pred_val = model.predict(X_val)
y_pred_test = model.predict(X_test)
y_pred_ext = model.predict(X_ext)

infer_seconds = float(time.perf_counter() - infer_t0)
infer_samples = len(X_val) + len(X_test) + len(X_ext)

# UPDATE: single-row serving latency (median over a small sample).
latency_ms_median = _single_row_latency(model, X_test, n_rows=200)

split_parts = {'outer_val': 'validate', 'outer_test': 'test', 'external': 'external'}
split_preds = {
    # UPDATE: clip predictions at 0 minutes, matching the ANN pipeline.
    'outer_val': (np.clip(np.expm1(y_pred_val.reshape(-1, 1)), 0, None), np.expm1(y_val).reshape(-1, 1)),
    'outer_test': (np.clip(np.expm1(y_pred_test.reshape(-1, 1)), 0, None), np.expm1(y_test).reshape(-1, 1)),
    'external': (np.clip(np.expm1(y_pred_ext.reshape(-1, 1)), 0, None), np.expm1(y_ext).reshape(-1, 1)),
}
for name, part in split_parts.items():
    y_pred, y_true = split_preds[name]
    meta = _load_split_meta(splits, part)
    out = pd.DataFrame({
        'position': splits['outer'][part]['position'],
        'split': name,
        'y_true': np.asarray(y_true).ravel(),
        'y_pred': np.asarray(y_pred).ravel(),
        'city_std': meta['city_std'].astype(str).to_numpy(),
        'dist_km': meta['dist_km'].to_numpy(),
    })
    out['abs_error'] = np.abs(out['y_pred'] - out['y_true'])
    out['squared_error'] = (out['y_pred'] - out['y_true']) ** 2
    out.to_parquet(pred_dir / f'{name}.parquet', index=False)

model.booster_.save_model(str(trained_model_dir / "trained_model.txt"))
with open(trained_model_dir / 'feature_names.json', 'w') as f:
    json.dump(_feature_names(splits), f, indent=2)
with open(trained_model_dir / 'preprocessors.pkl', 'wb') as f:
    pickle.dump({
        'target_encoder': splits['outer']['target_encoder'],
        'onehot_encoder': splits['outer']['onehot_encoder'],
        'X_scaler': splits['outer']['X_scaler'],
    }, f)

# UPDATE: total samples seen = train rows times boosted rounds.
rounds_run = int(model.booster_.num_trees())

training_runtime = {
    'model': 'LightGBM',
    'fit_seconds': fit_seconds,
    'n_train': int(len(X_train)),
    'train_samples_per_s': float(len(X_train) * rounds_run / fit_seconds) if fit_seconds > 0 else np.nan,
    'infer_seconds': infer_seconds,
    'infer_samples': int(infer_samples),
    'infer_samples_per_s': float(infer_samples / infer_seconds) if infer_seconds > 0 else np.nan,
    'single_row_latency_ms_median': latency_ms_median,
    # UPDATE: GBDT size surrogate replaces torch parameter count; model file is LightGBM native.
    'n_boosted_rounds': rounds_run,
    'model_file_bytes': int((trained_model_dir / 'trained_model.txt').stat().st_size),
    'peak_rss_mb': float(_peak_rss_mb()),
    'peak_vram_mb': float(_peak_vram_mb()),
    'device': str(device),
    'seed': EXTERNAL_SEED,
    'target_transform': 'log1p',
}
pd.DataFrame([training_runtime]).to_csv(artifacts_dir / 'runtime.csv', index=False)

# UPDATE: record per-run config (split metadata, input hashes, seeds, library versions).
input_paths = {
    'modeling_parquet': project_root / splits['meta']['modeling_path'],
    'external_parquet': project_root / splits['meta']['external_path'],
    'splits_pickle': data_path,
}
run_config = {
    'model': 'LightGBM',
    'target': splits['meta']['target'],
    'target_transform': splits['meta']['target_transform'],
    'feature_columns': splits['meta']['columns'],
    'n_features_encoded': int(X_train.shape[1]),
    'k_folds': K_FOLDS,
    'seeds': {'INNER_SEED': INNER_SEED, 'EXTERNAL_SEED': EXTERNAL_SEED},
    'split_rows': {part: int(len(splits['outer'][part]['position'])) for part in ('train', 'validate', 'test', 'external')},
    'inputs': {name: {'path': str(path.relative_to(project_root)), 'bytes': int(path.stat().st_size), 'sha256': _file_sha256(path)}
               for name, path in input_paths.items()},
    'library_versions': {
        'python': sys.version.split()[0],
        'numpy': np.__version__,
        'pandas': pd.__version__,
        'scikit_learn': sklearn.__version__,
        'lightgbm': lgb.__version__,
        'torch': torch.__version__,
        'optuna': optuna.__version__,
    },
    'device': str(device),
}
with open(artifacts_dir / 'run_config.json', 'w') as f:
    json.dump(run_config, f, indent=2)


# ### Final evaluation

# In[ ]:


# UPDATE: compute metrics, baselines, segments, and bootstrap CIs from saved predictions.
split_parts = {'outer_val': 'validate', 'outer_test': 'test', 'external': 'external'}
pred_dfs = {name: pd.read_parquet(pred_dir / f'{name}.parquet') for name in split_parts}
meta_dfs = {name: _load_split_meta(splits, part) for name, part in split_parts.items()}
runtime_df = pd.read_csv(artifacts_dir / 'runtime.csv')

metric_rows = []
for name in split_parts:
    df = pred_dfs[name]
    y_true = df['y_true'].to_numpy()
    y_pred = df['y_pred'].to_numpy()
    row = _regression_metrics(y_true, y_pred)
    row.update(_bootstrap_metrics(y_true, y_pred))
    row['split'] = name
    metric_rows.append(row)
metrics_df = pd.DataFrame(metric_rows)
metric_cols = [
    'split', 'n', 'mae', 'rmse', 'r2', 'mean_bias', 'median_abs_error',
    'p90_abs_error', 'p99_abs_error', 'acc30', 'under_prediction_rate',
    'over_prediction_rate', 'residual_skew', 'abs_error_vs_true_spearman',
    'mae_lo95', 'mae_hi95', 'rmse_lo95', 'rmse_hi95', 'acc30_lo95', 'acc30_hi95',
]
metrics_df = metrics_df[metric_cols]
metrics_df.to_csv(eval_dir / 'metrics.csv', index=False)

# Baselines from the outer train split only.
train_ref = _load_split_meta(splits, 'train', columns=('duration_min', 'dist_km', 'city_std'))
global_median = float(train_ref['duration_min'].median())
city_medians = {
    str(k): float(v)
    for k, v in train_ref.groupby('city_std', observed=True)['duration_min'].median().items()
}
speed_km_per_min = float(np.median(train_ref['dist_km'].to_numpy() / train_ref['duration_min'].to_numpy()))

baseline_rows = []
for name in split_parts:
    df = pred_dfs[name]
    meta = meta_dfs[name]
    y_true = df['y_true'].to_numpy()
    city_median_pred = meta['city_std'].astype(str).map(city_medians).fillna(global_median).to_numpy()
    speed_pred = np.clip(meta['dist_km'].to_numpy() / speed_km_per_min, 0, None)
    for baseline_name, y_pred in {
        'global_median': np.full(len(y_true), global_median),
        'city_median': city_median_pred,
        'constant_speed': speed_pred,
    }.items():
        m = _regression_metrics(y_true, y_pred)
        baseline_rows.append({
            'split': name, 'baseline': baseline_name, 'n': m['n'],
            'mae': m['mae'], 'rmse': m['rmse'], 'mean_bias': m['mean_bias'], 'acc30': m['acc30'],
        })
baselines_df = pd.DataFrame(baseline_rows)
baselines_df.to_csv(eval_dir / 'baselines.csv', index=False)

# Segment breakdown.
segments = []
for name in split_parts:
    df = pred_dfs[name]
    seg = _segment_table(meta_dfs[name], df['y_true'].to_numpy(), df['y_pred'].to_numpy())
    seg.insert(0, 'split', name)
    segments.append(seg)
segments_df = pd.concat(segments, ignore_index=True)
segments_df.to_csv(eval_dir / 'segments.csv', index=False)
worst = segments_df[segments_df['n'] >= 1000].sort_values(['split', 'mae'], ascending=[True, False]).groupby('split').head(5)
worst.to_csv(eval_dir / 'worst_segments.csv', index=False)

metrics_payload = {
    'model': 'LightGBM',
    'target_transform': 'log1p',
    'metric_units': 'minutes (expm1, clipped at 0)',
    'acc30_definition': 'mean(|y_pred - y_true| < 30 minutes)',
    'splits': {row['split']: row for row in metrics_df.to_dict(orient='records')},
    'baselines': baselines_df.to_dict(orient='records'),
    'runtime': runtime_df.to_dict(orient='records')[0],
    'notes': {
        'outer_val': 'outer validate split; also monitored by Early Stopping in the refit (optimistic)',
        'outer_test': 'outer test split; untouched until final evaluation',
        'external': 'chronological October holdout; untouched until final evaluation',
        'bootstrap': 'percentile bootstrap, 200 resamples, seed=EXTERNAL_SEED',
    },
}
with open(eval_dir / 'metrics.json', 'w') as f:
    json.dump(metrics_payload, f, indent=2, default=float)


# ### Evaluation plots

# In[ ]:


# UPDATE: evaluation plots (prediction vs target, residuals, per-city MAE).
for name in split_parts:
    df = pred_dfs[name]
    y_true = df['y_true'].to_numpy()
    y_pred = df['y_pred'].to_numpy()

    upper = float(np.percentile(np.concatenate([y_true, y_pred]), 99.5))
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.hexbin(y_true, y_pred, gridsize=60, bins='log', mincnt=1)
    ax.plot([0, upper], [0, upper], color='red', linewidth=1)
    ax.set_xlim(0, upper)
    ax.set_ylim(0, upper)
    ax.set_xlabel('y_true (minutes)')
    ax.set_ylabel('y_pred (minutes)')
    ax.set_title(f'{name}: prediction vs target')
    fig.tight_layout()
    fig.savefig(model_out_dir / f'pred_vs_target_{name}.png', dpi=120)
    plt.close(fig)

    residual = y_pred - y_true
    lo, hi = np.percentile(residual, [1, 99])
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.hist(np.clip(residual, lo, hi), bins=60)
    ax.set_xlabel('residual (y_pred - y_true, minutes)')
    ax.set_ylabel('count')
    ax.set_title(f'{name}: residuals (clipped 1-99%)')
    fig.tight_layout()
    fig.savefig(model_out_dir / f'residuals_{name}.png', dpi=120)
    plt.close(fig)

    seg = segments_df[(segments_df['split'] == name) & (segments_df['segment'] == 'city_std')].sort_values('mae')
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(seg['value'], seg['mae'])
    ax.set_ylabel('MAE (minutes)')
    ax.set_title(f'{name}: MAE by city')
    fig.tight_layout()
    fig.savefig(model_out_dir / f'per_city_mae_{name}.png', dpi=120)
    plt.close(fig)

