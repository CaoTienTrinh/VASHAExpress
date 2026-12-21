# VASHAExpress — Data Engineering Module (Multi-Source Data Ingestion)

Hệ thống **Multi-Source Data Ingestion, Quality Control & PostgreSQL 19 Data Warehouse** cho dự án **VASHAExpress**, bám sát tài liệu thiết kế [dataengineer-docs.md](../docs/dataengineer-docs.md) và quy chuẩn [Phase 1 - Business & Data Understanding.md](../docs/Phase%201%20-%20Business%20%26%20Data%20Understanding.md).

---

## 1. Tổng quan Kiến trúc (2 Pipeline độc lập → 1 Data Warehouse)

```text
Pipeline 1 (LaDe tĩnh: 14 file)  ──┐                                 ┌─► Chế độ 1: LaDe only
                                   ├─► Raw Storage (bất biến, SHA256) ├─► Chế độ 2: External only
Pipeline 2 (OSM + Open-Meteo +     ┘        │                         └─► Chế độ 3: Combined (LaDe+Weather / LaDe+OSM)
            Web Crawler + File)             ▼
                                     Task 4: Data Cleaning (đối soát tuyệt đối, giữ nullable_by_design)
                                            │
                                     Task 5: Data Transformation (city_std, ref_year=2022, GPS 30m, EPSG:3857)
                                            │
                                     Task 6: Data Validation (2 mức: bản ghi -> Quarantine | batch > 5% -> failed)
                                            │
                                     Task 7: Load PostgreSQL 19 (Staging + Upsert Idempotent trong 1 transaction)
```

### Stack công nghệ (bám sát Mục 11 `docs/dataengineer-docs.md`)
* **Xử lý dữ liệu:** Python, Pandas, PyArrow, NumPy, PyYAML, python-dotenv.
* **Thu thập nguồn ngoài:** Requests, BeautifulSoup4, lxml (OpenStreetMap Overpass API, Open-Meteo Archive API, Web Crawler tuân thủ `robots.txt`, File Importer CSV/JSON/Parquet).
* **Data Warehouse:** **PostgreSQL 19** (`postgres:19-alpine` qua `docker-compose.yml`), kết nối bằng `SQLAlchemy` + `psycopg 3`.
* **Kiểm thử & Trình bày:** `pytest`, `JupyterLab`, `nbstripout`.

---

## 2. Cấu trúc Dữ liệu Đầu vào & Data Contract

Đặt đúng 14 file chính thức của **Cainiao-AI/LaDe** vào `dataengineer/data/input/lade/` *(loại bỏ 3 file bản cắt mẫu ở root: `delivery_five_cities.csv`, `pickup_five_cities.csv`, `courier_detailed_trajectory.zip`)*:

```text
dataengineer/data/input/lade/
├── delivery/                     # delivery_cq.csv, delivery_hz.csv, delivery_jl.csv, delivery_sh.csv, delivery_yt.csv
├── pickup/                       # pickup_cq.csv, pickup_hz.csv, pickup_jl.csv, pickup_sh.csv, pickup_yt.csv
├── road-network/
│   └── roads.csv                 # Phân tách bằng TAB (\t), hệ tọa độ EPSG:3857
└── data_with_trajectory_20s/     # courier_detailed_trajectory_20s.pkl, delivery_five_cities.pkl, pickup_five_cities.pkl
```

### 6 Bảng cốt lõi trong PostgreSQL Data Warehouse

| Schema.Table | Primary Key | Hệ tọa độ (CRS) | Nguồn dữ liệu |
| :--- | :--- | :--- | :--- |
| `source_lade.delivery_data` | `(city_std, order_id)` | `EPSG:4326` | Pipeline 1 — LaDe-D |
| `source_lade.pickup_data` | `(city_std, order_id)` | `EPSG:4326` | Pipeline 1 — LaDe-P (có thêm SLA `time_window`) |
| `source_lade.road_network` | `(city_std, osm_id)` | `EPSG:3857` + WGS84 | Pipeline 1 — `roads.csv` |
| `source_lade.courier_trajectory` | `(postman_id, ds, gps_time_raw)` | `LOCAL_ANONYMIZED_METERS` | Pipeline 1 — `traj_20s` |
| `source_external.geographic_data` | `(osm_type, osm_id)` | `EPSG:4326` | Pipeline 2 — OpenStreetMap POI (`amenity`, `shop`) |
| `source_external.weather_data` | `(city_std, obs_time)` | — | Pipeline 2 — Open-Meteo thời tiết theo giờ |

