# Prerequisite Plan — raw → typed Parquet (once)

> **Archived historical plan (frozen 2026-12-22).** Superseded by `documents/planning/README.md`, `01-data-and-eda.md` and `02-modeling-and-evaluation.md`. Kept for history only.

Status: implemented and verified. `main_notebooks/EDA.ipynb` → `# Libraries & Preparations`
and `# Prerequisite` cells executed end-to-end; all 14 outputs verified
(`data/manifest/parquet_verification.json`, `all_passed: true`).
Decisions applied: `data/raw/others/` removed by owner (it was a CSV export of the pickle
branch); roads keep WKT + WKB; `nan`/NaN coordinates normalised to null with counts in the
manifest; year 2022 recorded as `assumed_year_verified: false`.
Scope: `main_notebooks/EDA.ipynb` → `# Libraries & Preparations` and `# Prerequisite`.

Numbers below marked *(probe)* came from read-only inspection commands run before
implementation; they are not yet artifacts and will be re-verified by the conversion
cell and recorded in `data/manifest/parquet_build.json`.

---

## 1. Scope

Convert the two data branches to typed Parquet under `data/processed/parquet/`:

| Output | Source |
|---|---|
| `delivery_{cq,hz,jl,sh,yt}.parquet` (5) | `data/raw/delivery/delivery_{city}.csv` |
| `pickup_{cq,hz,jl,sh,yt}.parquet` (5) | `data/raw/pickup/pickup_{city}.csv` |
| `roads.parquet` | `data/raw/road_network/roads.csv` (TAB-separated) |
| `delivery_five_cities.parquet` | `data/raw/data_with_trajectory_20s/delivery_five_cities.pkl` |
| `pickup_five_cities.parquet` | `data/raw/data_with_trajectory_20s/pickup_five_cities.pkl` |
| `courier_detailed_trajectory_20s.parquet` | `data/raw/data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl` |

Also written:

- `data/manifest/raw.sha256` — SHA-256 of the 14 primary raw inputs above, chunked read.
- `data/manifest/parquet_build.json` — per-output rows, schema, source SHA-256, file size,
  compression, conversion counts (NaN→null, time parse failures), library versions,
  timestamp, assumptions (`year = 2022`, `verified: no`).

Explicitly **out of scope for now** (open decision): `data/raw/others/` (3 CSVs),
`data/raw/data_with_trajectory_20s/subsets/` (3 × 100k CSVs), and all `.ipynb_checkpoints/`.
They are neither listed in `documents/planning/eda-workflow.md` nor inputs to the
14 conversions. Recorded in the manifest as excluded, not silently ignored.

Raw `data/raw/` stays read-only. No `git add` of `data/`.

---

## 2. Typed schemas

Common conventions:

- All CSV IDs: `Int32` nullable — verified maxima *(probe)*: `order_id` 6,161,997,
  `courier_id` 16,066, `aoi_id` 60,150, `region_id` 166, `aoi_type` 15 (all < 2^31).
- All timestamps: `Datetime('us')`. Source `MM-DD HH:MM:SS` prefixed with `2022-`,
  parsed with `%Y-%m-%d %H:%M:%S`. Year assumption 2022 (`verified: no`); no year boundary
  or Feb-29 occurs in either window, so durations are unaffected, but the assumption is
  recorded in the manifest.
- `city_std`: `pl.Enum(['cq', 'hz', 'jl', 'sh', 'yt'])`; original `city` / `from_city_name`
  kept as Utf8 for traceability. Maps:
  - English CSV: `Chongqing→cq, Hangzhou→hz, Jilin→jl, Shanghai→sh, Yantai→yt`
  - Chinese pickle/roads: `重庆市→cq, 杭州市→hz, 吉林市→jl, 上海市→sh, 烟台市→yt`
- Missing numeric values: Polars `null`. Literal `"nan"` tokens in CSV coordinates
  (`delivery_jl.csv` 955 rows and `delivery_yt.csv` 2,422 rows, in `accept_gps_lng`/`lat`,
  *(probe)*) and pandas float `NaN` in pickles are converted to `null`; the exact count per
  column is recorded in `parquet_build.json` so Layer 2 sees true missingness. No rows dropped.
- Float coordinates: `Float64`, branch-specific CRS kept unchanged; `0.0` stays `0.0`
  (invalid, not missing — Layer 2 rule).
- Compression: `zstd`; row groups default unless trajectory memory policy requires batching.

### 2.1 CSV branch — delivery (17 source cols + `city_std`)

`order_id Int32, region_id Int32, city Utf8, courier_id Int32, lng Float64, lat Float64,
aoi_id Int32, aoi_type Int32, accept_time Datetime, accept_gps_time Datetime,
accept_gps_lng Float64, accept_gps_lat Float64, delivery_time Datetime,
delivery_gps_time Datetime, delivery_gps_lng Float64, delivery_gps_lat Float64,
ds Utf8, city_std Enum`

### 2.2 CSV branch — pickup (19 source cols + `city_std`)

