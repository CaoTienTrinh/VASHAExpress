#!/usr/bin/env python
# coding: utf-8

# # Initial Preparation

# In[1]:


from pytorch_lightning.callbacks import EarlyStopping, ModelCheckpoint
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from torch.utils.data import Dataset, DataLoader
from sklearn.metrics import  (
    mean_absolute_percentage_error,
    root_mean_squared_error,
    mean_absolute_error,
    r2_score
)
import pytorch_lightning as pl
from pathlib import Path
import torch.nn as nn
import pandas as pd
import numpy as np
import logging
import optuna
import pickle
import torch
import json
import re
import time

import warnings
warnings.filterwarnings("ignore", category=UserWarning)


# In[2]:


current_dir = Path.cwd()
data_path = current_dir.parent / "data" / "processed" / "beam_processed.pkl"

with open(data_path, 'rb') as file:
    splits = pickle.load(file)

cuda_available = torch.cuda.is_available()
device = torch.device("cuda" if cuda_available else "cpu")
print(f"Device: {device}")

seeds = [20260818, 20260819, 20260820, 20260821, 20260822]
MODEL_SEED = 1
SAMPLER_SEED = 20260818

pl.seed_everything(MODEL_SEED, workers=True)
torch.backends.cudnn.deterministic = True
torch.backends.cudnn.benchmark = False

logging.getLogger("lightning.pytorch").setLevel(logging.WARNING)
logging.getLogger("lightning_fabric").setLevel(logging.WARNING)

outer_fold_0 = splits[20260818]['full']['development'][1]
print(f"Fold 0 train features: {outer_fold_0['train_set']['feature'].shape}")
print(f"Fold 0 train labels:   {outer_fold_0['train_set']['label'].shape}\n")

inner_fold_0 = splits[20260818]['full']['development'][1][1]
print(f"Fold 0 train features: {inner_fold_0['train_set']['feature'].shape}")
print(f"Fold 0 train labels:   {inner_fold_0['train_set']['label'].shape}")


# # Model Definition

# ## Data class

# In[3]:


class BeamDataset(Dataset):
    def __init__(self, features, labels):
        self.X = torch.from_numpy(features.astype(np.float32))
        self.y = torch.from_numpy(labels.astype(np.float32)).view(-1, 1)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


# ## Model initialization

# In[4]:


class BaseMLP(pl.LightningModule):
    def __init__(self, input_dim, hidden_units, dropout, lr, weight_decay, s_v):
        super().__init__()
        self.save_hyperparameters()
        self.lr = lr
        self.weight_decay = weight_decay
        self.s_v = s_v

        layers = []
        in_dim = input_dim
        for units in hidden_units:
            layers += [nn.Linear(in_dim, units), nn.ReLU(), nn.Dropout(dropout)]
            in_dim = units
        layers += [nn.Linear(in_dim, 1)]
        self.network = nn.Sequential(*layers)

    def forward(self, x):
        return self.network(x)

    # Standardized stress MSE
    def _standardized_mse(self, y_hat, y):
        return ((y_hat - y) / self.s_v).pow(2).mean()

    def training_step(self, batch, batch_idx):
        X, y = batch
        loss = self._standardized_mse(self(X), y)
        self.log('train_loss', loss, on_epoch=True, prog_bar=False)
        return loss

    def validation_step(self, batch, batch_idx):
        X, y = batch
        loss = self._standardized_mse(self(X), y)
        self.log('val_loss', loss, on_epoch=True, prog_bar=False)
        return loss

    def configure_optimizers(self):
        return torch.optim.AdamW(self.parameters(), lr=self.lr, weight_decay=self.weight_decay)


# # Development Evaluation

# ## Helper functions

# In[5]:


def predict_force_kN(model, val_loader, device, bw, d):
    """Predict shear force (kN)."""
    model.to(device)
    model.eval()
    y_val_pred_list, y_val_true_list = [], []
    with torch.no_grad():
        for X, y in val_loader:
            pred = model(X.to(device)).cpu().numpy()
            y_val_pred_list.append(pred)
            y_val_true_list.append(y.numpy())
    vu_MPa_pred = np.concatenate(y_val_pred_list, axis=0)
    vu_MPa_true = np.concatenate(y_val_true_list, axis=0)

    vu_kN_pred = vu_MPa_pred.ravel() * bw * d / 1000.0
    vu_kN_true = vu_MPa_true.ravel() * bw * d / 1000.0
    return vu_MPa_pred, vu_MPa_true, vu_kN_pred, vu_kN_true