### 4 Quy tắc quản trị bắt buộc (`configs/contract.yaml`)
1. **Cấm join `delivery_data` và `pickup_data` bằng `order_id` (`K1`):** Chỉ gộp theo ca làm việc `(city_std, courier_id, ds)`.
2. **Tách biệt nhánh quỹ đạo (`K2–K4`):** Không nối `courier_trajectory` (ID MD5) với bảng CSV và **không phủ tọa độ cục bộ lên `road_network`**.
3. **Chuẩn hóa địa danh (`K5`):** Mọi bảng dùng chung 5 giá trị `city_std`: `Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`.
4. **Không xóa ngầm (`Quarantine`):** Giữ nguyên các cột `nullable_by_design` (như GPS bị khuyết ở `pickup`); bản ghi lỗi đẩy sang `dataengineer/data/quarantine/` kèm lý do.

---

## 3. Cheat-Sheet Tổng Hợp Toàn Bộ Lệnh Chạy (PowerShell)

> Luôn đứng tại thư mục gốc dự án **`c:\Users\HP\VASHAExpress`** khi chạy các lệnh dưới đây.

### A. Cài đặt lần đầu (`.venv` + `.env` + Docker PostgreSQL 19)
```powershell
# 1. Tạo virtual environment ở thư mục gốc dự án
python -m venv .venv

# 2. Cài đặt toàn bộ thư viện (dùng python.exe -m pip để tránh lỗi Smart App Control trên Windows)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Tạo file .env local từ mẫu (file .env đã bị .gitignore chặn, KHÔNG lên GitHub)
Copy-Item .env.example .env

# 4. Mở Docker Desktop (thấy Engine running màu xanh), rồi bật PostgreSQL 19:
docker compose up -d
docker ps   # Kiểm tra container vashaexpress-postgres hiện (healthy)
```

### B. Khai báo `PYTHONPATH` (chạy 1 lần cho mỗi cửa sổ PowerShell mới)
```powershell
$env:PYTHONPATH="dataengineer/src"
```

### C. Chạy lẻ từng Pipeline (không cần đợi các bước sau)
```powershell
# --- PIPELINE 1 (LaDe) ---
# Kiểm kê, tính SHA-256 & báo cáo schema (mẫu Jilin + roads.csv | đổi --sample thành --full cho cả 14 file)
.\.venv\Scripts\python.exe -m dataengineer.pipeline_1_lade.inspect_files --config dataengineer/configs/contract.yaml --sample

# Trích xuất & đóng gói Raw Batch (có thể thêm --cities Chongqing hoặc --types delivery pickup)
.\.venv\Scripts\python.exe -m dataengineer.pipeline_1_lade.extract --config dataengineer/configs/contract.yaml --sample --cities Jilin

# --- PIPELINE 2 (Nguồn ngoài: miễn phí, không cần API key) ---
# OpenStreetMap POI (--sample: 1 TP Yantai | --full: đủ 5 TP | hoặc --cities Chongqing Hangzhou)
.\.venv\Scripts\python.exe -m dataengineer.pipeline_2_external.sources.openstreetmap --config dataengineer/configs/contract.yaml --full

# Open-Meteo Weather (--sample: 7 ngày Yantai | --full: 5 TP × 184 ngày 05–10/2022 | hoặc --start-date/--end-date)
.\.venv\Scripts\python.exe -m dataengineer.pipeline_2_external.sources.weather --config dataengineer/configs/contract.yaml --full
```

