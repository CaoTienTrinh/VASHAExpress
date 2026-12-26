#!/usr/bin/env python
# coding: utf-8

# # Initial Preparation

# ## Libraries

# In[11]:


from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import OneHotEncoder
from sklearn.metrics import (
    mean_absolute_percentage_error,
    root_mean_squared_error,    
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)
from sklearn.model_selection import (
    GroupKFold,
)
from pathlib import Path
import lightgbm as lgb
import catboost as cb
import xgboost as xgb
import pandas as pd
import numpy as np
import threading
import pynvml
import psutil
import joblib
import optuna
import random
import torch
import time
import json 
import os

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(device)

os.environ["TABPFN_TOKEN"] = "tabpfn_sk_u1buwgdJHXBsviIjEalXQEX9-sQfSJWGGk5jZeSfM2A"
from tabpfn import TabPFNRegressor


# ## Data Preparation

# In[8]:


current_dir = Path.cwd()
data_path = current_dir.parent / "data" / "raw" / "beam_data_final.xlsx"

main_df = pd.read_excel(data_path, decimal=",", thousands=None)
main_df["Ref "] = main_df["Ref "].ffill()


# In[5]:


n_outer = 5
n_inner = 5
shuffle_seeds = [28, 17, 8, 46, 72]
n_trials = 100

# Column renaming
beam_df = main_df[["Ref ", "Year", "bw (mm)", "b (mm)", "d (mm)", "Load type", "a/d",
                   "ρw (%)", "fc' (MPa)", "ag (mm)", "fy (MPa)", "Vu (kN)",
                   "Vc (kN) (CSA)"]].copy()
beam_df.columns = ['study_id', 'year', 'bw', 'b', 'd', 'load_type', 'a/d', 'pw',
                   'fc', 'ag', 'fy', 'Vu_kN', 'csa_kN']

# Target: nominal shear stress (MPa)
beam_df['vu_MPa'] = 1000 * beam_df['Vu_kN'] / (beam_df['bw'] * beam_df['d'])

# Raw geometry + force arrays for stress<->force conversion
bw_mm = beam_df['bw'].to_numpy()
d_mm = beam_df['d'].to_numpy()
Vu_kN = beam_df['Vu_kN'].to_numpy()
csa_kN = beam_df['csa_kN'].to_numpy() 
groups = beam_df['study_id'].to_numpy()

# Temporal split: 23 newest studies by year -> External (locked)
study_year = beam_df.groupby('study_id')['year'].first()
study_order = study_year.sort_values(ascending=False, kind='stable').index
external_studies = set(study_order[:24])
develop_studies = set(study_order[24:])

develop_mask = beam_df['study_id'].isin(develop_studies).to_numpy()
external_mask = ~develop_mask
develop_idx = np.where(develop_mask)[0]
external_idx = np.where(external_mask)[0]

print(f"Development: {len(develop_idx)} specimens / {len(develop_studies)} studies")
print(f"External:    {len(external_idx)} specimens / {len(external_studies)} studies")

# Feature matrix: log1p numerical + one-hot load type (fit on Dev only)
numerical_columns = ['bw', 'b', 'd', 'a/d', 'pw', 'fc', 'ag', 'fy']
num_features_log = np.log1p(beam_df[numerical_columns].to_numpy())

ohe = OneHotEncoder(sparse_output=False, handle_unknown='ignore')
ohe.fit(beam_df.iloc[develop_idx][['load_type']])
load_type_oh = ohe.transform(beam_df[['load_type']])

X_features = np.hstack([num_features_log, load_type_oh])

# Training target: log1p(stress MPa)
y_log = np.log1p(beam_df['vu_MPa'].to_numpy())


# ## Functions

# In[6]:


def predict_force_kN(model, X_log, bw, d):
    """Predict shear force (kN) from log1p-transformed features."""
    vu_MPa = np.expm1(model.predict(X_log))
    return vu_MPa * bw * d / 1000.0

def grid_search_lambda(v_csa, v_ml, v_true):
    """Find λ minimizing MSE of λ·CSA + (1−λ)·ML against measured force."""
    lambdas = np.arange(0, 1.001, 0.001)
    best_lam, best_mse = 0.0, np.inf
    for lam in lambdas:
        v_hyb = lam * v_csa + (1 - lam) * v_ml
        mse = np.mean((v_hyb - v_true) ** 2)
        if mse < best_mse:
            best_mse, best_lam = mse, lam
    return best_lam

def fit_lgbm(params, X_tr, y_tr, X_va=None, y_va=None, seed=42, early_stop=True):
    model = lgb.LGBMRegressor(**params, random_state=seed)
    if early_stop and X_va is not None:
        model.fit(X_tr, y_tr, eval_set=[(X_va, y_va)], callbacks=[lgb.early_stopping(10)])
    else:
        model.fit(X_tr, y_tr)
    return model

def fit_catboost(params, X_tr, y_tr, X_va=None, y_va=None, seed=42, early_stop=True):
    model = cb.CatBoostRegressor(**params, random_seed=seed)
    if early_stop and X_va is not None:
        model.fit(X_tr, y_tr, eval_set=(X_va, y_va), early_stopping_rounds=10, verbose=False)
    else:
        model.fit(X_tr, y_tr, verbose=False)
    return model

def fit_rf(params, X_tr, y_tr, seed=42):
    model = RandomForestRegressor(**params, random_state=seed, n_jobs=-1)
    model.fit(X_tr, y_tr)
    return model

def fit_hgbr(params, X_tr, y_tr, seed=42, early_stop=False):
    model = HistGradientBoostingRegressor(
        **params,
        random_state=seed,
        early_stopping=early_stop,
    )
    model.fit(X_tr, y_tr)
    return model

def fit_tabpfn(X_tr, y_tr):
    model = TabPFNRegressor(**tabpfn_config)
    model.fit(X_tr, y_tr)
    return model


# # XGBoost

# ## Development

# In[6]:


outer_oof_records = []

def xgb_params(trial):
    return {
        'device': 'cuda',
        'tree_method': 'hist',
        'objective': 'reg:pseudohubererror',
        'n_estimators': trial.suggest_int('n_estimators', 100, 1500),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.4),
        'max_depth': trial.suggest_int('max_depth', 1, 10),
        'subsample': trial.suggest_float('subsample', 0.1, 1.0),
        'colsample_bytree': trial.suggest_float('colsample_bytree', 0.1, 1.0),
        'huber_slope': trial.suggest_float('huber_slope', 0.1, 1.5),
        'min_child_weight': trial.suggest_int('min_child_weight', 1, 15),
        'reg_alpha': trial.suggest_float('reg_alpha', 1e-8, 10.0, log=True),
        'reg_lambda': trial.suggest_float('reg_lambda', 1e-8, 10.0, log=True),
    }


