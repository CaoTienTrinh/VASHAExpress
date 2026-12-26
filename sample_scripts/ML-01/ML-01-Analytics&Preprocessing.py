#!/usr/bin/env python
# coding: utf-8

# In[1]:


from pathlib import Path
import pandas as pd
import polars as pl
import numpy as np
import dask.dataframe as dd
import dask
import matplotlib.pyplot as plt
import seaborn as sns
import dask.array as da


# In[2]:


NOTEBOOK_DIR = Path.cwd()
# UPDATE: notebooks moved to main_notebooks/ML-01/, so ROOT is two levels up.
ROOT = NOTEBOOK_DIR.parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
PARQUET_DIR = PROCESSED_DIR / "parquet"
MANIFEST_DIR = ROOT / "data" / "manifest"

DATA = RAW_DIR / "modeling_datasets" / "ml01_delivery_duration.parquet"


# ## ML-01

# In[3]:


meta = pd.read_csv(RAW_DIR / "modeling_datasets" / "ML-01_features.csv")

FEATURE_LABELS = {
    "order_id": "Order ID",
    "ds": "Task Date (DS)",
    "city_std": "City",
    "courier_id": "Courier ID",
    "aoi_id": "AoI ID",
    "aoi_type": "AoI Type",
    "region_id": "Region ID",
    "lng": "Stop Longitude",
    "lat": "Stop Latitude",
    "dist_km": "Accept-to-Stop Distance (km)",
    "bearing_deg": "Accept-to-Stop Bearing (deg)",
    "bearing_sin": "Bearing Sine",
    "bearing_cos": "Bearing Cosine",
    "accept_time": "Accept Time",
    "accept_gps_lng": "Accept GPS Longitude",
    "accept_gps_lat": "Accept GPS Latitude",
    "duration_min": "Delivery Duration",
    "flag_zero_duration": "Zero-Duration Flag",
    "flag_negative_duration": "Negative-Duration Flag",
    "flag_rollover": "Rollover Flag",
    "flag_accept_after_ds_day": "Accept After Task Date Flag",
    "split": "Split",
    "city": "City (Raw)",
    "delivery_time": "Delivery Time",
    "delivery_gps_time": "Delivery GPS Time",
    "delivery_gps_lng": "Delivery GPS Longitude",
    "delivery_gps_lat": "Delivery GPS Latitude",
}

id_cols = meta[meta["role"] == "identifier"]["field"].to_list()

feature_cols = meta[meta["role"] == "feature"]["field"].to_list()

target_cols = meta[meta["role"] == "target"]["field"].to_list()

split_cols = meta[meta["role"] == "split"]["field"].to_list()

print("ID columns:", id_cols)
print("\nFeature columns:", feature_cols)
print("\nTarget column:", target_cols)

raw_df = dd.read_parquet(DATA, columns=feature_cols+target_cols, blocksize=40)

df = (
    raw_df.copy()
    .dropna()
    .drop_duplicates()
    .query("duration_min > 0 and duration_min < 3406")
    .query("(-90 <= lat <= 90) and (-180 <= lng <= 180)")
    .query("(-90 <= accept_gps_lat <= 90) and (-180 <= accept_gps_lng <= 180)")
    .sort_values(by="accept_time")
    .reset_index(drop=True)
)

df["accept_time_utc"] = dd.to_datetime(df["accept_time"], utc=True)


# In[4]:


df["coords_ok"] = df["lat"].between(-90, 90) & df["lng"].between(-180, 180)

df["null_island"] = (df["lat"].abs() < 1e-6) & (df["lng"].abs() < 1e-6)

def _swap_if_needed(partition):
    """Runs on each pandas partition locally."""
    swapped = (
        ~partition["lat"].between(-90, 90)
        & partition["lat"].between(-180, 180)
        & partition["lng"].between(-90, 90)
    )
    partition.loc[swapped, ["lng", "lat"]] = partition.loc[swapped, ["lat", "lng"]].to_numpy()
    return partition

df = df.map_partitions(_swap_if_needed)

df = df[~df["coords_ok"].isin([False])]
df = df[~df["null_island"].isin([True])]


# In[5]:


# Statistics
df_short = df.drop(columns=["city_std", "accept_time_utc", "accept_time", "accept_gps_time", "coords_ok", "null_island"])