def carve_stopping(X, meta, test_size=0.10, seed=0):
    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    fit_idx, stop_idx = next(gss.split(np.arange(len(X)), groups=meta['study_id'].to_numpy()))
    return fit_idx, stop_idx

def study_macro(metric_fn, y_true, y_pred, study_ids):
    studies = np.unique(study_ids)
    return float(np.mean([metric_fn(y_true[study_ids == s], y_pred[study_ids == s]) for s in studies]))


# ## Modeling

# In[6]:


out_dir = current_dir.parent / 'output' / 'Development' / 'standalone_mlp'
out_dir.mkdir(parents=True, exist_ok=True)

out_dir_checkpoint = current_dir.parent / 'output' / 'Development' / 'standalone_mlp' / 'checkpoints'
out_dir_checkpoint.mkdir(parents=True, exist_ok=True)

outer_oof_records = []
# ARTIFACT UPDATE: collect compute-cost/time records per (seed, outer_fold)
runtime_records = []
PRIMARY_SEED = 20260818
best_J = float('inf')
locked = None

def base_trial(trial):
    return {
        'hidden_units': trial.suggest_categorical('hidden_units', [[16], [32], [64], [32, 16], [64, 32], [128, 64], [64, 32, 16], [128, 64, 32]]),
        'dropout': trial.suggest_float('dropout', 0.0, 0.30),
        'lr': trial.suggest_float('lr', 1e-4, 5e-3, log=True),
        'weight_decay': trial.suggest_float('weight_decay', 1e-7, 1e-3, log=True),
        'batch_size': trial.suggest_categorical('batch_size', [32, 64, 128]),
    }