for shuffle_seed in shuffle_seeds:
    outer_gkf = GroupKFold(n_splits=n_outer, shuffle=True, random_state=shuffle_seed)

    # Per-specimen outer-OOF for this shuffle seed
    outer_oof_kN = np.full(len(develop_idx), np.nan)
    outer_hyb_kN = np.full(len(develop_idx), np.nan)
    outer_lambda = np.full(len(develop_idx), np.nan)

    for outer_fold, (otr_pos, oval_pos) in enumerate(outer_gkf.split(X_features[develop_idx], groups=groups[develop_idx])):
        # otr_pos / oval_pos are positional indices into develop_idx
        otr_idx = develop_idx[otr_pos]
        oval_idx = develop_idx[oval_pos]

        # --- Optuna: 5 inner grouped folds on outer-training ---
        inner_gkf = GroupKFold(n_splits=n_inner, shuffle=True, random_state=shuffle_seed)
        inner_splits = list(inner_gkf.split(X_features[otr_idx], groups=groups[otr_idx]))

        def objective(trial):
            params = xgb_params(trial)
            fold_rmses = []
            for itr_pos, ival_pos in inner_splits:
                # UPDATE: fit on full inner-training fold (early stopping removed)
                model = xgb.XGBRegressor(**params, random_state=shuffle_seed)
                model.fit(X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos])
                pred_kN = predict_force_kN(
                    model, X_features[otr_idx][ival_pos], 
                    bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos]
                )
                if not np.isfinite(pred_kN).all():
                    raise optuna.TrialPruned("Non-finite prediction")
                fold_rmses.append(root_mean_squared_error(Vu_kN[otr_idx][ival_pos], pred_kN))
            return float(np.mean(fold_rmses))

        study = optuna.create_study(direction='minimize', study_name="XGBoost Inner Optimization", sampler=optuna.samplers.TPESampler(seed=shuffle_seed))
        study.optimize(objective, n_trials=n_trials, show_progress_bar=False)
        best_params = study.best_params
        best_params['device'] = 'cuda'
        best_params['tree_method'] = 'hist'
        best_params['objective'] = 'reg:pseudohubererror'

        # --- Inner-OOF on outer-training (for λ) ---
        inner_oof_kN = np.full(len(otr_idx), np.nan)
        for itr_pos, ival_pos in inner_splits:
            # UPDATE: fit on full inner-training fold (early stopping removed)
            model = xgb.XGBRegressor(**best_params, random_state=shuffle_seed)
            model.fit(X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos])
            inner_oof_kN[ival_pos] = predict_force_kN(
                model, X_features[otr_idx][ival_pos], 
                bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos]
            )
        # --- Stage-1 λ: grid search on inner-OOF common-support (outer-training) ---
        cs_mask = ~np.isnan(csa_kN[otr_idx])
        lam = grid_search_lambda(csa_kN[otr_idx][cs_mask], inner_oof_kN[cs_mask], Vu_kN[otr_idx][cs_mask])

        # --- Fit on full outer-training, predict outer-validation ---
        # UPDATE: fit on full outer-training (early stopping removed)
        model = xgb.XGBRegressor(**best_params, random_state=shuffle_seed)
        model.fit(X_features[otr_idx], y_log[otr_idx])
        outer_oof_kN[oval_pos] = predict_force_kN(model, X_features[oval_idx], bw_mm[oval_idx], d_mm[oval_idx])
        outer_lambda[oval_pos] = lam

    # --- Stage-1 hybrid applied to outer-validation ---
    cs_all = ~np.isnan(csa_kN[develop_idx])
    outer_hyb_kN = np.where(cs_all, outer_lambda * csa_kN[develop_idx] + (1 - outer_lambda) * outer_oof_kN, np.nan)

    rec = pd.DataFrame({
        'orig_idx': develop_idx,
        'study_id': groups[develop_idx],
        'shuffle_seed': shuffle_seed,
        'vu_measured_kN': Vu_kN[develop_idx],
        'csa_kN': csa_kN[develop_idx],
        'xgb_oof_kN': outer_oof_kN,
        'lambda': outer_lambda,
        'hyb_kN': outer_hyb_kN,
    })
    outer_oof_records.append(rec)

outer_oof_df = pd.concat(outer_oof_records, ignore_index=True)
out_dir = current_dir.parent / 'output' / 'Optuna-Adjusted' / 'XGBoost'
out_dir.mkdir(parents=True, exist_ok=True)
outer_oof_df.to_csv(out_dir / 'outer_oof.csv', index=False)


# --- Development results: mean ± SD across shuffle seeds ---
dev_summary = []
for seed, sdf in outer_oof_df.groupby('shuffle_seed'):
    cs = sdf.dropna(subset=['csa_kN'])
    y_true = cs['vu_measured_kN'].to_numpy()
    dev_summary.append({
        'shuffle_seed': seed,
        'csa_rmse': root_mean_squared_error(y_true, cs['csa_kN'].to_numpy()),
        'csa_r2': r2_score(y_true, cs['csa_kN'].to_numpy()),
        'xgb_rmse': root_mean_squared_error(y_true, cs['xgb_oof_kN'].to_numpy()),
        'xgb_r2': r2_score(y_true, cs['xgb_oof_kN'].to_numpy()),
        'hyb_rmse': root_mean_squared_error(y_true, cs['hyb_kN'].to_numpy()),
        'hyb_r2': r2_score(y_true, cs['hyb_kN'].to_numpy()),
        'lambda': cs['lambda'].mean(),
    })
dev_summary_df = pd.DataFrame(dev_summary)
dev_summary_df.to_csv(out_dir / 'dev_summary.csv', index=False)

print("\n=== Development outer-OOF (mean ± SD across shuffle seeds) ===")
for col in ['csa_rmse', 'xgb_rmse', 'hyb_rmse', 'csa_r2', 'xgb_r2', 'hyb_r2', 'lambda']:
    print(f"{col}: {dev_summary_df[col].mean():.4f} ± {dev_summary_df[col].std():.4f}")


# ## External Evaluation

# In[8]:


final_gkf = GroupKFold(n_splits=5)
final_splits = list(final_gkf.split(X_features[develop_idx], groups=groups[develop_idx]))


def final_objective(trial):
    params = xgb_params(trial)
    fold_rmses = []
    for tr_pos, va_pos in final_splits:
        tmp_idx = develop_idx[tr_pos]
        va_idx = develop_idx[va_pos]

        # UPDATE: fit on full fold (early stopping removed)
        model = xgb.XGBRegressor(**params, random_state=42)
        model.fit(X_features[tmp_idx], y_log[tmp_idx])
        pred_kN = predict_force_kN(
            model, X_features[va_idx], 
            bw_mm[va_idx], d_mm[va_idx]
        )
        if not np.isfinite(pred_kN).all():
            raise optuna.TrialPruned("Non-finite prediction")
        fold_rmses.append(root_mean_squared_error(Vu_kN[va_idx], pred_kN))
    return float(np.mean(fold_rmses))

study_final = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=42))
study_final.optimize(final_objective, n_trials=n_trials, show_progress_bar=False)
final_params = study_final.best_params
final_params['device'] = 'cuda'
final_params['tree_method'] = 'hist'
final_params['objective'] = 'reg:pseudohubererror'
print(final_params)

with open(out_dir / 'best_hyperparameters.json', 'w') as f:
    json.dump(final_params, f, indent=2)


# --- Development-wide OOF with final params ---
dev_oof_kN = np.full(len(develop_idx), np.nan)
for tr_pos, va_pos in final_splits:
    tmp_idx = develop_idx[tr_pos]
    va_idx = develop_idx[va_pos]

    # UPDATE: fit on full fold (early stopping removed)
    model = xgb.XGBRegressor(**final_params, random_state=42)
    model.fit(X_features[tmp_idx], y_log[tmp_idx])
    dev_oof_kN[va_pos] = predict_force_kN(model, X_features[va_idx], bw_mm[va_idx], d_mm[va_idx])

# --- Stage-2 final λ from Dev-wide OOF common-support ---
cs_dev = ~np.isnan(csa_kN[develop_idx])
final_lambda = grid_search_lambda(csa_kN[develop_idx][cs_dev], dev_oof_kN[cs_dev], Vu_kN[develop_idx][cs_dev])
print(f"\nFinal λ = {final_lambda:.4f}")


# --- Fit final model on full Development, predict External once ---
# UPDATE: fit final model on full Development (early stopping removed — §7)
model_final = xgb.XGBRegressor(**final_params, random_state=42)
model_final.fit(X_features[develop_idx], y_log[develop_idx])
ext_pred_kN = predict_force_kN(model_final, X_features[external_idx], bw_mm[external_idx], d_mm[external_idx])

ext_rec = pd.DataFrame({
    'orig_idx': external_idx,
    'study_id': groups[external_idx],
    'vu_measured_kN': Vu_kN[external_idx],
    'csa_kN': csa_kN[external_idx],
    'xgb_pred_kN': ext_pred_kN,
    'lambda': final_lambda,
})
cs_ext = ~np.isnan(csa_kN[external_idx])
ext_rec['hyb_kN'] = np.where(cs_ext, final_lambda * csa_kN[external_idx] + (1 - final_lambda) * ext_pred_kN, np.nan)
ext_rec.to_csv(out_dir / 'external_predictions.csv', index=False)


# --- External metrics on common-support (CSA available) ---
ext_cs = ext_rec.dropna(subset=['csa_kN'])
y_true = ext_cs['vu_measured_kN'].to_numpy()
ext_metrics = {
    'n_common_support': len(ext_cs),
    'lambda': final_lambda,
    'csa_rmse': root_mean_squared_error(y_true, ext_cs['csa_kN'].to_numpy()),
    'csa_r2': r2_score(y_true, ext_cs['csa_kN'].to_numpy()),
    'xgb_rmse': root_mean_squared_error(y_true, ext_cs['xgb_pred_kN'].to_numpy()),
    'xgb_r2': r2_score(y_true, ext_cs['xgb_pred_kN'].to_numpy()),
    'hyb_rmse': root_mean_squared_error(y_true, ext_cs['hyb_kN'].to_numpy()),
    'hyb_r2': r2_score(y_true, ext_cs['hyb_kN'].to_numpy()),
}
ext_metrics_df = pd.DataFrame([ext_metrics])
ext_metrics_df.to_csv(out_dir / 'external_metrics.csv', index=False)

print("\n=== External (common-support) ===")
for k, v in ext_metrics.items():
    print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")

model_final.save_model(str(out_dir / 'final_model.json'))
print("\nFinal model saved.")


# # LightGBM

# ## Development

# In[5]:


lgbm_out_dir = current_dir.parent / 'output' / 'Optuna-Adjusted' / 'LightGBM'
lgbm_outer_oof_records = []

