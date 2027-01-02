#!/usr/bin/env python
# coding: utf-8

# ## Initial Preparation

# ### Import & Variables

# In[1]:


import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
import pytorch_lightning as pl
from pytorch_lightning.callbacks import EarlyStopping, ModelCheckpoint
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from typing import Union
from pathlib import Path
import pandas as pd
import numpy as np
import logging
import optuna
import pickle
import random
import time
import os
import gc

import warnings
warnings.filterwarnings("ignore", category=UserWarning)


# In[16]:


project_root = Path(os.environ.get('ML-01', Path.cwd().parent.parent)).resolve()
data_path = project_root / "data" / "processed" / "ML-01" / "ml01_processed.pkl"

with open(data_path, 'rb') as file:
    splits = pickle.load(file)

output_dir = project_root / "output" / "PANN"

cuda_available = torch.cuda.is_available()
device = torch.device("cuda" if cuda_available else "cpu")
print(f"Device: {device}")

def seed_everything(seed: int = 7):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False

N_TRIALS = 30
EPOCHS = 50

ONEHOT_COLUMS = ['aoi_type', 'city_std']
TARGET_ENC_COLUMNS = ['aoi_id', 'region_id', 'courier_id']
TRANSFORM_COLUMNS = ['dist_km']

INNER_SEED = 42
EXTERNAL_SEED = 21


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


# In[19]:


def _build_fold(splits: dict, fold_id: int, part: str) -> Union[pd.DataFrame, np.ndarray]:
    # part is 'train' or 'validation'
    X_raw = splits['folds']['X_raw']
    y_raw = splits['folds']['y_raw']
    fold  = splits['folds']['fold_splits'][fold_id]

    idx = fold[part]['index']
    target_encoder = fold['target_encoder']
    ohe_encoder = fold['onehot_encoder']
    scaler  = fold['X_scaler']

    X_fold = X_raw.loc[idx]
    y_fold = y_raw.loc[idx].values.ravel()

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
        ohe_encoder.get_feature_names_out(ONEHOT_COLUMS),
        index=X_fold.index,
    )
    X_fold = pd.concat([X_fold.drop(ONEHOT_COLUMS, axis=1), ohe_enc_df], axis=1)

    X_fold[TRANSFORM_COLUMNS] = scaler.transform(X_fold[TRANSFORM_COLUMNS])
    return X_fold, y_fold


# ### Dataset initialization

# In[4]:


class ML01Dataset(Dataset):
    def __init__(self, features, labels):
        self.X = torch.tensor(features, dtype=torch.float32)
        self.y = torch.tensor(labels, dtype=torch.float32).view(-1, 1)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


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


# In[8]:


class PANNModule(pl.LightningModule):
    def __init__(self, input_size=64, hidden_sizes=[32, 128], dropout=0.1, residual_activation='ReLU',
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
            nn.Linear(64, 2),
        ))
        self.network = nn.Sequential(*layers)

    def forward(self, x):
        x = self.network(x)
        mu = x[:, 0:1]
        sigma = F.softplus(x[:, 1:2]) + 1e-3
        return mu, sigma

    @staticmethod
    def nll_loss(mu, sigma, y):
        return torch.mean(0.5 * torch.log(2 * torch.pi) + torch.log(sigma) + 0.5 * ((y - mu) / sigma) ** 2)

    def _step(self, batch):
        X, y = batch
        y = y.view(-1, 1)
        mu, sigma = self(X)
        return self.nll_loss(mu, sigma, y), mu, sigma, y

    def training_step(self, batch, batch_idx):
        loss, _, _, _ = self._step(batch)
        self.log('train_loss', loss, on_step=False, on_epoch=True,
                 batch_size=batch[0].shape[0])
        return loss

    def validation_step(self, batch, batch_idx):
        loss, mu, sigma, y = self._step(batch)
        self.log('val_loss', loss, on_epoch=True, prog_bar=True,
                 batch_size=batch[0].shape[0])
        self.log('val_rmse', torch.sqrt(torch.mean((y - mu) ** 2)),
                 on_epoch=True, batch_size=batch[0].shape[0])
        return loss

    def configure_optimizers(self):
        opt_cls = (torch.optim.AdamW if self.optimizer_name == 'AdamW'
                   else torch.optim.Adam)
        return opt_cls(self.parameters(), lr=self.lr, weight_decay=self.weight_decay)


# ### Training & Evaluation loop

# In[18]:


_build_fold(splits, 1, 'train_set')


# In[13]:


splits['folds']['fold_splits'][1]['train_set'].keys()


# ### Optuna optimization
