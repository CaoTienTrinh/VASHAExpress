#!/usr/bin/env python
# coding: utf-8

# ## Initial Preparation

# ### Import & Variables

# In[2]:


import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
import pytorch_lightning as pl
# UPDATE: ModelCheckpoint dropped; global EPOCHS budget + EarlyStopping only.
from pytorch_lightning.callbacks import EarlyStopping
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import train_test_split
from typing import Union
from pathlib import Path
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
# UPDATE: headless plotting for evaluation artifacts.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import warnings
warnings.filterwarnings("ignore", category=UserWarning)


# In[2]:


project_root = Path(os.environ.get('ML-01', Path.cwd().parent.parent)).resolve()
data_path = project_root / "data" / "processed" / "ML-01" / "ml01_processed.pkl"

with open(data_path, 'rb') as file:
    splits = pickle.load(file)

# UPDATE: deterministic model output directory.
output_dir = project_root / "output" / "Deterministic-ANN"

# UPDATE: no checkpoint dirs; tuning and training share the global EPOCHS budget.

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
device = torch.device("cuda" if cuda_available else "cpu")
print(f"Device: {device}")

def seed_everything(seed: int = 42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False

N_TRIALS = 30
EPOCHS = 150

ONEHOT_COLUMS = ['aoi_type', 'city_std']
TARGET_ENC_COLUMNS = ['aoi_id', 'region_id', 'courier_id']
TRANSFORM_COLUMNS = ['dist_km']

INNER_SEED = 42
EXTERNAL_SEED = 21

K_FOLDS = 7


# ### Helper functions

# In[3]:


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
    # UPDATE: CUDA work is asynchronous, so synchronise before reading the counter
    if not cuda_available:
        return float('nan')
    torch.cuda.synchronize()
    return torch.cuda.max_memory_allocated() / 1e6


# In[4]:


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


# In[3]:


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


def _predict_delivery_duration(model, val_loader, device):
    model.to(device)
    model.eval()
    y_val_pred_list, y_val_true_list = [], []
    with torch.no_grad():
        for X, y in val_loader:
            pred = model(X.to(device)).cpu().numpy()
            # UPDATE: clip predictions at 0 minutes.
            y_val_pred_list.append(np.clip(np.expm1(pred), 0, None))
            y_val_true_list.append(np.expm1(y.numpy()))
    duration_pred = np.concatenate(y_val_pred_list, axis=0)
    duration_true = np.concatenate(y_val_true_list, axis=0)

    return duration_pred, duration_true


def _carve_stopping(X_temp, y_temp, test_size=0.10, seed=42):
    X_train, X_stop, y_train, y_stop = train_test_split(
        X_temp, y_temp, test_size=test_size, random_state=seed
    )
    return X_train, X_stop, y_train, y_stop


# In[ ]:


# UPDATE: load outer train frames once for all fold loaders.
X_raw, y_raw = _load_raw(splits)


# ### Dataset initialization

# In[27]:


class ML01Dataset(Dataset):
    def __init__(self, features, labels):
        self.X = torch.tensor(features, dtype=torch.float32)
        self.y = torch.tensor(labels, dtype=torch.float32).view(-1, 1)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


# In[31]:


def _load_data(X, y, batch_size=32, 
               shuffle=True, num_workers=0):
    dataset = ML01Dataset(np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.float32))
    return DataLoader(dataset, batch_size=batch_size, shuffle=shuffle, num_workers=num_workers)


# ## Traning & Evaluation

# ### Model class

# In[6]:


def get_activation(name):
    return {
        'ReLU': nn.ReLU(),
        'LeakyReLU': nn.LeakyReLU(),
        'GELU': nn.GELU(),
        'Tanh': nn.Tanh(),
    }.get(name, nn.Tanh())


# In[7]:


class ResidualBlock(nn.Module):
    def __init__(self, input_size, output_size, dropout_rate, residual_activation):
        super().__init__()
        self.norm = nn.LayerNorm(input_size)
        self.transform = nn.Linear(input_size, output_size)
        self.activation = get_activation(residual_activation)
        self.drop = nn.Dropout(dropout_rate)
        self.shortcut = (nn.Linear(input_size, output_size)
                         if input_size != output_size else nn.Identity())

    def forward(self, x):
        residual = self.shortcut(x)
        out = self.norm(x)
        out = self.activation(self.transform(out))
        out = self.drop(out)
        return residual + out


# In[30]:


# UPDATE: deterministic single-output ANN module (was PANNModule).
class ANNModule(pl.LightningModule):
    def __init__(self, input_size=18, hidden_sizes=[32, 128], dropout=0.1, residual_activation='ReLU',
                lr=1e-3, weight_decay=1e-4, head_activation='GELU', optimizer='AdamW'):
        super().__init__()
        self.save_hyperparameters()
        self.lr = lr
        self.weight_decay = weight_decay
        self.optimizer_name = optimizer

        layers = []
        prev = input_size
        for h in hidden_sizes:
            layers.append(ResidualBlock(prev, h, dropout, residual_activation))
            prev = h

        layers.append(nn.Sequential(
            nn.Linear(prev, 64),
            get_activation(head_activation),
            nn.Dropout(dropout),
            nn.Linear(64, 1),
        ))
        self.network = nn.Sequential(*layers)

    def forward(self, x):
        return self.network(x)

    # UPDATE: instance method so self.criterion(...) binds correctly.
    def criterion(self, y_hat, y):
        return (y_hat - y).pow(2).mean()

    def _step(self, batch):
        X, y = batch
        y = y.view(-1, 1)
        y_hat = self(X)
        return self.criterion(y_hat, y)

    def training_step(self, batch, batch_idx):
        X, y = batch
        loss = self.criterion(self(X), y)
        self.log('train_loss', loss, on_epoch=True, prog_bar=False)
        return loss

    def validation_step(self, batch, batch_idx):
        X, y = batch
        loss = self.criterion(self(X), y)
        self.log('val_loss', loss, on_epoch=True, prog_bar=False)
        return loss

    def configure_optimizers(self):
        opt_cls = (torch.optim.AdamW if self.optimizer_name == 'AdamW'
                   else torch.optim.Adam)
        return opt_cls(self.parameters(), lr=self.lr, weight_decay=self.weight_decay)


# ### Optuna optimization

# In[ ]:


seed_everything(seed=INNER_SEED)

def base_trial(trial):
    num_layers = trial.suggest_int('num_layers', 1, 6)
    return {
        # UPDATE: dropped unused input_size; the model uses X_train.shape[1].
        'hidden_sizes': [trial.suggest_int(f'n_units_l{i}', 16, 512) for i in range(num_layers)],
        'dropout': trial.suggest_float('dropout', 0.0, 0.5),
        'residual_activation': trial.suggest_categorical('residual_activation', ['ReLU', 'LeakyReLU', 'GELU', 'Tanh']),
        'lr': trial.suggest_float('lr', 1e-5, 1e-2),
        'weight_decay': trial.suggest_float('weight_decay', 1e-6, 1e-2, log=True),
        'head_activation': trial.suggest_categorical('head_activation', ['ReLU', 'LeakyReLU', 'GELU', 'Tanh']),
        'optimizer': trial.suggest_categorical('optimizer', ['Adam', 'AdamW']),
        'batch_size': trial.suggest_categorical('batch_size', [32, 64, 128]),
    }

# UPDATE: build and carve all folds once before tuning (encoding is expensive).
def _prepare_folds(splits, X_raw, y_raw):
    folds = []
    for fold_id in range(1, K_FOLDS+1):
        X_temp, y_temp = _build_fold(splits, X_raw, y_raw, fold_id, 'train_set')
        X_train, X_stop, y_train, y_stop = _carve_stopping(X_temp, y_temp, 0.10, INNER_SEED)
        X_val, y_val = _build_fold(splits, X_raw, y_raw, fold_id, 'validation_set')
        folds.append({
            'train': (X_train, y_train),
            'stop': (X_stop, y_stop),
            'val': (X_val, y_val),
        })
        print(f"Fold {fold_id}: train {X_train.shape}, stop {X_stop.shape}, val {X_val.shape}")
    return folds

folds_cache = _prepare_folds(splits, X_raw, y_raw)
# UPDATE: train sample counts per fold for throughput reporting.
fold_n_train = [fold['train'][0].shape[0] for fold in folds_cache]
# UPDATE: free the raw frames once the fold cache exists (only folds_cache is used below).
X_raw = y_raw = None
gc.collect()
print(f"Peak RSS after fold cache: {_peak_rss_mb():.1f} MB, peak VRAM: {_peak_vram_mb():.1f} MB")