def lgbm_params(trial):
    return {
        'objective': 'huber',
        'metric': 'mae',
        'verbosity': -1,
        'bagging_freq': 1,    # New
        'alpha': trial.suggest_float('alpha', 0.1, 1.5),
        'n_estimators': trial.suggest_int('n_estimators', 100, 1500),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.4),
        'max_depth': trial.suggest_int('max_depth', 1, 10),
        'num_leaves': trial.suggest_int('num_leaves', 2, 256),
        'bagging_fraction': trial.suggest_float('bagging_fraction', 0.1, 1.0),    # New
        'feature_fraction': trial.suggest_float('feature_fraction', 0.1, 1.0),
        'min_child_samples': trial.suggest_int('min_child_samples', 1, 15),
        'reg_alpha': trial.suggest_float('reg_alpha', 1e-8, 10.0, log=True),
        'reg_lambda': trial.suggest_float('reg_lambda', 1e-8, 10.0, log=True),
    }


for shuffle_seed in shuffle_seeds:
    outer_gkf = GroupKFold(n_splits=n_outer, shuffle=True, random_state=shuffle_seed)
    outer_oof_kN = np.full(len(develop_idx), np.nan)
    outer_lambda = np.full(len(develop_idx), np.nan)

    for outer_fold, (otr_pos, oval_pos) in enumerate(outer_gkf.split(X_features[develop_idx], groups=groups[develop_idx])):
        otr_idx = develop_idx[otr_pos]
        oval_idx = develop_idx[oval_pos]

        inner_gkf = GroupKFold(n_splits=n_inner, shuffle=True, random_state=shuffle_seed)
        inner_splits = list(inner_gkf.split(X_features[otr_idx], groups=groups[otr_idx]))

        def objective_lgbm(trial):
            params = lgbm_params(trial)
            fold_rmses = []
            for itr_pos, ival_pos in inner_splits:

                # UPDATE: fit on full inner-training fold (early stopping removed)
                model = fit_lgbm(params, X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos], seed=shuffle_seed)
                pred_kN = predict_force_kN(
                    model, X_features[otr_idx][ival_pos], 
                    bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos]
                )
                if not np.isfinite(pred_kN).all():
                    raise optuna.TrialPruned("Non-finite prediction")
                fold_rmses.append(root_mean_squared_error(Vu_kN[otr_idx][ival_pos], pred_kN))
            return float(np.mean(fold_rmses))

        study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=shuffle_seed))
        study.optimize(objective_lgbm, n_trials=n_trials, show_progress_bar=False)
        best_params = study.best_params
        best_params['objective'] = 'huber'
        best_params['verbosity'] = -1
        best_params['metric'] = 'mae'
        best_params['bagging_freq'] = 1


        # Inner-OOF on outer-training (for λ)
        inner_oof_kN = np.full(len(otr_idx), np.nan)
        for itr_pos, ival_pos in inner_splits:
            # UPDATE: fit on full inner-training fold (early stopping removed)
            model = fit_lgbm(best_params, X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos], seed=shuffle_seed)
            inner_oof_kN[ival_pos] = predict_force_kN(
                model, X_features[otr_idx][ival_pos], 
                bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos]
            )

        cs_mask = ~np.isnan(csa_kN[otr_idx])
        lam = grid_search_lambda(csa_kN[otr_idx][cs_mask], inner_oof_kN[cs_mask], Vu_kN[otr_idx][cs_mask])

        # UPDATE: fit on full outer-training (early stopping removed)
        model = fit_lgbm(best_params, X_features[otr_idx], y_log[otr_idx], seed=shuffle_seed)
        outer_oof_kN[oval_pos] = predict_force_kN(model, X_features[oval_idx], bw_mm[oval_idx], d_mm[oval_idx])
        outer_lambda[oval_pos] = lam

    cs_all = ~np.isnan(csa_kN[develop_idx])
    outer_hyb_kN = np.where(cs_all, outer_lambda * csa_kN[develop_idx] + (1 - outer_lambda) * outer_oof_kN, np.nan)

    rec = pd.DataFrame({
        'orig_idx': develop_idx,
        'study_id': groups[develop_idx],
        'shuffle_seed': shuffle_seed,
        'vu_measured_kN': Vu_kN[develop_idx],
        'csa_kN': csa_kN[develop_idx],
        'lgbm_oof_kN': outer_oof_kN,
        'lambda': outer_lambda,
        'hyb_kN': outer_hyb_kN,
    })
    lgbm_outer_oof_records.append(rec)

lgbm_outer_oof_df = pd.concat(lgbm_outer_oof_records, ignore_index=True)
lgbm_outer_oof_df.to_csv(lgbm_out_dir / 'outer_oof.csv', index=False)

lgbm_dev_summary = []
for seed, sdf in lgbm_outer_oof_df.groupby('shuffle_seed'):
    cs = sdf.dropna(subset=['csa_kN'])
    y_true = cs['vu_measured_kN'].to_numpy()
    lgbm_dev_summary.append({
        'shuffle_seed': seed,
        'csa_rmse': root_mean_squared_error(y_true, cs['csa_kN'].to_numpy()),
        'csa_r2': r2_score(y_true, cs['csa_kN'].to_numpy()),
        'lgbm_rmse': root_mean_squared_error(y_true, cs['lgbm_oof_kN'].to_numpy()),
        'lgbm_r2': r2_score(y_true, cs['lgbm_oof_kN'].to_numpy()),
        'hyb_rmse': root_mean_squared_error(y_true, cs['hyb_kN'].to_numpy()),
        'hyb_r2': r2_score(y_true, cs['hyb_kN'].to_numpy()),
        'lambda': cs['lambda'].mean(),
    })
lgbm_dev_summary_df = pd.DataFrame(lgbm_dev_summary)
lgbm_dev_summary_df.to_csv(lgbm_out_dir / 'dev_summary.csv', index=False)

print("\n=== LightGBM Development outer-OOF (mean ± SD across shuffle seeds) ===")
for col in ['csa_rmse', 'lgbm_rmse', 'hyb_rmse', 'csa_r2', 'lgbm_r2', 'hyb_r2', 'lambda']:
    print(f"{col}: {lgbm_dev_summary_df[col].mean():.4f} ± {lgbm_dev_summary_df[col].std():.4f}")


# ## External Evaluation

# In[6]:


final_gkf = GroupKFold(n_splits=5)
final_splits = list(final_gkf.split(X_features[develop_idx], groups=groups[develop_idx]))


def final_objective_lgbm(trial):
    params = lgbm_params(trial)
    fold_rmses = []
    for tr_pos, va_pos in final_splits:
        tmp_idx = develop_idx[tr_pos]
        va_idx = develop_idx[va_pos]
        # UPDATE: fit on full fold (early stopping removed)
        model = fit_lgbm(params, X_features[tmp_idx], y_log[tmp_idx], seed=42)
        pred_kN = predict_force_kN(
            model, X_features[va_idx], 
            bw_mm[va_idx], d_mm[va_idx]
        )
        if not np.isfinite(pred_kN).all():
            raise optuna.TrialPruned("Non-finite prediction")
        fold_rmses.append(root_mean_squared_error(Vu_kN[va_idx], pred_kN))
    return float(np.mean(fold_rmses))

study_final_lgbm = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=42))
study_final_lgbm.optimize(final_objective_lgbm, n_trials=n_trials, show_progress_bar=False)
final_params_lgbm = study_final_lgbm.best_params
final_params_lgbm['objective'] = 'huber'
final_params_lgbm['verbosity'] = -1
final_params_lgbm['metric'] = 'mae'
final_params_lgbm['bagging_freq'] = 1


with open(lgbm_out_dir / 'best_hyperparameters.json', 'w') as f:
    json.dump(final_params_lgbm, f, indent=2)


# Development-wide OOF with final params
dev_oof_kN = np.full(len(develop_idx), np.nan)
for tr_pos, va_pos in final_splits:
    tmp_idx = develop_idx[tr_pos]
    va_idx = develop_idx[va_pos]

    # UPDATE: fit on full fold (early stopping removed)
    model = fit_lgbm(final_params_lgbm, X_features[tmp_idx], y_log[tmp_idx], seed=42)
    dev_oof_kN[va_pos] = predict_force_kN(
        model, X_features[va_idx], 
        bw_mm[va_idx], d_mm[va_idx]
    )

cs_dev = ~np.isnan(csa_kN[develop_idx])
final_lambda_lgbm = grid_search_lambda(csa_kN[develop_idx][cs_dev], dev_oof_kN[cs_dev], Vu_kN[develop_idx][cs_dev])
print(final_params_lgbm)
print(f"\nLightGBM Final λ = {final_lambda_lgbm:.4f}")