statistics, null, skew, kurt = dask.compute(
    df_short.describe(exclude=["datetime64[ns, UTC]", "category", "datetime64"]).round(2),
    df_short.isna().sum(),
    df_short.skew(numeric_only=True).round(2),
    df_short.kurt(numeric_only=True).round(2)
)

statistics = statistics.T
statistics["null"] = null
statistics["skewness"] = skew
statistics["kurtosis"] = kurt
statistics = statistics.rename(index=FEATURE_LABELS)

unique_courier, unique_aoi, unique_region, total_record = dask.compute(
    df_short['courier_id'].unique().count(),
    df_short['aoi_id'].unique().count(),
    df_short['region_id'].unique().count(),
    df_short['courier_id'].count()
)

print("ID INFORMATION:")
print(f"Unique courier: {unique_courier} / {total_record} ({round(unique_courier/total_record*100, 3)}%)")
print(f"Unique AoI: {unique_aoi} / {total_record} ({round(unique_aoi/total_record*100, 3)}%)")
print(f"Unique region: {unique_region} / {total_record} ({round(unique_region/total_record*100, 3)}%)") 

print("\nSTATISTICS:")
print(statistics)


# In[5]:


def add_geo_columns(part):
    a_lat = np.radians(part['accept_gps_lat'].values)
    a_lon = np.radians(part['accept_gps_lng'].values)
    s_lat = np.radians(part['lat'].values)
    s_lon = np.radians(part['lng'].values)

    d_lat = s_lat - a_lat
    d_lon = s_lon - a_lon

    a = np.sin(d_lat/2)**2 + np.cos(a_lat)*np.cos(s_lat)*np.sin(d_lon/2)**2
    y = np.sin(d_lon) * np.cos(s_lat)
    x = np.cos(a_lat)*np.sin(s_lat) - np.sin(a_lat)*np.cos(s_lat)*np.cos(d_lon)

    part = part.copy()
    part['dist_km'] = 6371 * 2 * np.arcsin(np.sqrt(a))
    part['bearing_deg'] = (np.degrees(np.arctan2(y, x)) + 360) % 360
    br = np.radians(part['bearing_deg'])
    part['bearing_sin'] = np.sin(br)
    part['bearing_cos'] = np.cos(br)
    return part

df = df.map_partitions(add_geo_columns)


# In[6]:


def time_breakdown(part):
    minute = part["accept_time_utc"].dt.minute.values
    hour = part["accept_time_utc"].dt.hour.values
    day_of_week = part["accept_time_utc"].dt.dayofweek.values
    month = part["accept_time_utc"].dt.month.values
    part["is_weekday"] = part["accept_time_utc"].dt.dayofweek < 5

    part['min_sin'] = da.sin(2 * da.pi * minute / 60)
    part['min_cos'] = da.cos(2 * da.pi * minute / 60)

    part['hour_sin'] = da.sin(2 * da.pi * hour / 24)
    part['hour_cos'] = da.cos(2 * da.pi * hour / 24)

    part['day_of_week_sin'] = da.sin(2 * da.pi * day_of_week / 7)
    part['day_of_week_cos'] = da.cos(2 * da.pi * day_of_week / 7)

    part["month_sin"] = da.sin(2 * da.pi * month / 12)
    part["month_cos"] = da.cos(2 * da.pi * month / 12)
    part["month"] = month
    return part

df = df.map_partitions(time_breakdown)

df = df.drop(columns=["lng", "lat","accept_gps_lng", "accept_gps_lat", "accept_time_utc", 
                      "coords_ok", "null_island", "accept_gps_time", "accept_time"])


# In[7]:


aoi_type, aoi_id, region_id, courier_id = dask.compute(
    df["aoi_type"].value_counts().count(),
    df["aoi_id"].value_counts().count(),
    df["region_id"].value_counts().count(),
    df["courier_id"].value_counts().count()
)

print("Number of AOI type:", aoi_type)
print("Number of AOI ID:", aoi_id)
print("Number of Region ID:", region_id)
print("Number of Courior ID:", courier_id)


# In[8]:


modeling = df[df["month"] < 10].compute().reset_index(drop=True)
external = df[df["month"] >= 10].compute().reset_index(drop=True)
# UPDATE: reset index after compute (Dask resets per partition) and assert it is unique.
assert modeling.index.is_unique
assert external.index.is_unique
modeling.to_parquet(PROCESSED_DIR / "ML-01" / "modeling.parquet", index=False)
external.to_parquet(PROCESSED_DIR / "ML-01" / "external.parquet", index=False)


# # Visualization

# In[9]:


PLOTS_DIR = PROCESSED_DIR / "eda" / "plots"
PLOTS_DIR.mkdir(parents=True, exist_ok=True)
PLOT_PATH = PLOTS_DIR / "ml01_duration_distribution.png"

SAMPLE_ROWS = 100_000
X_MAX = 600 
total_rows = int(df.shape[0].compute())
sample_frac = min(1.0, SAMPLE_ROWS / total_rows)
duration_sample = df[["duration_min"]].sample(frac=sample_frac, random_state=42).compute()
duration_sample = duration_sample[duration_sample["duration_min"] <= X_MAX]
print(f"sampled {len(duration_sample)} of {total_rows} rows ({sample_frac:.2%}); plotting 0-{X_MAX} min")

sns.set_theme(style="whitegrid", font_scale=1.1)
plt.rcParams['font.family'] = 'serif'
plt.rcParams['font.serif'] = ['Liberation Serif', 'Nimbus Roman', 'Times New Roman']
plt.rcParams['mathtext.fontset'] = 'stix'

# Visualizing the main plot
fig, ax = plt.subplots(figsize=(8, 6))
sns.histplot(
    edgecolor='black',
    color='#6F84ED',
    stat='density',
    bins=25,
    data=duration_sample,
    x='duration_min',
    log_scale=False
)
sns.kdeplot(
    ax=ax,
    data=duration_sample['duration_min'],
    color='black',
    linestyle='-',
    linewidth=1.5,
    label='Delivery Duration KDE',
)
ax.legend(loc='upper right', frameon=True, fontsize=10)
ax.set_title("Sample Target Distribution (~97%)", fontsize=13, fontweight='bold')
ax.set_xlabel("Delivery Duration (minutes)", fontsize=12)
ax.set_ylabel("Probability Density", fontsize=12)
ax.set_xlim(0, X_MAX)
ax.set_ylim(0, 0.007)

for right_spine in ax.spines.values():
    right_spine.set_visible(True)
    right_spine.set_color('black')
    right_spine.set_linewidth(1.0)

# plt.savefig(PLOT_PATH, dpi=300, bbox_inches='tight')
plt.tight_layout()
plt.show()


# In[11]:


sns.set_theme(style="whitegrid", font_scale=1.1)
plt.rcParams['font.family'] = 'serif'
plt.rcParams['font.serif'] = ['Liberation Serif', 'Nimbus Roman', 'Times New Roman']
plt.rcParams['mathtext.fontset'] = 'stix'

# Visualizing the main plot
fig, ax = plt.subplots(figsize=(8, 6))
sns.histplot(
    edgecolor='black',
    color='#6F84ED',
    stat='density',
    bins=25,
    data=duration_sample,
    x='duration_min',
    log_scale=True
)
sns.kdeplot(
    ax=ax,
    data=duration_sample['duration_min'],
    color='black',
    linestyle='-',
    linewidth=1.5,
    label='Delivery Duration KDE',
)
ax.legend(loc='upper right', frameon=True, fontsize=10)
ax.set_title("Sample Target Distribution (~97%)", fontsize=13, fontweight='bold')
ax.set_xlabel("Delivery Duration (Log Scale)", fontsize=12)
ax.set_ylabel("Probability Density", fontsize=12)
# ax.set_xlim(0, X_MAX)
# ax.set_ylim(0, 0.007)

for right_spine in ax.spines.values():
    right_spine.set_visible(True)
    right_spine.set_color('black')
    right_spine.set_linewidth(1.0)

plt.tight_layout()
plt.show()


# In[16]:


PLOT_PATH = PLOTS_DIR / "ml01_spearman_heatmap.png"

# Correlate numeric features only; sample to keep the rank-correlation matrix memory-safe.
CORR_SAMPLE_ROWS = 100_000
NON_NUMERIC_COLS = ["city_std", "accept_time", "accept_gps_time", "courier_id", "aoi_id", "region_id"]
corr_cols = [column for column in df.columns if column not in NON_NUMERIC_COLS]
total_rows = int(df.shape[0].compute())
corr_frac = min(1.0, CORR_SAMPLE_ROWS / total_rows)
corr_sample = df[corr_cols].sample(frac=corr_frac, random_state=42).compute()
print(f"spearman on {len(corr_sample)} of {total_rows} rows ({corr_frac:.2%}), {len(corr_cols)} columns")