def objective(trial):
    fold_objectives = []
    # UPDATE: per-fold epochs and fit seconds for throughput reporting.
    fold_epochs = []
    fold_fit_seconds = []
    params = base_trial(trial)

    for fold in folds_cache:
        X_train, y_train = fold['train']
        X_stop, y_stop = fold['stop']
        X_val, y_val = fold['val']

        inner_train_dl = _load_data(X_train, y_train, params['batch_size'], shuffle=True, num_workers=0)
        inner_stop_dl = _load_data(X_stop, y_stop, params['batch_size'], shuffle=False, num_workers=0)
        inner_val_dl = _load_data(X_val, y_val, params['batch_size'], shuffle=False, num_workers=0)

        model = ANNModule(
            input_size=X_train.shape[1], hidden_sizes=params['hidden_sizes'], dropout=params['dropout'],
            residual_activation=params['residual_activation'], lr=params['lr'], weight_decay=params['weight_decay'],
            head_activation=params['head_activation'], optimizer=params['optimizer']
        )
        inner_es = EarlyStopping(monitor='val_loss', patience=10, mode='min', min_delta=1e-5)

        trainer = pl.Trainer(
            max_epochs=EPOCHS, enable_progress_bar=False,
            logger=False, enable_checkpointing=False,
            accelerator='gpu' if cuda_available else 'cpu',
            devices=1, enable_model_summary=False,
            gradient_clip_val=5.0,
            callbacks=[inner_es]
        )
        fit_t0 = time.perf_counter()
        trainer.fit(model, inner_train_dl, inner_stop_dl)
        fold_fit_seconds.append(float(time.perf_counter() - fit_t0))
        fold_epochs.append(int(trainer.current_epoch))

        # UPDATE: evaluate the trained model directly; no checkpoint/best-epoch selection.
        y_pred, y_true = _predict_delivery_duration(model, inner_val_dl, device)

        fold_rmse = root_mean_squared_error(y_true, y_pred)

        fold_objectives.append(float(fold_rmse))
        # UPDATE: drop per-fold objects and release cached/torch memory between folds.
        del model, inner_train_dl, inner_stop_dl, inner_val_dl
        gc.collect()
        if cuda_available:
            torch.cuda.empty_cache()

    # UPDATE: persist per-fold RMSE and resolved params (hidden_sizes is list-valued).
    trial.set_user_attr('fold_rmse', fold_objectives)
    trial.set_user_attr('fold_epochs', fold_epochs)
    trial.set_user_attr('fold_fit_seconds', fold_fit_seconds)
    trial.set_user_attr('resolved_params', params)
    return float(np.mean(fold_objectives))

study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=INNER_SEED))
t0 = time.perf_counter()
study.optimize(objective, n_trials=N_TRIALS, show_progress_bar=False)
tune_seconds = time.perf_counter() - t0
print(f"Peak RSS after tuning: {_peak_rss_mb():.1f} MB, peak VRAM: {_peak_vram_mb():.1f} MB")

trials_df = study.trials_dataframe()
# UPDATE: one study spans all folds; seed is INNER_SEED and there is no single fold_id.
trials_df.insert(0, 'seed', INNER_SEED)
fold_rmse = [t.user_attrs.get('fold_rmse') for t in study.trials]
for i in range(K_FOLDS):
    trials_df.insert(1 + i, f'fold_rmse_{i+1}', [r[i] if r is not None else None for r in fold_rmse])

# UPDATE: per-fold epochs columns and per-trial runtime/throughput table.
fold_epochs = [t.user_attrs.get('fold_epochs') for t in study.trials]
for i in range(K_FOLDS):
    trials_df.insert(1 + K_FOLDS + i, f'fold_epochs_{i+1}', [r[i] if r is not None else None for r in fold_epochs])

runtime_rows = []
for trial in study.trials:
    if trial.state != optuna.trial.TrialState.COMPLETE:
        continue
    trial_epochs = trial.user_attrs.get('fold_epochs', [])
    trial_fit = trial.user_attrs.get('fold_fit_seconds', [])
    fit_total = float(np.sum(trial_fit))
    samples_seen = int(sum(n * e for n, e in zip(fold_n_train, trial_epochs)))
    runtime_rows.append({
        'trial': trial.number,
        'duration_s': float(trial.duration.total_seconds()) if trial.duration is not None else np.nan,
        'fit_seconds_total': fit_total,
        'epochs_total': int(np.sum(trial_epochs)),
        'samples_seen': samples_seen,
        'train_samples_per_s': samples_seen / fit_total if fit_total > 0 else np.nan,
        'batch_size': trial.params.get('batch_size'),
    })
runtime_df = pd.DataFrame(runtime_rows)