# --- Fit final model on full Development, predict External once ---
# UPDATE: fit final model on full Development (early stopping removed — §7)
model_final_lgbm = fit_lgbm(final_params_lgbm, X_features[develop_idx], y_log[develop_idx], seed=42)
ext_pred_kN = predict_force_kN(
    model_final_lgbm, X_features[external_idx], 
    bw_mm[external_idx], d_mm[external_idx]
)

ext_rec = pd.DataFrame({
    'orig_idx': external_idx,
    'study_id': groups[external_idx],
    'vu_measured_kN': Vu_kN[external_idx],
    'csa_kN': csa_kN[external_idx],
    'lgbm_pred_kN': ext_pred_kN,
    'lambda': final_lambda_lgbm,
})
cs_ext = ~np.isnan(csa_kN[external_idx])
ext_rec['hyb_kN'] = np.where(cs_ext, final_lambda_lgbm * csa_kN[external_idx] + (1 - final_lambda_lgbm) * ext_pred_kN, np.nan)
ext_rec.to_csv(lgbm_out_dir / 'external_predictions.csv', index=False)


# --- External metrics on common-support (CSA available) ---
ext_cs = ext_rec.dropna(subset=['csa_kN'])
y_true = ext_cs['vu_measured_kN'].to_numpy()
ext_metrics = {
    'n_common_support': len(ext_cs),
    'lambda': final_lambda_lgbm,
    'csa_rmse': root_mean_squared_error(y_true, ext_cs['csa_kN'].to_numpy()),
    'csa_r2': r2_score(y_true, ext_cs['csa_kN'].to_numpy()),
    'lgbm_rmse': root_mean_squared_error(y_true, ext_cs['lgbm_pred_kN'].to_numpy()),
    'lgbm_r2': r2_score(y_true, ext_cs['lgbm_pred_kN'].to_numpy()),
    'hyb_rmse': root_mean_squared_error(y_true, ext_cs['hyb_kN'].to_numpy()),
    'hyb_r2': r2_score(y_true, ext_cs['hyb_kN'].to_numpy()),
}
ext_metrics_df = pd.DataFrame([ext_metrics])
ext_metrics_df.to_csv(lgbm_out_dir / 'external_metrics.csv', index=False)

print("\n=== LightGBM External (common-support) ===")
for k, v in ext_metrics.items():
    print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")

model_final_lgbm.booster_.save_model(str(lgbm_out_dir / 'final_model.txt'))
print("\nLightGBM final model saved.")


# # CatBoost

# ## Development

# In[6]:


catboost_out_dir = current_dir.parent / 'output' / 'Optuna-Adjusted' / 'CatBoost'
catboost_outer_oof_records = []


def catboost_params(trial):
    delta = trial.suggest_float('delta', 0.1, 1.5)
    return {
        'loss_function': f'Huber:delta={delta}',
        'eval_metric': 'MAE',
        'task_type': 'CPU',
        'logging_level': 'Silent',
        'iterations': trial.suggest_int('iterations', 100, 1500),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.4),  # UPDATE: 1e-5 -> 0.01 (no early stopping)
        'depth': trial.suggest_int('depth', 1, 10),
        'random_strength': trial.suggest_float('random_strength', 1e-8, 1.0, log=True),
        'l2_leaf_reg': trial.suggest_float('l2_leaf_reg', 1e-8, 10.0, log=True),
        'allow_writing_files': False
    }


for shuffle_seed in shuffle_seeds:
    outer_gkf = GroupKFold(n_splits=n_outer, shuffle=True, random_state=shuffle_seed)
    outer_oof_kN = np.full(len(develop_idx), np.nan)
    outer_lambda = np.full(len(develop_idx), np.nan)

    for outer_fold, (otr_pos, oval_pos) in enumerate(outer_gkf.split(X_features[develop_idx], groups=groups[develop_idx])):
        otr_idx = develop_idx[otr_pos]
        oval_idx = develop_idx[oval_pos]

        inner_gkf = GroupKFold(n_splits=n_inner, shuffle=True, random_state=shuffle_seed)
        inner_splits = list(inner_gkf.split(X_features[otr_idx], groups=groups[otr_idx]))

        def objective_catboost(trial):
            params = catboost_params(trial)
            fold_rmses = []
            for itr_pos, ival_pos in inner_splits:
                # UPDATE: fit on full inner-training fold (early stopping removed)
                model = fit_catboost(params, X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos], seed=shuffle_seed)
                pred_kN = predict_force_kN(
                    model, X_features[otr_idx][ival_pos], 
                    bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos]
                )
                if not np.isfinite(pred_kN).all():
                    raise optuna.TrialPruned("Non-finite prediction")
                fold_rmses.append(root_mean_squared_error(Vu_kN[otr_idx][ival_pos], pred_kN))
            return float(np.mean(fold_rmses))

        study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=shuffle_seed))
        study.optimize(objective_catboost, n_trials=n_trials, show_progress_bar=False)
        best_params = study.best_params
        best_params['loss_function'] = f'Huber:delta={best_params["delta"]}'
        best_params['eval_metric'] = 'MAE'
        best_params['task_type'] = 'CPU'
        best_params['logging_level'] = 'Silent'
        best_params['allow_writing_files'] = False
        del best_params['delta']

        # Inner-OOF on outer-training (for λ)
        inner_oof_kN = np.full(len(otr_idx), np.nan)
        for itr_pos, ival_pos in inner_splits:
            # UPDATE: fit on full inner-training fold (early stopping removed)
            model = fit_catboost(best_params, X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos], seed=shuffle_seed)
            inner_oof_kN[ival_pos] = predict_force_kN(
                model, X_features[otr_idx][ival_pos], bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos]
            )

        cs_mask = ~np.isnan(csa_kN[otr_idx])
        lam = grid_search_lambda(csa_kN[otr_idx][cs_mask], inner_oof_kN[cs_mask], Vu_kN[otr_idx][cs_mask])

        # UPDATE: fit on full outer-training (early stopping removed)
        model = fit_catboost(best_params, X_features[otr_idx], y_log[otr_idx], seed=shuffle_seed)
        outer_oof_kN[oval_pos] = predict_force_kN(
            model, X_features[oval_idx], 
            bw_mm[oval_idx], d_mm[oval_idx]
        )
        outer_lambda[oval_pos] = lam

    cs_all = ~np.isnan(csa_kN[develop_idx])
    outer_hyb_kN = np.where(cs_all, outer_lambda * csa_kN[develop_idx] + (1 - outer_lambda) * outer_oof_kN, np.nan)

    rec = pd.DataFrame({
        'orig_idx': develop_idx,
        'study_id': groups[develop_idx],
        'shuffle_seed': shuffle_seed,
        'vu_measured_kN': Vu_kN[develop_idx],
        'csa_kN': csa_kN[develop_idx],
        'catboost_oof_kN': outer_oof_kN,
        'lambda': outer_lambda,
        'hyb_kN': outer_hyb_kN,
    })
    catboost_outer_oof_records.append(rec)


catboost_outer_oof_df = pd.concat(catboost_outer_oof_records, ignore_index=True)
catboost_outer_oof_df.to_csv(catboost_out_dir / 'outer_oof.csv', index=False)
print(best_params)

catboost_dev_summary = []
for seed, sdf in catboost_outer_oof_df.groupby('shuffle_seed'):
    cs = sdf.dropna(subset=['csa_kN'])
    y_true = cs['vu_measured_kN'].to_numpy()
    catboost_dev_summary.append({
        'shuffle_seed': seed,
        'csa_rmse': root_mean_squared_error(y_true, cs['csa_kN'].to_numpy()),
        'csa_r2': r2_score(y_true, cs['csa_kN'].to_numpy()),
        'catboost_rmse': root_mean_squared_error(y_true, cs['catboost_oof_kN'].to_numpy()),
        'catboost_r2': r2_score(y_true, cs['catboost_oof_kN'].to_numpy()),
        'hyb_rmse': root_mean_squared_error(y_true, cs['hyb_kN'].to_numpy()),
        'hyb_r2': r2_score(y_true, cs['hyb_kN'].to_numpy()),
        'lambda': cs['lambda'].mean(),
    })
catboost_dev_summary_df = pd.DataFrame(catboost_dev_summary)
catboost_dev_summary_df.to_csv(catboost_out_dir / 'dev_summary.csv', index=False)

print("\n=== CatBoost Development outer-OOF (mean ± SD across shuffle seeds) ===")
for col in ['csa_rmse', 'catboost_rmse', 'hyb_rmse', 'csa_r2', 'catboost_r2', 'hyb_r2', 'lambda']:
    print(f"{col}: {catboost_dev_summary_df[col].mean():.4f} ± {catboost_dev_summary_df[col].std():.4f}")