for seed in seeds: 
    for outer_fold in range(1, 6):
        X_outer = splits[seed]['full']['development'][outer_fold]['train_set']['feature']
        y_outer = splits[seed]['full']['development'][outer_fold]['train_set']['label']
        outer_meta = splits[seed]['full']['development'][outer_fold]['train_set']['meta']

        X_outer_validate = splits[seed]['full']['development'][outer_fold]['validate_set']['feature']
        y_outer_validate = splits[seed]['full']['development'][outer_fold]['validate_set']['label']
        outer_validate_meta = splits[seed]['full']['development'][outer_fold]['validate_set']['meta']

        def objective(trial):
            params = base_trial(trial)
            fold_objectives = []
            fold_best_epochs = []
            for inner_fold in range(1, 6):
                X_inner = splits[seed]['full']['development'][outer_fold][inner_fold]['train_set']['feature']
                y_inner = splits[seed]['full']['development'][outer_fold][inner_fold]['train_set']['label']
                inner_meta = splits[seed]['full']['development'][outer_fold][inner_fold]['train_set']['meta']

                fit_idx, stop_idx = carve_stopping(X_inner, inner_meta, test_size=0.10, seed=seed)

                X_inner_train = X_inner.iloc[fit_idx].copy()
                y_inner_train = y_inner.iloc[fit_idx].copy()
                inner_train_meta = inner_meta.iloc[fit_idx].copy()

                X_inner_stop = X_inner.iloc[stop_idx].copy()
                y_inner_stop = y_inner.iloc[stop_idx].copy()

                X_inner_validate = splits[seed]['full']['development'][outer_fold][inner_fold]['validate_set']['feature']
                y_inner_validate = splits[seed]['full']['development'][outer_fold][inner_fold]['validate_set']['label']
                inner_validate_meta = splits[seed]['full']['development'][outer_fold][inner_fold]['validate_set']['meta']

                inner_s_v = float(np.std(y_inner_train.to_numpy()))
                inner_s_V = float(np.std(inner_train_meta["Vu_kN"].to_numpy()))

                inner_train_ds = BeamDataset(X_inner_train.to_numpy(), y_inner_train.to_numpy())
                inner_stop_ds = BeamDataset(X_inner_stop.to_numpy(), y_inner_stop.to_numpy())
                inner_val_ds = BeamDataset(X_inner_validate.to_numpy(), y_inner_validate.to_numpy())

                inner_train_dl = DataLoader(inner_train_ds, batch_size=params['batch_size'], shuffle=True, num_workers=0)
                inner_stop_dl = DataLoader(inner_stop_ds, batch_size=params['batch_size'], shuffle=False, num_workers=0)
                inner_val_dl = DataLoader(inner_val_ds, batch_size=params['batch_size'], shuffle=False, num_workers=0)

                model = BaseMLP(
                    input_dim=X_inner_train.shape[1], hidden_units=params['hidden_units'],
                    dropout=params['dropout'], lr=params['lr'], weight_decay=params['weight_decay'],
                    s_v=inner_s_v,
                )

                inner_es = EarlyStopping(monitor='val_loss', patience=60, mode='min', min_delta=1e-5)
                inner_ckpt = ModelCheckpoint(
                    dirpath=out_dir_checkpoint,
                    monitor='val_loss',
                    save_top_k=1,
                    save_last=False,
                    filename='best-{epoch:03d}',
                )

                trainer = pl.Trainer(
                    max_epochs=750, enable_progress_bar=False,
                    logger=False, enable_checkpointing=True,
                    accelerator='gpu' if cuda_available else 'cpu',
                    devices=1, enable_model_summary=False,
                    gradient_clip_val=5.0,
                    callbacks=[inner_es, inner_ckpt]
                )
                trainer.fit(model, inner_train_dl, inner_stop_dl)

                best_epoch = int(re.search(r'epoch=(\d+)', inner_ckpt.best_model_path).group(1)) + 1
                fold_best_epochs.append(best_epoch)
                best_model = BaseMLP.load_from_checkpoint(inner_ckpt.best_model_path)

                inner_vu_MPa_pred, inner_vu_MPa_true, inner_vu_kN_pred, inner_vu_kN_true = predict_force_kN(
                    best_model, inner_val_dl, device,
                    inner_validate_meta['bw'].to_numpy(),
                    inner_validate_meta['d'].to_numpy()
                )

                inner_rmse_v = root_mean_squared_error(inner_vu_MPa_true, inner_vu_MPa_pred)
                inner_rmse_V = root_mean_squared_error(inner_vu_kN_true, inner_vu_kN_pred)

                J = np.sqrt(0.5 * (inner_rmse_v / inner_s_v)**2 + 0.5 * (inner_rmse_V / inner_s_V)**2)

                fold_objectives.append(J)

            trial.set_user_attr('best_epochs', fold_best_epochs)
            return float(np.mean(fold_objectives))

        study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=SAMPLER_SEED))
        # ARTIFACT UPDATE: time the Optuna tuning + save per-trial artifacts (duration/state/params)
        t0 = time.perf_counter()
        study.optimize(objective, n_trials=30, show_progress_bar=False)
        tune_seconds = time.perf_counter() - t0
        trials_df = study.trials_dataframe()
        trials_df.insert(0, 'seed', seed)
        trials_df.insert(1, 'outer_fold', outer_fold)
        trials_df.to_csv(out_dir / f'optuna_trials_seed{seed}_fold{outer_fold}.csv', index=False)
        best_params = study.best_params
        best_epochs = study.best_trial.user_attrs['best_epochs']
        fixed_epochs = int(np.max(best_epochs))

        if seed == PRIMARY_SEED and study.best_value < best_J:
            best_J = study.best_value
            locked = {
                'hyperparameters': best_params,
                'fixed_epochs': fixed_epochs,
                'outer_fold': outer_fold,
            }

        s_v = float(np.std(y_outer.to_numpy()))

        outer_train_ds = BeamDataset(X_outer.to_numpy(), y_outer.to_numpy())
        outer_val_ds = BeamDataset(X_outer_validate.to_numpy(), y_outer_validate.to_numpy())

        outer_train_dl = DataLoader(outer_train_ds, batch_size=best_params['batch_size'], shuffle=True, num_workers=0)
        outer_val_dl = DataLoader(outer_val_ds, batch_size=best_params['batch_size'], shuffle=False, num_workers=0)

        model = BaseMLP(
            input_dim=X_outer.shape[1], hidden_units=best_params['hidden_units'],
            dropout=best_params['dropout'], lr=best_params['lr'], weight_decay=best_params['weight_decay'],
            s_v=s_v,
        )

        trainer = pl.Trainer(
            max_epochs=fixed_epochs, enable_progress_bar=False,
            logger=False, enable_checkpointing=False,
            accelerator='gpu' if cuda_available else 'cpu',
            devices=1, enable_model_summary=False,
            gradient_clip_val=5.0,
        )
        # ARTIFACT UPDATE: time the outer refit + record epochs actually run
        t0 = time.perf_counter()
        trainer.fit(model, outer_train_dl)
        outer_fit_seconds = time.perf_counter() - t0
        outer_epochs = trainer.current_epoch + 1

        runtime_records.append({
            'seed': seed,
            'outer_fold': outer_fold,
            'tune_seconds': tune_seconds,
            'n_trials': len(study.trials),
            'fixed_epochs': fixed_epochs,
            'outer_fit_seconds': outer_fit_seconds,
            'outer_epochs': outer_epochs,
        })

        # Save outer model state_dict
        dev_models_dir = current_dir.parent / 'output' / 'Development' / 'standalone_mlp' / 'models'
        dev_models_dir.mkdir(parents=True, exist_ok=True)
        torch.save(model.state_dict(), dev_models_dir / f'model_seed{seed}_fold{outer_fold}.pt')

        outer_vu_MPa_pred, outer_vu_MPa_true, outer_vu_kN_pred, outer_vu_kN_true = predict_force_kN(
            model, outer_val_dl, device,
            outer_validate_meta['bw'].to_numpy(),
            outer_validate_meta['d'].to_numpy()
        )

        rec = pd.DataFrame({
            'org_idx': outer_validate_meta.index.to_list(),
            'study_id': outer_validate_meta['study_id'].to_list(),
            'shuffle_seed': seed,
            'csa_kN': outer_validate_meta['csa_kN'].to_list(),
            'csa_MPa': outer_validate_meta['csa_MPa'].to_list(),
            'd': outer_validate_meta['d'].to_list(),
            'bw': outer_validate_meta['bw'].to_list(),
            'vu_measured_kN': outer_validate_meta['Vu_kN'].to_list(),
            'ml_oof_kN': outer_vu_kN_pred.tolist(),
            'vu_measured_MPa': outer_vu_MPa_true.ravel().tolist(),
            'ml_oof_MPa': outer_vu_MPa_pred.ravel().tolist()
        })
        outer_oof_records.append(rec)