### D. Chạy trọn gói End-to-End & Data Selection
```powershell
# Chạy toàn bộ: Pipeline 1 + Pipeline 2 (cô lập lỗi) -> Clean -> Transform -> Validate -> PostgreSQL 19 -> Selection
.\.venv\Scripts\python.exe -m dataengineer.processing.runner --config dataengineer/configs/contract.yaml --sample

# Các cờ tùy chọn hữu ích cho runner.py:
#   --full              : chạy toàn bộ dữ liệu (5 thành phố)
#   --cities Chongqing  : chỉ chạy riêng 1 hoặc nhiều thành phố
#   --skip-p1 / --skip-p2 : chỉ chạy riêng Pipeline 2 hoặc Pipeline 1

# Chạy lẻ bước Data Selection (xuất 3 chế độ ra dataengineer/data/selected/)
.\.venv\Scripts\python.exe -m dataengineer.selection.queries --mode all
```

### E. Chạy kiểm thử tự động (`pytest`) & JupyterLab
```powershell
# Chạy toàn bộ bộ test nghiệm thu (AC-03..AC-14; test AC-14 tự chạy full khi PostgreSQL 19 đang bật)
.\.venv\Scripts\python.exe -m pytest dataengineer/tests -v

# Mở JupyterLab chạy tuần tự các notebook 00 -> 99
.\.venv\Scripts\python.exe -m jupyterlab
```

### F. Quản lý container Docker PostgreSQL 19
```powershell
docker compose up -d     # Bật PostgreSQL 19 (chạy ngầm)
docker compose stop      # Tạm dừng container (giữ nguyên dữ liệu)
docker compose down      # Xóa container (vẫn giữ dữ liệu trong volume vashaexpress_pgdata)
docker compose down -v   # Reset sạch hoàn toàn database (xóa cả dữ liệu trong volume)
```

---

## 4. Ghi chú xử lý lỗi hay gặp trên Windows