# ## External Evaluation

# In[7]:


final_gkf = GroupKFold(n_splits=5)
final_splits = list(final_gkf.split(X_features[develop_idx], groups=groups[develop_idx]))


def final_objective_catboost(trial):
    params = catboost_params(trial)
    fold_rmses = []
    for tr_pos, va_pos in final_splits:
        tmp_idx = develop_idx[tr_pos]
        va_idx = develop_idx[va_pos]

        # UPDATE: fit on full fold (early stopping removed)
        model = fit_catboost(params, X_features[tmp_idx], y_log[tmp_idx], seed=42)
        pred_kN = predict_force_kN(
            model, X_features[va_idx], 
            bw_mm[va_idx], d_mm[va_idx]
        )
        if not np.isfinite(pred_kN).all():
            raise optuna.TrialPruned("Non-finite prediction")
        fold_rmses.append(root_mean_squared_error(Vu_kN[va_idx], pred_kN))
    return float(np.mean(fold_rmses))

study_final_catboost = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=42))
study_final_catboost.optimize(final_objective_catboost, n_trials=n_trials, show_progress_bar=False)
final_params_catboost = study_final_catboost.best_params
final_params_catboost['loss_function'] = f'Huber:delta={final_params_catboost["delta"]}'
final_params_catboost['eval_metric'] = 'MAE'
final_params_catboost['task_type'] = 'CPU'
final_params_catboost['logging_level'] = 'Silent'
final_params_catboost['allow_writing_files'] = False
del final_params_catboost['delta']
print(final_params_catboost)


with open(catboost_out_dir / 'best_hyperparameters.json', 'w') as f:
    json.dump(final_params_catboost, f, indent=2)


# Development-wide OOF with final params
dev_oof_kN = np.full(len(develop_idx), np.nan)
for tr_pos, va_pos in final_splits:
    tmp_idx = develop_idx[tr_pos]
    va_idx = develop_idx[va_pos]

    # UPDATE: fit on full fold (early stopping removed)
    model = fit_catboost(final_params_catboost, X_features[tmp_idx], y_log[tmp_idx], seed=42)
    dev_oof_kN[va_pos] = predict_force_kN(
        model, X_features[va_idx], 
        bw_mm[va_idx], d_mm[va_idx]
    )

cs_dev = ~np.isnan(csa_kN[develop_idx])
final_lambda_catboost = grid_search_lambda(csa_kN[develop_idx][cs_dev], dev_oof_kN[cs_dev], Vu_kN[develop_idx][cs_dev])
print(f"\nCatBoost Final λ = {final_lambda_catboost:.4f}")


# --- Fit final model on full Development, predict External once ---
# UPDATE: fit final model on full Development (early stopping removed — §7)
model_final_catboost = fit_catboost(final_params_catboost, X_features[develop_idx], y_log[develop_idx], seed=42)
ext_pred_kN = predict_force_kN(
    model_final_catboost, X_features[external_idx], 
    bw_mm[external_idx], d_mm[external_idx]
)

ext_rec = pd.DataFrame({
    'orig_idx': external_idx,
    'study_id': groups[external_idx],
    'vu_measured_kN': Vu_kN[external_idx],
    'csa_kN': csa_kN[external_idx],
    'catboost_pred_kN': ext_pred_kN,
    'lambda': final_lambda_catboost,
})
cs_ext = ~np.isnan(csa_kN[external_idx])
ext_rec['hyb_kN'] = np.where(cs_ext, final_lambda_catboost * csa_kN[external_idx] + (1 - final_lambda_catboost) * ext_pred_kN, np.nan)
ext_rec.to_csv(catboost_out_dir / 'external_predictions.csv', index=False)


# --- External metrics on common-support (CSA available) ---
ext_cs = ext_rec.dropna(subset=['csa_kN'])
y_true = ext_cs['vu_measured_kN'].to_numpy()
ext_metrics = {
    'n_common_support': len(ext_cs),
    'lambda': final_lambda_catboost,
    'csa_rmse': root_mean_squared_error(y_true, ext_cs['csa_kN'].to_numpy()),
    'csa_r2': r2_score(y_true, ext_cs['csa_kN'].to_numpy()),
    'catboost_rmse': root_mean_squared_error(y_true, ext_cs['catboost_pred_kN'].to_numpy()),
    'catboost_r2': r2_score(y_true, ext_cs['catboost_pred_kN'].to_numpy()),
    'hyb_rmse': root_mean_squared_error(y_true, ext_cs['hyb_kN'].to_numpy()),
    'hyb_r2': r2_score(y_true, ext_cs['hyb_kN'].to_numpy()),
}
ext_metrics_df = pd.DataFrame([ext_metrics])
ext_metrics_df.to_csv(catboost_out_dir / 'external_metrics.csv', index=False)

print("\n=== CatBoost External (common-support) ===")
for k, v in ext_metrics.items():
    print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")

model_final_catboost.save_model(str(catboost_out_dir / 'final_model.cbm'))
print("\nCatBoost final model saved.")


# # HGBR

# ## Development

# In[9]:


hgbr_out_dir = current_dir.parent / 'output' / 'Optuna-Adjusted' / 'HGBR'
hgbr_out_dir.mkdir(parents=True, exist_ok=True)

def hgbr_params(trial):
    return {
        'loss': 'absolute_error',
        'max_iter': trial.suggest_int('max_iter', 100, 1500),
        'learning_rate': trial.suggest_float('learning_rate', 0.01, 0.4),  # UPDATE: 1e-5 -> 0.01 (no early stopping)
        'max_depth': trial.suggest_int('max_depth', 1, 10),
        'max_leaf_nodes': trial.suggest_int('max_leaf_nodes', 2, 256),
        'min_samples_leaf': trial.suggest_int('min_samples_leaf', 1, 15),
        'l2_regularization': trial.suggest_float('l2_regularization', 1e-8, 10.0, log=True),
    }

# --- Nested CV: 5 shuffle seeds × 5 outer folds ---
hgbr_outer_oof_records = []

for shuffle_seed in shuffle_seeds:
    outer_gkf = GroupKFold(n_splits=n_outer, shuffle=True, random_state=shuffle_seed)
    outer_oof_kN = np.full(len(develop_idx), np.nan)
    outer_lambda = np.full(len(develop_idx), np.nan)

    for outer_fold, (otr_pos, oval_pos) in enumerate(outer_gkf.split(X_features[develop_idx], groups=groups[develop_idx])):
        otr_idx = develop_idx[otr_pos]
        oval_idx = develop_idx[oval_pos]

        inner_gkf = GroupKFold(n_splits=n_inner, shuffle=True, random_state=shuffle_seed)
        inner_splits = list(inner_gkf.split(X_features[otr_idx], groups=groups[otr_idx]))

        def objective_hgbr(trial):
            params = hgbr_params(trial)
            fold_rmses = []
            for itr_pos, ival_pos in inner_splits:
                X_tr = X_features[otr_idx][itr_pos]
                X_va = X_features[otr_idx][ival_pos]
                model = fit_hgbr(params, X_tr, y_log[otr_idx][itr_pos].ravel(), seed=shuffle_seed)
                pred_kN = predict_force_kN(model, X_va, bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos])
                if not np.isfinite(pred_kN).all():
                    raise optuna.TrialPruned("Non-finite prediction")
                fold_rmses.append(root_mean_squared_error(Vu_kN[otr_idx][ival_pos], pred_kN))
            return float(np.mean(fold_rmses))

        study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=shuffle_seed))
        study.optimize(objective_hgbr, n_trials=n_trials, show_progress_bar=False)
        best_params = study.best_params
        best_params['loss'] = 'absolute_error'

        # Inner-OOF on outer-training (for λ)
        inner_oof_kN = np.full(len(otr_idx), np.nan)
        for itr_pos, ival_pos in inner_splits:
            # UPDATE: early_stop=False removed (early stopping eliminated)
            model = fit_hgbr(best_params, X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos].ravel(), seed=shuffle_seed)
            inner_oof_kN[ival_pos] = predict_force_kN(
                model, X_features[otr_idx][ival_pos], bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos])

        cs_mask = ~np.isnan(csa_kN[otr_idx])
        lam = grid_search_lambda(csa_kN[otr_idx][cs_mask], inner_oof_kN[cs_mask], Vu_kN[otr_idx][cs_mask])

        model = fit_hgbr(best_params, X_features[otr_idx], y_log[otr_idx].ravel(), seed=shuffle_seed)  # UPDATE: early_stop=False removed
        outer_oof_kN[oval_pos] = predict_force_kN(model, X_features[oval_idx], bw_mm[oval_idx], d_mm[oval_idx])
        outer_lambda[oval_pos] = lam

    cs_all = ~np.isnan(csa_kN[develop_idx])
    outer_hyb_kN = np.where(cs_all, outer_lambda * csa_kN[develop_idx] + (1 - outer_lambda) * outer_oof_kN, np.nan)

    rec = pd.DataFrame({
        'orig_idx': develop_idx,
        'study_id': groups[develop_idx],
        'shuffle_seed': shuffle_seed,
        'vu_measured_kN': Vu_kN[develop_idx],
        'csa_kN': csa_kN[develop_idx],
        'hgbr_oof_kN': outer_oof_kN,
        'lambda': outer_lambda,
        'hyb_kN': outer_hyb_kN,
    })
    hgbr_outer_oof_records.append(rec)