`order_id Int32, region_id Int32, city Utf8, courier_id Int32, accept_time Datetime,
time_window_start Datetime, time_window_end Datetime, lng Float64, lat Float64,
aoi_id Int32, aoi_type Int32, pickup_time Datetime, pickup_gps_time Datetime,
pickup_gps_lng Float64, pickup_gps_lat Float64, accept_gps_time Datetime,
accept_gps_lng Float64, accept_gps_lat Float64, ds Utf8, city_std Enum`

Critical read override: `ds` as `pl.Utf8` (default inference reads Int64 and drops the
leading zero), explicit overrides for every column, `infer_schema_length=0`.
`.nan` tokens are parsed into Float64 NaN by Polars, then normalized to null.

### 2.3 Roads (12 source cols + `city_std`, `geometry_wkb`, `length_m`)

`osm_id Int64, code Int32, fclass Utf8, name Utf8 nullable, ref Utf8 nullable,
oneway Utf8, maxspeed Int32 nullable, layer Int32, bridge Utf8, tunnel Utf8, city Utf8,
city_std Enum, geometry Utf8 (WKT retained), geometry_wkb Binary, length_m Float64`

- Read with `separator='\t'`; 531,280 rows; `osm_id` unique *(probe)*.
- `maxspeed`: `0` → `null` (524,280 rows become null); non-zero values preserved.
- Geometry: parse both WKT variants — 530,998 `LINESTRING`, 282 `MULTILINESTRING`
  (2–15 parts) *(probe)*. Uses `shapely` 2.2.0 + `geopandas` 1.2.1 + `pyproj` 3.7.2
  (now installed; probed: 531,280 geometries parsed in ~2.5 s, 0 invalid, types 1/5 only).
  - `shapely.from_wkt` on the WKT column → `shapely.to_wkb` (ISO WKB, `hex=False`) →
    Polars `Binary` column `geometry_wkb`.
  - `length_m`: `shapely.length` of the parsed geometry — planar Euclidean length in the
    stored EPSG:3857 metres (MultiLineString parts summed automatically). Probe range
    0.063–89,953 m. No geodesic conversion, no reprojection at Prerequisite.
  - `pyproj` is available for later layers (e.g. CSV degrees → EPSG:3857), but branch
    CRS stays untouched here.
  - Any parse failure/None geometry stops the conversion with a clear error; no silent
    drops. Assert parsed count == 531,280 and `is_valid` all true.
- WKT is retained alongside WKB; if storage is a concern, WKB-only is the alternative
  (see open decisions).

### 2.4 Pickle branch — delivery (`delivery_five_cities.pkl`, 934,299 × 15)

`order_id Utf8, from_dipan_id Utf8, from_city_name Utf8, delivery_user_id Utf8,
poi_lng Float64, poi_lat Float64, aoi_id Utf8, typecode Utf8 nullable,
receipt_time Datetime, receipt_lng Float64, receipt_lat Float64,
sign_time Datetime, sign_lng Float64 nullable, sign_lat Float64 nullable,
ds Int32, city_std Enum`

Known-but-preserved facts *(probe)*: only 3 cities (杭州/上海/重庆) despite the filename;
`typecode` null 1,237; `sign_time` non-null on every row while `sign_lng`/`sign_lat` are
all null. Do not "fix" or drop in Prerequisite; record in manifest for Layer 2.

### 2.5 Pickle branch — pickup (`pickup_five_cities.pkl`, 1,123,309 × 19)

`order_id Utf8, from_dipan_id Utf8, from_city_name Utf8, delivery_user_id Utf8,
accept_time Datetime, book_start_time Datetime, expect_got_time Datetime,
poi_lng Float64, poi_lat Float64, aoi_id Utf8, typecode Utf8,
got_time Datetime, got_gps_time Datetime nullable,
got_gps_lng Float64 nullable, got_gps_lat Float64 nullable,
accept_gps_time Datetime nullable, accept_gps_lng Float64 nullable,
accept_gps_lat Float64 nullable, ds Int32, city_std Enum`

Known-but-preserved facts *(probe)*: `got_gps_time` null 980,605; `accept_gps_time`
null 1,099,502 but non-null 23,807 while `accept_gps_lng`/`lat` are null for all
1,123,309 rows. Record, do not address here.

### 2.6 Pickle branch — trajectory (`courier_detailed_trajectory_20s.pkl`, 51,122,257 × 5)

`ds Int32, postman_id Utf8, gps_time Datetime, lat Float64, lng Float64`

All columns non-null *(probe)*; `postman_id` 2,076 distinct; `ds` 321–420 (31 days).
This is the only conversion with real memory pressure — see §5.

---

## 3. Notebook implementation

Fill the existing empty `# Libraries & Preparations` and `# Prerequisite` cells in
`main_notebooks/EDA.ipynb`; do not create scripts. Proposed cell groups under
`# Prerequisite` (one step each, explicit code, paths via `Path.cwd()`):