outer_oof_df = pd.concat(outer_oof_records, ignore_index=True)
outer_oof_df.to_csv(out_dir / 'outer_oof.csv', index=False)

# ARTIFACT UPDATE: save development compute-cost/time summary
runtime_df = pd.DataFrame(runtime_records)
runtime_df.to_csv(out_dir / 'runtime.csv', index=False)

with open(out_dir / 'locked_config.json', 'w') as f:
    json.dump(locked, f, indent=2)


# In[7]:


dev_summary = []
for seed, cs in outer_oof_df.groupby('shuffle_seed'):
    y_true_kN = cs['vu_measured_kN'].to_numpy()
    y_true_MPa = cs['vu_measured_MPa'].to_numpy()
    csa_kN = cs['csa_kN'].to_numpy()
    csa_MPa = cs['csa_MPa'].to_numpy()
    ml_kN = cs['ml_oof_kN'].to_numpy()
    ml_MPa = cs['ml_oof_MPa'].to_numpy()
    study_ids = cs['study_id'].to_numpy()

    dev_summary.append({
        'shuffle_seed': seed,
        # pooled
        'csa_rmse_kN': root_mean_squared_error(y_true_kN, csa_kN),
        'csa_mae_kN': mean_absolute_error(y_true_kN, csa_kN),
        'csa_bias_kN': float(np.mean(csa_kN - y_true_kN)),
        'csa_r2_kN': r2_score(y_true_kN, csa_kN),
        'ml_rmse_kN': root_mean_squared_error(y_true_kN, ml_kN),
        'ml_mae_kN': mean_absolute_error(y_true_kN, ml_kN),
        'ml_bias_kN': float(np.mean(ml_kN - y_true_kN)),
        'ml_r2_kN': r2_score(y_true_kN, ml_kN),
        'csa_rmse_MPa': root_mean_squared_error(y_true_MPa, csa_MPa),
        'csa_mae_MPa': mean_absolute_error(y_true_MPa, csa_MPa),
        'csa_bias_MPa': float(np.mean(csa_MPa - y_true_MPa)),
        'csa_r2_MPa': r2_score(y_true_MPa, csa_MPa),
        'ml_rmse_MPa': root_mean_squared_error(y_true_MPa, ml_MPa),
        'ml_mae_MPa': mean_absolute_error(y_true_MPa, ml_MPa),
        'ml_bias_MPa': float(np.mean(ml_MPa - y_true_MPa)),
        'ml_r2_MPa': r2_score(y_true_MPa, ml_MPa),
        # study-macro
        'csa_macro_rmse_kN': study_macro(root_mean_squared_error, y_true_kN, csa_kN, study_ids),
        'csa_macro_mae_kN': study_macro(mean_absolute_error, y_true_kN, csa_kN, study_ids),
        'ml_macro_rmse_kN': study_macro(root_mean_squared_error, y_true_kN, ml_kN, study_ids),
        'ml_macro_mae_kN': study_macro(mean_absolute_error, y_true_kN, ml_kN, study_ids),
        'csa_macro_rmse_MPa': study_macro(root_mean_squared_error, y_true_MPa, csa_MPa, study_ids),
        'csa_macro_mae_MPa': study_macro(mean_absolute_error, y_true_MPa, csa_MPa, study_ids),
        'ml_macro_rmse_MPa': study_macro(root_mean_squared_error, y_true_MPa, ml_MPa, study_ids),
        'ml_macro_mae_MPa': study_macro(mean_absolute_error, y_true_MPa, ml_MPa, study_ids),
    })