print(best_params)
hgbr_outer_oof_df = pd.concat(hgbr_outer_oof_records, ignore_index=True)
hgbr_outer_oof_df.to_csv(hgbr_out_dir / 'outer_oof.csv', index=False)
print(best_params)


hgbr_dev_summary = []
for seed, sdf in hgbr_outer_oof_df.groupby('shuffle_seed'):
    cs = sdf.dropna(subset=['csa_kN'])
    y_true = cs['vu_measured_kN'].to_numpy()
    hgbr_dev_summary.append({
        'shuffle_seed': seed,
        'csa_rmse': root_mean_squared_error(y_true, cs['csa_kN'].to_numpy()),
        'csa_r2': r2_score(y_true, cs['csa_kN'].to_numpy()),
        'hgbr_rmse': root_mean_squared_error(y_true, cs['hgbr_oof_kN'].to_numpy()),
        'hgbr_r2': r2_score(y_true, cs['hgbr_oof_kN'].to_numpy()),
        'hyb_rmse': root_mean_squared_error(y_true, cs['hyb_kN'].to_numpy()),
        'hyb_r2': r2_score(y_true, cs['hyb_kN'].to_numpy()),
        'lambda': cs['lambda'].mean(),
    })
hgbr_dev_summary_df = pd.DataFrame(hgbr_dev_summary)
hgbr_dev_summary_df.to_csv(hgbr_out_dir / 'dev_summary.csv', index=False)

print("\n=== HGBR Development outer-OOF (mean ± SD across shuffle seeds) ===")
for col in ['csa_rmse', 'hgbr_rmse', 'hyb_rmse', 'csa_r2', 'hgbr_r2', 'hyb_r2', 'lambda']:
    print(f"{col}: {hgbr_dev_summary_df[col].mean():.4f} ± {hgbr_dev_summary_df[col].std():.4f}")


# ## External Evaluation

# In[10]:


final_gkf = GroupKFold(n_splits=5)
final_splits = list(final_gkf.split(X_features[develop_idx], groups=groups[develop_idx]))

def final_objective_hgbr(trial):
    params = hgbr_params(trial)
    fold_rmses = []
    for tr_pos, va_pos in final_splits:
        tr_idx = develop_idx[tr_pos]
        va_idx = develop_idx[va_pos]
        model = fit_hgbr(params, X_features[tr_idx], y_log[tr_idx].ravel(), seed=42)
        pred_kN = predict_force_kN(
            model, X_features[va_idx],
            bw_mm[va_idx], d_mm[va_idx]
        )
        if not np.isfinite(pred_kN).all():
            raise optuna.TrialPruned("Non-finite prediction")
        fold_rmses.append(root_mean_squared_error(Vu_kN[va_idx], pred_kN))
    return float(np.mean(fold_rmses))

study_final_hgbr = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=42))
study_final_hgbr.optimize(final_objective_hgbr, n_trials=n_trials, show_progress_bar=False)
final_params_hgbr = study_final_hgbr.best_params

with open(hgbr_out_dir / 'best_hyperparameters.json', 'w') as f:
    json.dump(final_params_hgbr, f, indent=2)

final_params_hgbr['loss'] = 'absolute_error'

# Development-wide OOF with final params
dev_oof_kN = np.full(len(develop_idx), np.nan)
for tr_pos, va_pos in final_splits:
    tr_idx = develop_idx[tr_pos]
    va_idx = develop_idx[va_pos]
    model = fit_hgbr(final_params_hgbr, X_features[tr_idx], y_log[tr_idx].ravel(), seed=42)  # UPDATE: early_stop=False removed
    dev_oof_kN[va_pos] = predict_force_kN(model, X_features[va_idx], bw_mm[va_idx], d_mm[va_idx])

cs_dev = ~np.isnan(csa_kN[develop_idx])
final_lambda_hgbr = grid_search_lambda(csa_kN[develop_idx][cs_dev], dev_oof_kN[cs_dev], Vu_kN[develop_idx][cs_dev])
print(f"\nHGBR Final λ = {final_lambda_hgbr:.4f}")

model_final_hgbr = fit_hgbr(final_params_hgbr, X_features[develop_idx], y_log[develop_idx].ravel(), seed=42)  # UPDATE: early_stop=False removed
ext_pred_kN = predict_force_kN(model_final_hgbr, X_features[external_idx], bw_mm[external_idx], d_mm[external_idx])

ext_rec = pd.DataFrame({
    'orig_idx': external_idx,
    'study_id': groups[external_idx],
    'vu_measured_kN': Vu_kN[external_idx],
    'csa_kN': csa_kN[external_idx],
    'hgbr_pred_kN': ext_pred_kN,
    'lambda': final_lambda_hgbr,
})
cs_ext = ~np.isnan(csa_kN[external_idx])
ext_rec['hyb_kN'] = np.where(cs_ext, final_lambda_hgbr * csa_kN[external_idx] + (1 - final_lambda_hgbr) * ext_pred_kN, np.nan)
ext_rec.to_csv(hgbr_out_dir / 'external_predictions.csv', index=False)

ext_cs = ext_rec.dropna(subset=['csa_kN'])
y_true = ext_cs['vu_measured_kN'].to_numpy()
ext_metrics = {
    'n_common_support': len(ext_cs),
    'lambda': final_lambda_hgbr,
    'csa_rmse': root_mean_squared_error(y_true, ext_cs['csa_kN'].to_numpy()),
    'csa_r2': r2_score(y_true, ext_cs['csa_kN'].to_numpy()),
    'hgbr_rmse': root_mean_squared_error(y_true, ext_cs['hgbr_pred_kN'].to_numpy()),
    'hgbr_r2': r2_score(y_true, ext_cs['hgbr_pred_kN'].to_numpy()),
    'hyb_rmse': root_mean_squared_error(y_true, ext_cs['hyb_kN'].to_numpy()),
    'hyb_r2': r2_score(y_true, ext_cs['hyb_kN'].to_numpy()),
}
ext_metrics_df = pd.DataFrame([ext_metrics])
ext_metrics_df.to_csv(hgbr_out_dir / 'external_metrics.csv', index=False)

print("\n=== HGBR External (common-support) ===")
for k, v in ext_metrics.items():
    print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")

joblib.dump(model_final_hgbr, str(hgbr_out_dir / 'final_model.pkl'))
print("\nHGBR final model saved.")


# # Random Forest

# ## Development

# In[5]:


rf_out_dir = current_dir.parent / 'output' / 'Optuna-Adjusted' / 'RF'
rf_out_dir.mkdir(parents=True, exist_ok=True)

def rf_params(trial):
    return {
        'criterion': 'absolute_error',
        'n_estimators': trial.suggest_int('n_estimators', 100, 1500),
        'max_depth': trial.suggest_int('max_depth', 1, 10),
        'min_samples_split': trial.suggest_int('min_samples_split', 2, 15),
        'min_samples_leaf': trial.suggest_int('min_samples_leaf', 1, 15),
        'max_features': trial.suggest_float('max_features', 0.1, 1.0),
        'max_samples': trial.suggest_float('max_samples', 0.1, 1.0),
    }

rf_outer_oof_records = []