# UPDATE: hidden_sizes is list-valued; take resolved params from the trial user attr.
best_params = study.best_trial.user_attrs['resolved_params']
locked = {'hyperparameters': best_params, 'epochs': EPOCHS}


# In[ ]:


trials_df.to_csv(tuning_dir / 'optuna_trials.csv', index=False)
runtime_df.to_csv(tuning_dir / 'runtime.csv', index=False)

# UPDATE: persist best params and a tuning summary (metric, seed, budget, cost).
best_trial = study.best_trial
with open(tuning_dir / 'best_params.json', 'w') as f_bp:
    json.dump(best_params, f_bp, indent=2)

tuning_summary = {
    'model': 'Deterministic-ANN',
    'objective': 'mean fold RMSE in minutes (expm1)',
    'direction': 'minimize',
    'best_value': float(study.best_value),
    'best_params': best_params,
    'best_fold_rmse': [float(v) for v in best_trial.user_attrs.get('fold_rmse', [])],
    'best_fold_epochs': [int(v) for v in best_trial.user_attrs.get('fold_epochs', [])],
    'best_fold_fit_seconds': [float(v) for v in best_trial.user_attrs.get('fold_fit_seconds', [])],
    'n_trials': len(study.trials),
    'epochs_budget': EPOCHS,
    'seed': INNER_SEED,
    'tune_seconds': float(tune_seconds),
    'peak_rss_mb': float(_peak_rss_mb()),
    'peak_vram_mb': float(_peak_vram_mb()),
    'device': str(device),
    'early_stopping': {'monitor': 'val_loss (log-space MSE)', 'patience': 10, 'min_delta': 1e-5},
    'metric_note': 'Objective is RMSE in minutes after expm1; EarlyStopping monitors log-space val MSE; evaluated weights are the stopping-point model (no best-epoch restoration).',
}
with open(tuning_dir / 'tuning_summary.json', 'w') as f_ts:
    json.dump(tuning_summary, f_ts, indent=2)

with open(output_dir / "optuna_optimization" / "locked_config.pkl", "wb") as f1:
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


def _single_row_latency(model, X_array, device, n_rows=200):
    model.eval()
    n_rows = min(n_rows, len(X_array))
    x_sample = torch.tensor(X_array[:n_rows], dtype=torch.float32)
    latencies = []
    with torch.no_grad():
        for i in range(n_rows):
            x = x_sample[i].unsqueeze(0).to(device)
            if cuda_available:
                torch.cuda.synchronize()
            t0 = time.perf_counter()
            _ = model(x)
            if cuda_available:
                torch.cuda.synchronize()
            latencies.append(time.perf_counter() - t0)
    return float(np.median(latencies) * 1000)


# ### Model training

# In[ ]:


with open(output_dir / "optuna_optimization" / "locked_config.pkl", "rb") as f2:
    locked_config = pickle.load(f2)

ann_best_params = locked_config["hyperparameters"]


# In[ ]:


seed_everything(seed=EXTERNAL_SEED)

# UPDATE: release the tuning fold cache before loading the outer splits.
folds_cache = None
gc.collect()
if cuda_available:
    torch.cuda.empty_cache()

# UPDATE: select the frame each outer split indexes (modeling vs external).
X_modeling_raw, y_modeling_raw = _load_raw_frame(splits, 'train')
X_external_raw, y_external_raw = _load_raw_frame(splits, 'external')

X_train, y_train = _build_train_test(splits, X_modeling_raw, y_modeling_raw, 'train')
X_val, y_val = _build_train_test(splits, X_modeling_raw, y_modeling_raw, 'validate')
X_test, y_test = _build_train_test(splits, X_modeling_raw, y_modeling_raw, 'test')
X_ext, y_ext = _build_train_test(splits, X_external_raw, y_external_raw, 'external')
# UPDATE: raw frames are no longer needed after the outer splits are encoded.
X_modeling_raw = y_modeling_raw = X_external_raw = y_external_raw = None
gc.collect()

train_dl = _load_data(X_train, y_train, ann_best_params['batch_size'], shuffle=True, num_workers=0)
val_dl = _load_data(X_val, y_val, ann_best_params['batch_size'], shuffle=False, num_workers=0)
test_dl = _load_data(X_test, y_test, ann_best_params['batch_size'], shuffle=False, num_workers=0)
ext_dl = _load_data(X_ext, y_ext, ann_best_params['batch_size'], shuffle=False, num_workers=0)

