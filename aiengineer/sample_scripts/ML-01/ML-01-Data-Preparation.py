#!/usr/bin/env python
# coding: utf-8

# In[1]:


from sklearn.preprocessing import OneHotEncoder, TargetEncoder, StandardScaler
from sklearn.model_selection import (   
    train_test_split,  
    KFold,
)
import pickle
from pathlib import Path
import pandas as pd
import numpy as np
import gc
import dask
import random
import dask.array as da
import dask.dataframe as dd


# In[2]:


NOTEBOOK_DIR = Path.cwd().parent
ROOT = NOTEBOOK_DIR.parent
MODELING_DATA = ROOT / "data" / "processed" / "ML-01" / "modeling.parquet"
EXTERNAL_DATA = ROOT / "data" / "processed" / "ML-01" / "external.parquet"

COLUMNS = [
    'city_std', 'courier_id', 'aoi_id','aoi_type', 'region_id',
    'duration_min', 'dist_km', 'bearing_deg', 'bearing_sin', 
    'bearing_cos', 'is_weekday', 'min_sin', 'min_cos', 'hour_sin', 
    'hour_cos', 'day_of_week_sin', 'day_of_week_cos', 'month_sin',
    'month_cos'
]

ONEHOT_COLUMS = ['aoi_type', 'city_std']
TARGET_ENC_COLUMNS = ['aoi_id', 'region_id', 'courier_id']
TRANSFORM_COLUMNS = ['dist_km']

INNER_SEED = 42
EXTERNAL_SEED = 21


# In[3]:


modeling_df = dd.read_parquet(MODELING_DATA, columns=COLUMNS, blocksize=40)
external_df = dd.read_parquet(EXTERNAL_DATA, columns=COLUMNS, blocksize=40)

X_modeling, y_modeling, X_external, y_external = dask.compute(
    modeling_df.drop(columns="duration_min"),
    da.log1p(modeling_df[["duration_min"]]),
    external_df.drop(columns="duration_min"),
    da.log1p(external_df[["duration_min"]])
)

# UPDATE: reset index after compute (Dask resets per partition) so split labels are unique.
X_modeling = X_modeling.reset_index(drop=True)
y_modeling = y_modeling.reset_index(drop=True)
X_external = X_external.reset_index(drop=True)
y_external = y_external.reset_index(drop=True)
assert X_modeling.index.is_unique and X_external.index.is_unique

splits = {'folds': {}, 'outer': {}}

X_temp, X_holdout_test, y_temp, y_holdout_test = train_test_split(
    X_modeling, y_modeling, test_size=0.2, random_state=EXTERNAL_SEED,
)

X_train, X_validate, y_train, y_validate = train_test_split(
        X_temp, y_temp, test_size=0.2, random_state=EXTERNAL_SEED,
)

# UPDATE: frames are reloaded from Parquet; the pickle keeps positions only.
splits['folds'] = {'fold_splits': {}}

X_train = X_train.copy()
X_validate = X_validate.copy()
X_test = X_holdout_test.copy()
X_external = X_external.copy()


# In[4]:


X_kfold_train = X_train.copy()
kf = KFold(n_splits=7, shuffle=True, random_state=EXTERNAL_SEED)
for fold, (train_index, test_index) in enumerate(kf.split(X_kfold_train)):
    X_train_fold = X_kfold_train.iloc[train_index].copy()
    y_train_fold = y_train.iloc[train_index].values.ravel()

    X_validation_fold = X_kfold_train.iloc[test_index].copy()
    y_validation_fold = y_train.iloc[test_index].values.ravel()

    inner_target_encoder = TargetEncoder(smooth="auto", cv=5)
    train_encoded_cols = inner_target_encoder.fit(X_train_fold[TARGET_ENC_COLUMNS], y_train_fold)

    inner_ohe_encoder = OneHotEncoder(sparse_output=False, handle_unknown='ignore')
    train_ohe_cols =  inner_ohe_encoder.fit(X_train_fold[ONEHOT_COLUMS])

    X_inner_scaler = StandardScaler()
    X_inner_scaler.fit(X_train_fold[TRANSFORM_COLUMNS])

    # UPDATE: store fold positions into X_raw (int32) instead of row labels.
    splits['folds']['fold_splits'][fold+1] = {
        'train_set': {
            'position': train_index.astype(np.int32)
        },      
        'validation_set': {
            'position': test_index.astype(np.int32)
        },
        'target_encoder': inner_target_encoder,
        'onehot_encoder': inner_ohe_encoder,
        'X_scaler': X_inner_scaler
    }


# In[5]:


outer_target_encoder = TargetEncoder(smooth="auto", cv=5)
train_encoded = outer_target_encoder.fit(X_train[TARGET_ENC_COLUMNS], y_train.values.ravel())

outer_ohe_encoder = OneHotEncoder(sparse_output=False, handle_unknown='ignore')
train_ohe_encoded = outer_ohe_encoder.fit(X_train[ONEHOT_COLUMS])

X_outer_scaler = StandardScaler()
X_outer_scaler.fit(X_train[TRANSFORM_COLUMNS])


# In[6]:


# UPDATE: store positions instead of frames; frames reload from Parquet.
splits['outer'] = {
    'train': {'position': X_train.index.to_numpy().astype(np.int32)},
    'validate': {'position': X_validate.index.to_numpy().astype(np.int32)},
    'test': {'position': X_test.index.to_numpy().astype(np.int32)},
    'external': {'position': X_external.index.to_numpy().astype(np.int32)},
    'target_encoder': outer_target_encoder,
    'onehot_encoder': outer_ohe_encoder,
    'X_scaler': X_outer_scaler
}

# UPDATE: metadata needed to reload frames from Parquet.
splits['meta'] = {
    'columns': X_modeling.columns.tolist(),
    'modeling_path': 'data/processed/ML-01/modeling.parquet',
    'external_path': 'data/processed/ML-01/external.parquet',
    'target': 'duration_min',
    'target_transform': 'log1p',
}

print("Training ratio:", len(splits['outer']['train']['position']) / len(X_modeling) * 100)
print("Validation ratio:", len(splits['outer']['validate']['position']) / len(X_modeling) * 100)
print("Test ratio:", len(splits['outer']['test']['position']) / len(X_modeling) * 100)
print("External ratio:", len(splits['outer']['external']['position']) / (len(modeling_df) + len(external_df)) * 100)


# In[7]:


with open(ROOT / "data" / "processed" / "ML-01" / "ml01_processed.pkl", "wb") as f:
    pickle.dump(splits, f)