dev_summary_df = pd.DataFrame(dev_summary)
dev_summary_df.to_csv(out_dir / 'dev_summary.csv', index=False)

print("\n=== Development outer-OOF (mean ± SD across shuffle seeds) ===")
metric_cols = [
    'csa_rmse_kN', 'csa_mae_kN', 'csa_bias_kN', 'csa_r2_kN',
    'ml_rmse_kN', 'ml_mae_kN', 'ml_bias_kN', 'ml_r2_kN',
    'csa_rmse_MPa', 'csa_mae_MPa', 'csa_bias_MPa', 'csa_r2_MPa',
    'ml_rmse_MPa', 'ml_mae_MPa', 'ml_bias_MPa', 'ml_r2_MPa',
    'csa_macro_rmse_kN', 'csa_macro_mae_kN', 'ml_macro_rmse_kN', 'ml_macro_mae_kN',
    'csa_macro_rmse_MPa', 'csa_macro_mae_MPa', 'ml_macro_rmse_MPa', 'ml_macro_mae_MPa',
]
for col in metric_cols:
    print(f"{col}: {dev_summary_df[col].mean():.4f} ± {dev_summary_df[col].std():.4f}")


# # External Evaluation

# In[8]:


ext_out_dir = current_dir.parent / 'output' / 'External' / 'standalone_mlp'
ext_out_dir.mkdir(parents=True, exist_ok=True)

ext_dir_checkpoint = current_dir.parent / 'output' / 'External' / 'standalone_mlp' / 'checkpoints'
ext_dir_checkpoint.mkdir(parents=True, exist_ok=True)

def base_trial(trial):
    return {
        'hidden_units': trial.suggest_categorical('hidden_units', [[16], [32], [64], [32, 16], [64, 32], [128, 64], [64, 32, 16], [128, 64, 32]]),
        'dropout': trial.suggest_float('dropout', 0.0, 0.30),
        'lr': trial.suggest_float('lr', 1e-4, 5e-3, log=True),
        'weight_decay': trial.suggest_float('weight_decay', 1e-7, 1e-3, log=True),
        'batch_size': trial.suggest_categorical('batch_size', [32, 64, 128]),
    }