| Lỗi gặp phải | Nguyên nhân & Cách xử lý nhanh |
| :--- | :--- |
| `pip.exe failed to run: An Application Control policy has blocked this file` | Smart App Control chặn launcher không có chữ ký số → luôn gọi qua `.\.venv\Scripts\python.exe -m pip ...` (và `-m pytest`, `-m jupyterlab`). |
| `ImportError: DLL load failed ... An Application Control policy has blocked` | Windows 11 Smart App Control chặn file `.pyd` của `pandas`/`pyarrow` → tắt Smart App Control trong *Windows Security → App & browser control* hoặc chạy trong WSL2. |
| Lỗi đường dẫn `.venv` sau khi đổi tên thư mục dự án | Xóa thư mục `.venv` cũ, chạy lại `python -m venv .venv` và `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. |
| Muốn chỉnh lượng dữ liệu lấy trong `--sample` / `--full` | Sửa `sample_max_rows_per_file` hoặc `osm_sample_bbox` trong `configs/contract.yaml`, hoặc `sample_date_range`/`full_date_range` trong `configs/sources/weather_api.yaml`. |

---

## 5. Kịch bản Demo End-to-End (5–7 phút — phủ `AC-01 → AC-14`)

### Chuẩn bị trước khi chiếu màn hình (2 phút)
1. Bật **Docker Desktop** (thấy `Engine running` màu xanh) → chạy `docker compose up -d` và kiểm tra `docker ps` thấy `vashaexpress-postgres` trạng thái `(healthy)`.
2. Mở sẵn 1 cửa sổ PowerShell tại `c:\Users\HP\VASHAExpress` đã chạy `$env:PYTHONPATH="dataengineer/src"`.
3. Mở sẵn trong IDE: `dataengineer/README.md`, `dataengineer/configs/contract.yaml` và thư mục `dataengineer/data/`.

### 6 bước trình diễn trực tiếp

1. **Giới thiệu Kiến trúc & Data Contract (~45 giây):**
   * Chiếu sơ đồ ở Mục 1 và `configs/contract.yaml`: nhấn mạnh 2 pipeline độc lập (Pipeline 1 tiếp nhận LaDe tĩnh — không dùng crawler; Pipeline 2 thu thập nguồn mở thật), tách cấu hình YAML khỏi code và khóa quản trị `K1–K6`.
2. **Demo Pipeline 1 – Kiểm kê LaDe & Raw Preservation (~1 phút):**
   ```powershell
   .\.venv\Scripts\python.exe -m dataengineer.pipeline_1_lade.inspect_files --config dataengineer/configs/contract.yaml --sample
   ```
   * Mở `dataengineer/data/manifest/manifest.csv` và `raw.sha256` để chứng minh đọc streaming nhẹ RAM, loại bỏ 3 file mẫu ở root và đối chiếu schema 100% (`AC-01`).
3. **Demo Pipeline 2 – Thu thập nguồn mở thật (~1 phút):**
   ```powershell
   .\.venv\Scripts\python.exe -m dataengineer.pipeline_2_external.sources.weather --config dataengineer/configs/contract.yaml --sample
   ```
   * Mở batch vừa tạo trong `dataengineer/data/raw_storage/pipeline_2/` chỉ rõ `original/response.json` (bất biến), `extracted/*.parquet` và `metadata.json` có `checksum_sha256` (`AC-02`, `AC-04`).
4. **Demo End-to-End vào PostgreSQL 19 & Data Selection 3 chế độ (~1.5 phút):**
   ```powershell
   .\.venv\Scripts\python.exe -m dataengineer.processing.runner --config dataengineer/configs/contract.yaml --sample
   ```
   * Mở `*_cleaning_report.json`, `*_load_report.json` (đối soát `reconciled: true`, giữ `nullable_by_design`) và `selection_summary.json` (3 chế độ trong `data/selected/` + `match_rate` ghép `LaDe + Weather` & `LaDe + OSM` — `AC-05..AC-08`, `AC-11`, `AC-12`).
5. **Demo truy vấn trực tiếp trên PostgreSQL 19 (~1 phút):**
   ```powershell
   docker exec -it vashaexpress-postgres psql -U postgres -d vashaexpress -c "SELECT batch_id, pipeline_id, source_name, record_count, status FROM metadata.ingestion_batches ORDER BY ingested_at DESC LIMIT 6;"
   ```
   * Chứng minh quản lý batch (`AC-10`) và phân tách 4 schema trong PostgreSQL 19 (`AC-08`).
6. **Chốt hạ bằng bộ kiểm thử tự động `pytest` (~45 giây):**
   ```powershell
   .\.venv\Scripts\python.exe -m pytest dataengineer/tests -v
   ```
   * Chứng minh toàn bộ các ca đặc biệt: Quarantine bản ghi lỗi, cho phép `overnight rollover`, chặn batch lỗi > 5%, phát hiện sửa đổi file gốc (`AC-04`), mở rộng collector mới (`AC-13`) và Idempotency `1.000 → 800 cũ + 200 mới = 1.200` dòng trên PostgreSQL 19 (`AC-14`).

### Q&A ngắn gọn hay gặp khi bảo vệ / review
* **Tại sao không cào thêm đường sá từ OSM?** Vì `roads.csv` của LaDe đã trích sẵn mạng lưới đường OSM (`EPSG:3857`), nên OSM chỉ cào **POI (`amenity`, `shop`)** để giải nghĩa `aoi_id` mà không trùng lặp dữ liệu.
* **Tại sao `pickup` khuyết ~30–45% GPS mà không xóa?** Là khuyết theo thiết kế (`nullable_by_design`); hệ thống nội suy từ ping cùng shipper trong 30 phút (`IMPUTED_TIMELINE_30M`) và giữ cờ `gps_status` để không làm mất gần nửa dữ liệu thật.
* **Nếu API ngoài bị lỗi / rớt mạng thì sao?** API client tự retry tối đa 3 lần, ghi `error_report.json` và đánh dấu batch `failed`; nhờ cơ chế cô lập lỗi (`AC-09`), Pipeline 1 (LaDe) vẫn chạy và nạp Warehouse bình thường.