model = ANNModule(
    input_size=X_train.shape[1], hidden_sizes=ann_best_params['hidden_sizes'], dropout=ann_best_params['dropout'],
    residual_activation=ann_best_params['residual_activation'], lr=ann_best_params['lr'], weight_decay=ann_best_params['weight_decay'],
    head_activation=ann_best_params['head_activation'], optimizer=ann_best_params['optimizer']
)
# UPDATE: global EPOCHS budget; EarlyStopping only, no checkpoint saving.
es = EarlyStopping(monitor='val_loss', patience=10, mode='min', min_delta=1e-5)

trainer = pl.Trainer(
    max_epochs=EPOCHS, enable_progress_bar=False,
    logger=False, enable_checkpointing=False,
    accelerator='gpu' if cuda_available else 'cpu',
    devices=1, enable_model_summary=False,
    gradient_clip_val=5.0,
    callbacks=[es]
)
fit_t0 = time.perf_counter()
trainer.fit(model, train_dl, val_dl)
fit_seconds = float(time.perf_counter() - fit_t0)
epochs_run = int(trainer.current_epoch)

# UPDATE: predict validate/test/external and time batched inference.
if cuda_available:
    torch.cuda.synchronize()
infer_t0 = time.perf_counter()
y_pred_val, y_true_val = _predict_delivery_duration(model, val_dl, device)
y_pred_test, y_true_test = _predict_delivery_duration(model, test_dl, device)
y_pred_ext, y_true_ext = _predict_delivery_duration(model, ext_dl, device)
if cuda_available:
    torch.cuda.synchronize()
infer_seconds = float(time.perf_counter() - infer_t0)
infer_samples = len(X_val) + len(X_test) + len(X_ext)

# UPDATE: single-row serving latency (median over a small sample).
latency_ms_median = _single_row_latency(model, X_test, device, n_rows=200)

# UPDATE: save split predictions parquet (minutes, clipped at 0).
split_parts = {'outer_val': 'validate', 'outer_test': 'test', 'external': 'external'}
split_preds = {
    'outer_val': (y_pred_val, y_true_val),
    'outer_test': (y_pred_test, y_true_test),
    'external': (y_pred_ext, y_true_ext),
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

# UPDATE: save trained model, feature order, and outer preprocessors.
torch.save(model.state_dict(), trained_model_dir / 'trained_model.pt')
with open(trained_model_dir / 'feature_names.json', 'w') as f:
    json.dump(_feature_names(splits), f, indent=2)
with open(trained_model_dir / 'preprocessors.pkl', 'wb') as f:
    pickle.dump({
        'target_encoder': splits['outer']['target_encoder'],
        'onehot_encoder': splits['outer']['onehot_encoder'],
        'X_scaler': splits['outer']['X_scaler'],
    }, f)

# UPDATE: record training/inference cost and load in artifacts/runtime.csv.
training_runtime = {
    'model': 'Deterministic-ANN',
    'fit_seconds': fit_seconds,
    'epochs_run': epochs_run,
    'epochs_budget': EPOCHS,
    'n_train': int(len(X_train)),
    'train_samples_per_s': float(len(X_train) * epochs_run / fit_seconds) if fit_seconds > 0 else np.nan,
    'infer_seconds': infer_seconds,
    'infer_samples': int(infer_samples),
    'infer_samples_per_s': float(infer_samples / infer_seconds) if infer_seconds > 0 else np.nan,
    'single_row_latency_ms_median': latency_ms_median,
    'model_param_count': int(sum(p.numel() for p in model.parameters())),
    'model_file_bytes': int((trained_model_dir / 'trained_model.pt').stat().st_size),
    'peak_rss_mb': float(_peak_rss_mb()),
    'peak_vram_mb': float(_peak_vram_mb()),
    'device': str(device),
    'seed': EXTERNAL_SEED,
    'target_transform': 'log1p',
}
pd.DataFrame([training_runtime]).to_csv(artifacts_dir / 'runtime.csv', index=False)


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
    'model': 'Deterministic-ANN',
    'target_transform': 'log1p',
    'metric_units': 'minutes (expm1, clipped at 0)',
    'acc30_definition': 'mean(|y_pred - y_true| < 30 minutes)',
    'splits': {row['split']: row for row in metrics_df.to_dict(orient='records')},
    'baselines': baselines_df.to_dict(orient='records'),
    'runtime': runtime_df.to_dict(orient='records')[0],
    'notes': {
        'outer_val': 'outer validate split; also monitored by EarlyStopping in the refit (optimistic)',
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