def objective(trial):
    seeds = [20260818, 20260819, 20260820, 20260821, 20260822]
    all_fold_epochs = []
    seed_objectives = []
    params = base_trial(trial)
    for seed in seeds:
        fold_objectives = []
        fold_best_epochs = []
        for fold in range(1, 6):
            X = splits[seed]['full']['development'][fold]['train_set']['feature']
            y = splits[seed]['full']['development'][fold]['train_set']['label']
            meta = splits[seed]['full']['development'][fold]['train_set']['meta']

            fit_idx, stop_idx = carve_stopping(X, meta, test_size=0.10, seed=seed)
            X_train = X.iloc[fit_idx].copy()
            y_train = y.iloc[fit_idx].copy()
            train_meta = meta.iloc[fit_idx].copy()

            X_stop = X.iloc[stop_idx].copy()
            y_stop = y.iloc[stop_idx].copy()

            X_val= splits[seed]['full']['development'][fold]['validate_set']['feature']
            y_val = splits[seed]['full']['development'][fold]['validate_set']['label']
            val_meta = splits[seed]['full']['development'][fold]['validate_set']['meta']

            s_v = float(np.std(y_train.to_numpy()))
            s_V = float(np.std(train_meta["Vu_kN"].to_numpy()))

            train_ds = BeamDataset(X_train.to_numpy(), y_train.to_numpy())
            stop_ds = BeamDataset(X_stop.to_numpy(), y_stop.to_numpy())
            val_ds = BeamDataset(X_val.to_numpy(), y_val.to_numpy())

            train_dl = DataLoader(train_ds, batch_size=params['batch_size'], shuffle=True, num_workers=0)
            stop_dl = DataLoader(stop_ds, batch_size=params['batch_size'], shuffle=False, num_workers=0)
            val_dl = DataLoader(val_ds, batch_size=params['batch_size'], shuffle=False, num_workers=0)

            model = BaseMLP(
                input_dim=X_train.shape[1], hidden_units=params['hidden_units'],
                dropout=params['dropout'], lr=params['lr'], weight_decay=params['weight_decay'],
                s_v=s_v,
            )

            es = EarlyStopping(monitor='val_loss', patience=60, mode='min', min_delta=1e-5)
            ckpt = ModelCheckpoint(
                dirpath=ext_dir_checkpoint,
                monitor='val_loss',
                save_top_k=1,
                save_last=False,
                filename=f'trial{trial.number}_seed{seed}_fold{fold}_best-{{epoch:03d}}',
            )

            trainer = pl.Trainer(
                max_epochs=750, enable_progress_bar=False,
                logger=False, enable_checkpointing=True,
                accelerator='gpu' if cuda_available else 'cpu',
                devices=1, enable_model_summary=False,
                gradient_clip_val=5.0,
                callbacks=[es, ckpt]
            )
            trainer.fit(model, train_dl, stop_dl)

            best_epoch = int(re.search(r'epoch[=_-]?(\d+)', ckpt.best_model_path).group(1)) + 1
            best_model = BaseMLP.load_from_checkpoint(ckpt.best_model_path, weights_only=False)

            vu_MPa_pred, vu_MPa_true, vu_kN_pred, vu_kN_true = predict_force_kN(
                best_model, val_dl, device,
                val_meta['bw'].to_numpy(),
                val_meta['d'].to_numpy()
            )

            rmse_v = root_mean_squared_error(vu_MPa_true, vu_MPa_pred)
            rmse_V = root_mean_squared_error(vu_kN_true, vu_kN_pred)

            J = np.sqrt(0.5 * (rmse_v / s_v)**2 + 0.5 * (rmse_V / s_V)**2)

            fold_objectives.append(J)
            fold_best_epochs.append(best_epoch)

        seed_objectives.append(float(np.mean(fold_objectives)))
        all_fold_epochs.extend(fold_best_epochs)

    global_mean_epochs = np.mean(all_fold_epochs)
    trial.set_user_attr('best_epochs', global_mean_epochs)
    trial.set_user_attr('all_epochs', all_fold_epochs)
    return np.mean(seed_objectives)

study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=42))
# ARTIFACT UPDATE: time the Optuna tuning + save per-trial artifacts (duration/state/params)
t0 = time.perf_counter()
study.optimize(objective, n_trials=30, show_progress_bar=False)
tune_seconds = time.perf_counter() - t0
study.trials_dataframe().to_csv(ext_out_dir / 'optuna_trials.csv', index=False)
best_params = study.best_params
fixed_epoch = max(study.best_trial.user_attrs['all_epochs'])

best_params['all_epochs'] = study.best_trial.user_attrs['all_epochs']
best_params['best_epoch'] = fixed_epoch


# In[9]:


with open(ext_out_dir / 'ext_hyperparameters.json', 'w') as f1:
    json.dump(best_params, f1, indent=2)


# In[10]:


with open(ext_out_dir / 'ext_hyperparameters.json', 'r') as f2:
    best_params = json.load(f2)

scaling_columns = ['bw', 'b/bw', 'd', 'a/d', 'pw', 'fc', 'ag', 'fy']