1. **Prerequisite markdown** — scope, outputs, assumptions, excluded sources.
2. **Imports, constants, schemas** — `ROOT = Path.cwd().parent` if notebook runs from
   `main_notebooks/` (the sample style uses `Path.cwd()`; determine cwd convention and
   assert the raw path exists), paths, city maps, explicit schema dicts, `YEAR = 2022`.
3. **Helpers** — `parse_event_time(col)`, `city_to_std(col, mapping)`,
   `parse_wkt_geometry(wkt) -> (wkb_bytes, length_m)`, `nan_to_null(col)`,
   `sha256_file(path)`.
4. **CSV branch** — for each city and dataset (`delivery`, `pickup`): `pl.scan_csv(...,
   separator=',', schema_overrides=..., infer_schema_length=0)` → apply NaN→null, time
   parse (`strict=True`, assert null count unchanged), city_std → `sink_parquet` into
   `data/processed/parquet/`. Print/write one summary row per file.
5. **Roads** — `pl.read_csv(separator='\t', schema_overrides=...)` → maxspeed 0→null,
   city_std, Python geometry parse to WKB + `length_m` → write `roads.parquet`; assert
   531,280 rows and 0 parse failures.
6. **Pickle event tables** — `pd.read_pickle` → Polars with explicit dtypes, NaN→null,
   parse timestamps, add city_std → write two Parquet files.
7. **Trajectory** — memory-conscious conversion (§5) → write
   `courier_detailed_trajectory_20s.parquet`.
8. **Manifest** — compute `raw.sha256` for the 14 inputs; write
   `data/manifest/parquet_build.json` with rows, schema, source hash, file size, counts,
   library versions, assumptions.
9. **Verification cell** — read back Parquet metadata (not full data) and assert:
   row counts (`delivery` 4,514,661; `pickup` 6,136,147; `roads` 531,280; pickle
   delivery 934,299; pickle pickup 1,123,309; trajectory 51,122,257), `ds` CSV 4-char
   string `'0501'`–`'1031'`, pickle `ds` 321–420, `roads.maxspeed` null count 524,280,
   no NaN left in coordinate columns, every expected column/dtype present.

No later layer is started until this verification passes and the owner signs off.

---

## 4. Verification criteria (gate for Prerequisite)

- All 14 Parquet files exist, non-empty, readable with `pl.scan_parquet`.
- Row counts equal the raw source counts exactly.
- Schema and dtypes match §2 (including `ds` CSV Utf8 preserving leading zeros).
- Time parse: `parsed.null_count() == source.null_count()` for every time column.
- NaN→null counts equal source NaN counts; no numeric NaN remains.
- Roads: 531,280 rows, 531,280 WKB geometries, `length_m` finite and ≥ 0, `maxspeed`
  zeros → null exactly 524,280.
- `raw.sha256` has 14 lines and matches recomputed hashes.
- `parquet_build.json` exists and lists every output with source SHA-256.
- Raw inputs untouched: SHA-256 unchanged after conversion.

---

## 5. Memory, time, and risk notes

- **Trajectory pickle (51.1 M rows, 2.2 GB file, ~35 s load)** is the main risk. The
  pandas frame holds 51 M Python strings; a direct `pl.from_pandas` + parse can spike
  memory. Approach: load with `pd.read_pickle`, convert column-by-column to Arrow,
  parse `gps_time` with Arrow/Polars in slices, write Parquet with
  `pyarrow.parquet.ParquetWriter` in row-group batches (e.g. 5 M rows), releasing pandas
  columns as each is converted. Run in background; do not run interactively.
- **Roads geometry parse** (~5.2 M vertices, 204 MB WKT) now via vectorized `shapely.from_wkt`
  (~2.5 s for all 531,280 rows in the probe); no background run strictly required, but
  keep it as its own cell so failures stay isolated. Verify parse count and `is_valid`.
- **CSV branch** fits comfortably; use lazy `sink_parquet` per file to avoid loading all
  ten files at once.
- **Geometry stack available:** `shapely` 2.2.0, `geopandas` 1.2.1, `pyproj` 3.7.2;
  `duckdb` still absent. Shapely is vectorized/C-backed, so roads parsing is seconds,
  not minutes. No CRS reprojection or geodesic lengths in Prerequisite.
- Polars Enum Parquet roundtrip was verified in the sandbox *(probe)*.
- Tool constraint: multiline shell commands are blocked; notebook code lives in the
  notebook, and any one-off probe is a single-line command.

---

## 6. Decisions requested from owner

1. **`data/raw/others/` and `subsets/`** — exclude from Prerequisite (recommended; keeps
   the workflow's 14-input scope) or convert `others/` now as additional Parquet files?
2. **Roads geometry storage** — keep WKT + WKB (recommended: downstream parsing works
   without shapely) or WKB only?
3. **NaN handling** — normalize CSV `"nan"` and pickle NaN coordinates to `null`, with
   counts in the manifest (recommended), or preserve NaN in Parquet?
4. **Year assumption** — 2022 recorded as `verified: no` in the manifest (recommended;
   no year boundary in either window). OK to proceed with that label?