for shuffle_seed in shuffle_seeds:
    outer_gkf = GroupKFold(n_splits=n_outer, shuffle=True, random_state=shuffle_seed)
    outer_oof_kN = np.full(len(develop_idx), np.nan)
    outer_lambda = np.full(len(develop_idx), np.nan)

    for outer_fold, (otr_pos, oval_pos) in enumerate(outer_gkf.split(X_features[develop_idx], groups=groups[develop_idx])):
        otr_idx = develop_idx[otr_pos]
        oval_idx = develop_idx[oval_pos]

        inner_gkf = GroupKFold(n_splits=n_inner, shuffle=True, random_state=shuffle_seed)
        inner_splits = list(inner_gkf.split(X_features[otr_idx], groups=groups[otr_idx]))

        def objective_rf(trial):
            params = rf_params(trial)
            fold_rmses = []
            for itr_pos, ival_pos in inner_splits:
                X_tr = X_features[otr_idx][itr_pos]
                X_va = X_features[otr_idx][ival_pos]
                model = fit_rf(params, X_tr, y_log[otr_idx][itr_pos].ravel(), seed=shuffle_seed)
                pred_kN = predict_force_kN(model, X_va, bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos])
                fold_rmses.append(root_mean_squared_error(Vu_kN[otr_idx][ival_pos], pred_kN))
            return float(np.mean(fold_rmses))

        study = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=shuffle_seed))
        study.optimize(objective_rf, n_trials=n_trials, show_progress_bar=False)
        best_params = study.best_params
        best_params['criterion'] = 'absolute_error'

        # Inner-OOF on outer-training (for λ)
        inner_oof_kN = np.full(len(otr_idx), np.nan)
        for itr_pos, ival_pos in inner_splits:
            model = fit_rf(best_params, X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos].ravel(), seed=shuffle_seed)
            inner_oof_kN[ival_pos] = predict_force_kN(
                model, X_features[otr_idx][ival_pos], bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos])

        cs_mask = ~np.isnan(csa_kN[otr_idx])
        lam = grid_search_lambda(csa_kN[otr_idx][cs_mask], inner_oof_kN[cs_mask], Vu_kN[otr_idx][cs_mask])

        model = fit_rf(best_params, X_features[otr_idx], y_log[otr_idx].ravel(), seed=shuffle_seed)
        outer_oof_kN[oval_pos] = predict_force_kN(model, X_features[oval_idx], bw_mm[oval_idx], d_mm[oval_idx])
        outer_lambda[oval_pos] = lam

    cs_all = ~np.isnan(csa_kN[develop_idx])
    outer_hyb_kN = np.where(cs_all, outer_lambda * csa_kN[develop_idx] + (1 - outer_lambda) * outer_oof_kN, np.nan)

    rec = pd.DataFrame({
        'orig_idx': develop_idx,
        'study_id': groups[develop_idx],
        'shuffle_seed': shuffle_seed,
        'vu_measured_kN': Vu_kN[develop_idx],
        'csa_kN': csa_kN[develop_idx],
        'rf_oof_kN': outer_oof_kN,
        'lambda': outer_lambda,
        'hyb_kN': outer_hyb_kN,
    })
    rf_outer_oof_records.append(rec)

rf_outer_oof_df = pd.concat(rf_outer_oof_records, ignore_index=True)
rf_outer_oof_df.to_csv(rf_out_dir / 'outer_oof.csv', index=False)

rf_dev_summary = []
for seed, sdf in rf_outer_oof_df.groupby('shuffle_seed'):
    cs = sdf.dropna(subset=['csa_kN'])
    y_true = cs['vu_measured_kN'].to_numpy()
    rf_dev_summary.append({
        'shuffle_seed': seed,
        'csa_rmse': root_mean_squared_error(y_true, cs['csa_kN'].to_numpy()),
        'csa_r2': r2_score(y_true, cs['csa_kN'].to_numpy()),
        'rf_rmse': root_mean_squared_error(y_true, cs['rf_oof_kN'].to_numpy()),
        'rf_r2': r2_score(y_true, cs['rf_oof_kN'].to_numpy()),
        'hyb_rmse': root_mean_squared_error(y_true, cs['hyb_kN'].to_numpy()),
        'hyb_r2': r2_score(y_true, cs['hyb_kN'].to_numpy()),
        'lambda': cs['lambda'].mean(),
    })
rf_dev_summary_df = pd.DataFrame(rf_dev_summary)
rf_dev_summary_df.to_csv(rf_out_dir / 'dev_summary.csv', index=False)

print("\n=== RF Development outer-OOF (mean ± SD across shuffle seeds) ===")
for col in ['csa_rmse', 'rf_rmse', 'hyb_rmse', 'csa_r2', 'rf_r2', 'hyb_r2', 'lambda']:
    print(f"{col}: {rf_dev_summary_df[col].mean():.4f} ± {rf_dev_summary_df[col].std():.4f}")


# ## External Evaluation

# In[6]:


final_gkf = GroupKFold(n_splits=5)
final_splits = list(final_gkf.split(X_features[develop_idx], groups=groups[develop_idx]))

def final_objective_rf(trial):
    params = rf_params(trial)
    fold_rmses = []
    for tr_pos, va_pos in final_splits:
        tr_idx = develop_idx[tr_pos]
        va_idx = develop_idx[va_pos]
        model = fit_rf(params, X_features[tr_idx], y_log[tr_idx].ravel(), seed=42)
        pred_kN = predict_force_kN(model, X_features[va_idx], bw_mm[va_idx], d_mm[va_idx])
        fold_rmses.append(root_mean_squared_error(Vu_kN[va_idx], pred_kN))
    return float(np.mean(fold_rmses))

study_final_rf = optuna.create_study(direction='minimize', sampler=optuna.samplers.TPESampler(seed=42))
study_final_rf.optimize(final_objective_rf, n_trials=n_trials, show_progress_bar=False)
final_params_rf = study_final_rf.best_params

with open(rf_out_dir / 'best_hyperparameters.json', 'w') as f:
    json.dump(final_params_rf, f, indent=2)

final_params_rf['criterion'] = 'absolute_error'

# Development-wide OOF with final params
dev_oof_kN = np.full(len(develop_idx), np.nan)
for tr_pos, va_pos in final_splits:
    tr_idx = develop_idx[tr_pos]
    va_idx = develop_idx[va_pos]
    model = fit_rf(final_params_rf, X_features[tr_idx], y_log[tr_idx].ravel(), seed=42)
    dev_oof_kN[va_pos] = predict_force_kN(model, X_features[va_idx], bw_mm[va_idx], d_mm[va_idx])

cs_dev = ~np.isnan(csa_kN[develop_idx])
final_lambda_rf = grid_search_lambda(csa_kN[develop_idx][cs_dev], dev_oof_kN[cs_dev], Vu_kN[develop_idx][cs_dev])
print(f"\nRF Final λ = {final_lambda_rf:.4f}")

model_final_rf = fit_rf(final_params_rf, X_features[develop_idx], y_log[develop_idx].ravel(), seed=42)
ext_pred_kN = predict_force_kN(model_final_rf, X_features[external_idx], bw_mm[external_idx], d_mm[external_idx])

ext_rec = pd.DataFrame({
    'orig_idx': external_idx,
    'study_id': groups[external_idx],
    'vu_measured_kN': Vu_kN[external_idx],
    'csa_kN': csa_kN[external_idx],
    'rf_pred_kN': ext_pred_kN,
    'lambda': final_lambda_rf,
})
cs_ext = ~np.isnan(csa_kN[external_idx])
ext_rec['hyb_kN'] = np.where(cs_ext, final_lambda_rf * csa_kN[external_idx] + (1 - final_lambda_rf) * ext_pred_kN, np.nan)
ext_rec.to_csv(rf_out_dir / 'external_predictions.csv', index=False)

ext_cs = ext_rec.dropna(subset=['csa_kN'])
y_true = ext_cs['vu_measured_kN'].to_numpy()
ext_metrics = {
    'n_common_support': len(ext_cs),
    'lambda': final_lambda_rf,
    'csa_rmse': root_mean_squared_error(y_true, ext_cs['csa_kN'].to_numpy()),
    'csa_r2': r2_score(y_true, ext_cs['csa_kN'].to_numpy()),
    'rf_rmse': root_mean_squared_error(y_true, ext_cs['rf_pred_kN'].to_numpy()),
    'rf_r2': r2_score(y_true, ext_cs['rf_pred_kN'].to_numpy()),
    'hyb_rmse': root_mean_squared_error(y_true, ext_cs['hyb_kN'].to_numpy()),
    'hyb_r2': r2_score(y_true, ext_cs['hyb_kN'].to_numpy()),
}
ext_metrics_df = pd.DataFrame([ext_metrics])
ext_metrics_df.to_csv(rf_out_dir / 'external_metrics.csv', index=False)

print("\n=== RF External (common-support) ===")
for k, v in ext_metrics.items():
    print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")

joblib.dump(model_final_rf, str(rf_out_dir / 'final_model.pkl'))
print("\nRF final model saved.")


# # TabPFN

# ## Development

# In[7]:


tabpfn_out_dir = current_dir.parent / 'output' / 'Optuna-Adjusted' / 'TabPFN'
tabpfn_out_dir.mkdir(parents=True, exist_ok=True)

tabpfn_config = {
    'device': 'cuda',
    'n_estimators': 32,
    'fit_mode': 'fit_with_cache',
}

with open(tabpfn_out_dir / 'tabpfn_config.json', 'w') as f:
    json.dump(tabpfn_config, f, indent=2)

tabpfn_outer_oof_records = []