ext_results = []
# ARTIFACT UPDATE: collect external refit compute-cost/time records per seed
ext_runtime_records = []
for seed in seeds:
    X_dev_raw = splits[seed]['full']['development_raw']['feature']
    y_dev = splits[seed]['full']['development_raw']['label']

    X_ext_raw = splits[seed]['full']['external_raw']['feature']
    y_ext = splits[seed]['full']['external_raw']['label']
    meta_ext = splits[seed]['full']['external_raw']['meta']

    # Fit scaler + OHE on the full development set, then transform external
    scaler = StandardScaler()
    scaler.fit(X_dev_raw[scaling_columns])
    ohe = OneHotEncoder(sparse_output=False, handle_unknown='ignore')
    ohe.fit(X_dev_raw[['load_type']])

    X_dev = np.hstack([scaler.transform(X_dev_raw[scaling_columns]), ohe.transform(X_dev_raw[['load_type']])])
    X_ext = np.hstack([scaler.transform(X_ext_raw[scaling_columns]), ohe.transform(X_ext_raw[['load_type']])])

    s_v = float(np.std(y_dev.to_numpy()))

    dev_ds = BeamDataset(X_dev, y_dev.to_numpy())
    ext_ds = BeamDataset(X_ext, y_ext.to_numpy())

    dev_dl = DataLoader(dev_ds, batch_size=best_params['batch_size'], shuffle=True, num_workers=0)
    ext_dl = DataLoader(ext_ds, batch_size=best_params['batch_size'], shuffle=False, num_workers=0)

    model = BaseMLP(
        input_dim=X_dev.shape[1], hidden_units=best_params['hidden_units'],
        dropout=best_params['dropout'], lr=best_params['lr'],
        weight_decay=best_params['weight_decay'],
        s_v=s_v,
    )

    # Refit on the full development partition for the locked epoch
    pl.seed_everything(seed, workers=True)
    trainer = pl.Trainer(
        max_epochs=best_params['best_epoch'], enable_progress_bar=False,
        logger=False, enable_checkpointing=False,
        accelerator='gpu' if cuda_available else 'cpu',
        devices=1, enable_model_summary=False,
        gradient_clip_val=5.0,
    )
    # ARTIFACT UPDATE: time the refit + record epochs actually run
    t0 = time.perf_counter()
    trainer.fit(model, dev_dl)
    refit_seconds = time.perf_counter() - t0
    refit_epochs = trainer.current_epoch + 1

    ext_runtime_records.append({
        'seed': seed,
        'tune_seconds': tune_seconds,
        'refit_seconds': refit_seconds,
        'refit_epochs': refit_epochs,
    })

    # Predict external once with the locked pipeline
    ext_vu_MPa_pred, ext_vu_MPa_true, ext_vu_kN_pred, ext_vu_kN_true = predict_force_kN(
        model, ext_dl, device,
        meta_ext['bw'].to_numpy(),
        meta_ext['d'].to_numpy()
    )

    ext_rec = pd.DataFrame({
        'org_idx': meta_ext.index.to_list(),
        'seed': seed,
        'study_id': meta_ext['study_id'].to_list(),
        'csa_kN': meta_ext['csa_kN'].to_list(),
        'csa_MPa': meta_ext['csa_MPa'].to_list(),
        'd': meta_ext['d'].to_list(),
        'bw': meta_ext['bw'].to_list(),
        'vu_measured_kN': meta_ext['Vu_kN'].to_list(),
        'ml_oof_kN': ext_vu_kN_pred.tolist(),
        'vu_measured_MPa': ext_vu_MPa_true.ravel().tolist(),
        'ml_oof_MPa': ext_vu_MPa_pred.ravel().tolist()
    })
    ext_results.append(ext_rec)

    torch.save(model.state_dict(), ext_out_dir / f'model_seed_{seed}.pt')

    with open(ext_out_dir / f'preprocessors_seed_{seed}.pkl', 'wb') as f:
        pickle.dump({'scaler': scaler, 'ohe': ohe}, f)

ext_results_fin = pd.concat(ext_results)
ext_results_fin.to_csv(ext_out_dir / 'ext_predictions.csv', index=False)

# ARTIFACT UPDATE: save external compute-cost/time summary
ext_runtime_df = pd.DataFrame(ext_runtime_records)
ext_runtime_df.to_csv(ext_out_dir / 'runtime.csv', index=False)