sns.set_theme(style="white", font_scale=1.1)
plt.rcParams['font.family'] = 'serif'
plt.rcParams['font.serif'] = ['Liberation Serif', 'Nimbus Roman', 'Times New Roman']
plt.rcParams['mathtext.fontset'] = 'stix'

corr_spearman = corr_sample.corr(method='spearman')
corr_spearman = corr_spearman.rename(index=FEATURE_LABELS, columns=FEATURE_LABELS)
mask = np.triu(np.ones_like(corr_spearman, dtype=bool))

fig, ax = plt.subplots(figsize=(9, 9))

sns.heatmap(
    corr_spearman,
    annot=True,
    fmt=".2f",
    cmap='magma',
    center=0,
    vmin=-1,
    vmax=1,
    mask=mask,
    square=True,
    linewidths=0.5,
    linecolor='#f0f0f0',
    annot_kws={"size": 11, "weight": 'medium'},
    cbar_kws={
        'label': 'Spearman Correlation',
        'shrink': 0.58,
        'aspect': 25
    },
    ax=ax
)

cbar_ax = fig.axes[-1]
cbar_ax.yaxis.label.set_weight('bold')
cbar_ax.yaxis.label.set_size(13)
cbar_ax.tick_params(labelsize=11)

plt.xticks(rotation=50, ha='right', fontsize=12)
plt.yticks(rotation=0, ha='right', fontsize=12)

sns.despine(left=True, bottom=True)
plt.tight_layout()
plt.savefig(PLOT_PATH, dpi=300, bbox_inches='tight')
plt.show()


# In[17]:


PLOT_PATH = PLOTS_DIR / "ml01_pearson_heatmap.png"

# Correlate numeric features only; sample to keep the rank-correlation matrix memory-safe.
CORR_SAMPLE_ROWS = 100_000
NON_NUMERIC_COLS = ["city_std", "accept_time", "accept_gps_time", "courier_id", "aoi_id", "region_id"]
corr_cols = [column for column in df.columns if column not in NON_NUMERIC_COLS]
total_rows = int(df.shape[0].compute())
corr_frac = min(1.0, CORR_SAMPLE_ROWS / total_rows)
corr_sample = df[corr_cols].sample(frac=corr_frac, random_state=42).compute()
print(f"spearman on {len(corr_sample)} of {total_rows} rows ({corr_frac:.2%}), {len(corr_cols)} columns")

sns.set_theme(style="white", font_scale=1.1)
plt.rcParams['font.family'] = 'serif'
plt.rcParams['font.serif'] = ['Liberation Serif', 'Nimbus Roman', 'Times New Roman']
plt.rcParams['mathtext.fontset'] = 'stix'

corr_spearman = corr_sample.corr(method='pearson')
corr_spearman = corr_spearman.rename(index=FEATURE_LABELS, columns=FEATURE_LABELS)
mask = np.triu(np.ones_like(corr_spearman, dtype=bool))

fig, ax = plt.subplots(figsize=(9, 9))

sns.heatmap(
    corr_spearman,
    annot=True,
    fmt=".2f",
    cmap='viridis',
    center=0,
    vmin=-1,
    vmax=1,
    mask=mask,
    square=True,
    linewidths=0.5,
    linecolor='#f0f0f0',
    annot_kws={"size": 11, "weight": 'medium'},
    cbar_kws={
        'label': 'Pearson Correlation',
        'shrink': 0.58,
        'aspect': 25
    },
    ax=ax
)

cbar_ax = fig.axes[-1]
cbar_ax.yaxis.label.set_weight('bold')
cbar_ax.yaxis.label.set_size(13)
cbar_ax.tick_params(labelsize=11)

plt.xticks(rotation=50, ha='right', fontsize=12)
plt.yticks(rotation=0, ha='right', fontsize=12)

sns.despine(left=True, bottom=True)
plt.tight_layout()
plt.savefig(PLOT_PATH, dpi=300, bbox_inches='tight')
plt.show()