for shuffle_seed in shuffle_seeds:
    outer_gkf = GroupKFold(n_splits=n_outer, shuffle=True, random_state=shuffle_seed)
    outer_oof_kN = np.full(len(develop_idx), np.nan)
    outer_lambda = np.full(len(develop_idx), np.nan)

    for outer_fold, (otr_pos, oval_pos) in enumerate(outer_gkf.split(X_features[develop_idx], groups=groups[develop_idx])):
        otr_idx = develop_idx[otr_pos]
        oval_idx = develop_idx[oval_pos]

        inner_gkf = GroupKFold(n_splits=n_inner, shuffle=True, random_state=shuffle_seed)
        inner_splits = list(inner_gkf.split(X_features[otr_idx], groups=groups[otr_idx]))

        # Inner-OOF on outer-training (for λ)
        inner_oof_kN = np.full(len(otr_idx), np.nan)
        for itr_pos, ival_pos in inner_splits:
            model = fit_tabpfn(X_features[otr_idx][itr_pos], y_log[otr_idx][itr_pos].ravel())
            inner_oof_kN[ival_pos] = predict_force_kN(
                model, X_features[otr_idx][ival_pos], bw_mm[otr_idx][ival_pos], d_mm[otr_idx][ival_pos])

        cs_mask = ~np.isnan(csa_kN[otr_idx])
        lam = grid_search_lambda(csa_kN[otr_idx][cs_mask], inner_oof_kN[cs_mask], Vu_kN[otr_idx][cs_mask])

        model = fit_tabpfn(X_features[otr_idx], y_log[otr_idx].ravel())
        outer_oof_kN[oval_pos] = predict_force_kN(model, X_features[oval_idx], bw_mm[oval_idx], d_mm[oval_idx])
        outer_lambda[oval_pos] = lam

    cs_all = ~np.isnan(csa_kN[develop_idx])
    outer_hyb_kN = np.where(cs_all, outer_lambda * csa_kN[develop_idx] + (1 - outer_lambda) * outer_oof_kN, np.nan)

    rec = pd.DataFrame({
        'orig_idx': develop_idx,
        'study_id': groups[develop_idx],
        'shuffle_seed': shuffle_seed,
        'vu_measured_kN': Vu_kN[develop_idx],
        'csa_kN': csa_kN[develop_idx],
        'tabpfn_oof_kN': outer_oof_kN,
        'lambda': outer_lambda,
        'hyb_kN': outer_hyb_kN,
    })
    tabpfn_outer_oof_records.append(rec)

tabpfn_outer_oof_df = pd.concat(tabpfn_outer_oof_records, ignore_index=True)
tabpfn_outer_oof_df.to_csv(tabpfn_out_dir / 'outer_oof.csv', index=False)

tabpfn_dev_summary = []
for seed, sdf in tabpfn_outer_oof_df.groupby('shuffle_seed'):
    cs = sdf.dropna(subset=['csa_kN'])
    y_true = cs['vu_measured_kN'].to_numpy()
    tabpfn_dev_summary.append({
        'shuffle_seed': seed,
        'csa_rmse': root_mean_squared_error(y_true, cs['csa_kN'].to_numpy()),
        'csa_r2': r2_score(y_true, cs['csa_kN'].to_numpy()),
        'tabpfn_rmse': root_mean_squared_error(y_true, cs['tabpfn_oof_kN'].to_numpy()),
        'tabpfn_r2': r2_score(y_true, cs['tabpfn_oof_kN'].to_numpy()),
        'hyb_rmse': root_mean_squared_error(y_true, cs['hyb_kN'].to_numpy()),
        'hyb_r2': r2_score(y_true, cs['hyb_kN'].to_numpy()),
        'lambda': cs['lambda'].mean(),
    })
tabpfn_dev_summary_df = pd.DataFrame(tabpfn_dev_summary)
tabpfn_dev_summary_df.to_csv(tabpfn_out_dir / 'dev_summary.csv', index=False)

print("\n=== TabPFN Development outer-OOF (mean ± SD across shuffle seeds) ===")
for col in ['csa_rmse', 'tabpfn_rmse', 'hyb_rmse', 'csa_r2', 'tabpfn_r2', 'hyb_r2', 'lambda']:
    print(f"{col}: {tabpfn_dev_summary_df[col].mean():.4f} ± {tabpfn_dev_summary_df[col].std():.4f}")


# ## External Evaluation

# In[8]:


final_gkf = GroupKFold(n_splits=5)
final_splits = list(final_gkf.split(X_features[develop_idx], groups=groups[develop_idx]))

# Development-wide OOF (no Optuna — zero-shot)
dev_oof_kN = np.full(len(develop_idx), np.nan)
for tr_pos, va_pos in final_splits:
    tr_idx = develop_idx[tr_pos]
    va_idx = develop_idx[va_pos]
    model = fit_tabpfn(X_features[tr_idx], y_log[tr_idx].ravel())
    dev_oof_kN[va_pos] = predict_force_kN(model, X_features[va_idx], bw_mm[va_idx], d_mm[va_idx])

cs_dev = ~np.isnan(csa_kN[develop_idx])
final_lambda_tabpfn = grid_search_lambda(csa_kN[develop_idx][cs_dev], dev_oof_kN[cs_dev], Vu_kN[develop_idx][cs_dev])
print(f"\nTabPFN Final λ = {final_lambda_tabpfn:.4f}")

model_final_tabpfn = fit_tabpfn(X_features[develop_idx], y_log[develop_idx].ravel())
ext_pred_kN = predict_force_kN(model_final_tabpfn, X_features[external_idx], bw_mm[external_idx], d_mm[external_idx])

ext_rec = pd.DataFrame({
    'orig_idx': external_idx,
    'study_id': groups[external_idx],
    'vu_measured_kN': Vu_kN[external_idx],
    'csa_kN': csa_kN[external_idx],
    'tabpfn_pred_kN': ext_pred_kN,
    'lambda': final_lambda_tabpfn,
})
cs_ext = ~np.isnan(csa_kN[external_idx])
ext_rec['hyb_kN'] = np.where(cs_ext, final_lambda_tabpfn * csa_kN[external_idx] + (1 - final_lambda_tabpfn) * ext_pred_kN, np.nan)
ext_rec.to_csv(tabpfn_out_dir / 'external_predictions.csv', index=False)

ext_cs = ext_rec.dropna(subset=['csa_kN'])
y_true = ext_cs['vu_measured_kN'].to_numpy()
ext_metrics = {
    'n_common_support': len(ext_cs),
    'lambda': final_lambda_tabpfn,
    'csa_rmse': root_mean_squared_error(y_true, ext_cs['csa_kN'].to_numpy()),
    'csa_r2': r2_score(y_true, ext_cs['csa_kN'].to_numpy()),
    'tabpfn_rmse': root_mean_squared_error(y_true, ext_cs['tabpfn_pred_kN'].to_numpy()),
    'tabpfn_r2': r2_score(y_true, ext_cs['tabpfn_pred_kN'].to_numpy()),
    'hyb_rmse': root_mean_squared_error(y_true, ext_cs['hyb_kN'].to_numpy()),
    'hyb_r2': r2_score(y_true, ext_cs['hyb_kN'].to_numpy()),
}
ext_metrics_df = pd.DataFrame([ext_metrics])
ext_metrics_df.to_csv(tabpfn_out_dir / 'external_metrics.csv', index=False)

print("\n=== TabPFN External (common-support) ===")
for k, v in ext_metrics.items():
    print(f"{k}: {v:.4f}" if isinstance(v, float) else f"{k}: {v}")

print("\nTabPFN evaluation complete.")


# # Final Export

# In[9]:


specimen_table = pd.DataFrame({
    'orig_idx': np.arange(len(beam_df)),
    'study_id': beam_df['study_id'].to_numpy(),
    'year': beam_df['year'].to_numpy(),
    'partition': np.where(develop_mask, 'development', 'external'),
    'bw': beam_df['bw'].to_numpy(),
    'b': beam_df['b'].to_numpy(),
    'd': beam_df['d'].to_numpy(),
    'a/d': beam_df['a/d'].to_numpy(),
    'rho_w': beam_df['pw'].to_numpy(),
    'fc': beam_df['fc'].to_numpy(),
    'ag': beam_df['ag'].to_numpy(),
    'fy': beam_df['fy'].to_numpy(),
    'load_type': beam_df['load_type'].to_numpy(),
    'vu_measured_kN': beam_df['Vu_kN'].to_numpy(),
    'csa_kN': beam_df['csa_kN'].to_numpy(),
})
out_base = current_dir.parent / 'output' / 'Optuna-Adjusted'
specimen_table.to_csv(out_base / 'specimen_features.csv', index=False)
print(f"Specimen feature table saved to {out_base / 'specimen_features.csv'} ({len(specimen_table)} rows)")

