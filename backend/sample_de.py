"""Lấy mẫu JSON để thiết kế schema. Chạy từ gốc repo hoặc thư mục backend."""
import argparse
import json
import os
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from urllib.parse import quote, urlencode
from datetime import datetime

ENDPOINTS = (
    "time-trend", "regions", "couriers", "delivery-duration",
    "pickup-duration", "pickup-sla", "spatial-density", "compare-modes",
)


def _key():
    key = os.getenv("ANALYTICS_API_KEY")
    if key:
        return key
    for path in (Path("backend/.env.analytics"), Path(".env.analytics")):
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                name, _, value = line.partition("=")
                if name.strip() == "ANALYTICS_API_KEY" and value.strip():
                    return value.strip().strip("\"'")
    raise ValueError("Thiếu ANALYTICS_API_KEY hoặc file backend/.env.analytics")


def _first(value):
    """Giữ khóa, kiểu dữ liệu và mảng rỗng. Mỗi mảng chỉ giữ phần tử đầu."""
    if isinstance(value, list):
        return [_first(value[0])] if value and isinstance(value[0], (list, dict)) else value
    if isinstance(value, dict):
        return {k: _first(v) for k, v in value.items()}
    return value


def fetch_sample(endpoint="time-trend", city=None):
    """Gọi một API logistics trên máy local, mặc định BE-18."""
    if endpoint not in ENDPOINTS:
        raise ValueError("Endpoint không được hỗ trợ")
    params = {"city": city} if city else {}
    if endpoint == "regions":
        params["top_regions"] = 1
    elif endpoint in ("couriers", "spatial-density"):
        params["limit"] = 1
    path = "/api/v1/logistics/" + endpoint
    return _first(_get(path, params))


def _get(path, params=None):
    query = "?" + urlencode(params) if params else ""
    headers = {"X-API-Key": _key()} if path.startswith("/api/v1/logistics/") else {}
    conn = HTTPConnection("127.0.0.1", 8080, timeout=20)
    try:
        conn.request("GET", path + query, headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status} cho {path}")
        return json.load(response)
    finally:
        conn.close()


def catalog():
    paths = _get("/openapi.json")["paths"]
    return [(method.upper(), path) for path, methods in paths.items()
            for method in methods if method in {"get", "post", "put", "patch", "delete"}]


def export_samples(group, city):
    output = Path(__file__).resolve().parent / "de-samples"
    folder = output / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True, mode=0o700)
    print(folder)
    index = {}

    def save(name, data):
        with (folder / (name + ".json")).open("w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")

    def capture(name, path, **params):
        try:
            sample = _first(_get(path, params))
            save(name, sample)
            index[path] = name + ".json"
            return sample
        except (OSError, HTTPException, ValueError, RuntimeError) as exc:
            index[path] = {"error": str(exc)}
            print(path, exc)
            return {}

    for name in ENDPOINTS:
        path = "/api/v1/logistics/" + name
        try:
            save(name, fetch_sample(name, city))
            index[path] = name + ".json"
        except (OSError, HTTPException, ValueError, RuntimeError) as exc:
            index[path] = {"error": str(exc)}
            print(path, exc)

    if group == "all":
        capture("health", "/health")
        capture("objects", "/objects")
        capture("warehouse-tables", "/warehouse/tables")
        capture("crawl-batches", "/crawl/batches", limit=1)
        capture("quality-contracts", "/api/v1/quality/contracts")
        capture("quality-runs", "/api/v1/quality/runs", limit=1)
        capture("quality-drift", "/api/v1/quality/drift", limit=1)
        schemas = capture("schemas", "/schemas", limit=1).get("schemas", [])
        if schemas:
            table = quote(schemas[0]["table_name"], safe="")
            capture("schema-detail", "/schemas/" + table)
            capture("quality-quarantine", "/api/v1/quality/quarantine/" + table, limit=1)
            key = schemas[0].get("minio_parquet_key")
            if key:
                preview = capture("query-preview", "/query/preview", object_key=key, limit=1)
                for column, dtype in preview.get("dtypes", {}).items():
                    if dtype.startswith(("Int", "UInt", "Float")):
                        capture("query-stats", "/query/stats", object_key=key, column=column)
                        break

    save("index", index)
    count = sum(isinstance(item, str) for item in index.values())
    expected = 20 if group == "all" else len(ENDPOINTS)
    print(f"Đã xuất {count}/{expected} mẫu. Xem index.json để tra cứu.")
    if count != expected:
        raise RuntimeError("Thiếu mẫu. Kiểm tra lỗi, bảng schema, file Parquet và cột số.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint", nargs="?", choices=(*ENDPOINTS, "all", "logistics", "list"),
                        default="all", help="all: xuất mẫu GET, logistics: 8 báo cáo, list: liệt kê API")
    parser.add_argument("--city", help="Chỉ áp dụng cho logistics")
    args = parser.parse_args()
    try:
        if args.endpoint == "list":
            for method, path in catalog():
                print(f"{method:6} {path}")
        elif args.endpoint in ("all", "logistics"):
            export_samples(args.endpoint, args.city)
        else:
            print(json.dumps(fetch_sample(args.endpoint, args.city), ensure_ascii=False, indent=2))
    except (OSError, HTTPException, RuntimeError, ValueError) as exc:
        parser.exit(1, f"Không lấy được mẫu: {exc}\n")