# In[11]:


ext_summary = []
for seed, cs in ext_results_fin.groupby('seed'):
    y_true_kN = cs['vu_measured_kN'].to_numpy()
    y_true_MPa = cs['vu_measured_MPa'].to_numpy()
    csa_kN = cs['csa_kN'].to_numpy()
    csa_MPa = cs['csa_MPa'].to_numpy()
    ml_kN = cs['ml_oof_kN'].to_numpy()
    ml_MPa = cs['ml_oof_MPa'].to_numpy()
    study_ids = cs['study_id'].to_numpy()

    ext_summary.append({
        'shuffle_seed': seed,
        # pooled
        'csa_rmse_kN': root_mean_squared_error(y_true_kN, csa_kN),
        'csa_mae_kN': mean_absolute_error(y_true_kN, csa_kN),
        'csa_bias_kN': float(np.mean(csa_kN - y_true_kN)),
        'csa_r2_kN': r2_score(y_true_kN, csa_kN),
        'ml_rmse_kN': root_mean_squared_error(y_true_kN, ml_kN),
        'ml_mae_kN': mean_absolute_error(y_true_kN, ml_kN),
        'ml_bias_kN': float(np.mean(ml_kN - y_true_kN)),
        'ml_r2_kN': r2_score(y_true_kN, ml_kN),
        'csa_rmse_MPa': root_mean_squared_error(y_true_MPa, csa_MPa),
        'csa_mae_MPa': mean_absolute_error(y_true_MPa, csa_MPa),
        'csa_bias_MPa': float(np.mean(csa_MPa - y_true_MPa)),
        'csa_r2_MPa': r2_score(y_true_MPa, csa_MPa),
        'ml_rmse_MPa': root_mean_squared_error(y_true_MPa, ml_MPa),
        'ml_mae_MPa': mean_absolute_error(y_true_MPa, ml_MPa),
        'ml_bias_MPa': float(np.mean(ml_MPa - y_true_MPa)),
        'ml_r2_MPa': r2_score(y_true_MPa, ml_MPa),
        # study-macro
        'csa_macro_rmse_kN': study_macro(root_mean_squared_error, y_true_kN, csa_kN, study_ids),
        'csa_macro_mae_kN': study_macro(mean_absolute_error, y_true_kN, csa_kN, study_ids),
        'ml_macro_rmse_kN': study_macro(root_mean_squared_error, y_true_kN, ml_kN, study_ids),
        'ml_macro_mae_kN': study_macro(mean_absolute_error, y_true_kN, ml_kN, study_ids),
        'csa_macro_rmse_MPa': study_macro(root_mean_squared_error, y_true_MPa, csa_MPa, study_ids),
        'csa_macro_mae_MPa': study_macro(mean_absolute_error, y_true_MPa, csa_MPa, study_ids),
        'ml_macro_rmse_MPa': study_macro(root_mean_squared_error, y_true_MPa, ml_MPa, study_ids),
        'ml_macro_mae_MPa': study_macro(mean_absolute_error, y_true_MPa, ml_MPa, study_ids),
    })
ext_summary_df = pd.DataFrame(ext_summary)
ext_summary_df.to_csv(ext_out_dir / 'ext_summary.csv', index=False)

print("\n=== External Results (mean ± SD across shuffle seeds) ===")
metric_cols = [
    'csa_rmse_kN', 'csa_mae_kN', 'csa_bias_kN', 'csa_r2_kN',
    'ml_rmse_kN', 'ml_mae_kN', 'ml_bias_kN', 'ml_r2_kN',
    'csa_rmse_MPa', 'csa_mae_MPa', 'csa_bias_MPa', 'csa_r2_MPa',
    'ml_rmse_MPa', 'ml_mae_MPa', 'ml_bias_MPa', 'ml_r2_MPa',
    'csa_macro_rmse_kN', 'csa_macro_mae_kN', 'ml_macro_rmse_kN', 'ml_macro_mae_kN',
    'csa_macro_rmse_MPa', 'csa_macro_mae_MPa', 'ml_macro_rmse_MPa', 'ml_macro_mae_MPa',
]
for col in metric_cols:
    print(f"{col}: {ext_summary_df[col].mean():.4f} ± {ext_summary_df[col].std():.4f}")

