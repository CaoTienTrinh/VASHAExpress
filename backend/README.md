# VASHAExpress Backend

[Quy ước làm việc nhóm và kiểm soát chất lượng](report/09%20-%20Quy%20ước%20làm%20việc%20nhóm%20và%20kiểm%20soát%20chất%20lượng.md)

[Kiến trúc tổng thể và hai luồng nghiệp vụ](report/02%20-%20Kiến%20trúc%20và%20trách%20nhiệm.md) · [Mục lục tài liệu](report/01%20-%20Mục%20lục.md)

[Kiến trúc kết nối Backend và Data Engineering](report/07%20-%20Kiến%20trúc%20kết%20nối%20Backend%20và%20Data%20Engineering.md)

## Tài khoản và phân quyền

Xem [hướng dẫn PostgreSQL, đăng nhập và quản trị](report/08%20-%20Tài%20khoản%20và%20phân%20quyền.md). Cấu hình tài khoản nằm ở `.env`, tách khỏi `.env.analytics`. Backend không tự chạy script SQL hoặc seed khi khởi động.

## Chạy local bằng Docker Compose

Từ thư mục gốc repo, tạo khóa **một lần** trên máy mới. Hai service cùng đọc file này.
Không ghi đè file đang dùng và không đưa khóa vào Git.

```sh
(umask 077; test -e backend/.env.analytics || openssl rand -hex 32 | sed 's/^/ANALYTICS_API_KEY=/' > backend/.env.analytics)
docker compose -f dataengineer/docker-compose.yml up -d --build
docker compose -f backend/docker-compose.yml up -d --build
curl http://127.0.0.1:8000/health
curl 'http://127.0.0.1:8000/api/v1/analytics/regions?city=Shanghai&top_regions=5'
```

[Swagger Backend](http://127.0.0.1:8000/docs) · [Dữ liệu và pipeline DE](../dataengineer/README.md)

DE tạo mạng nội bộ vasha-analytics. Backend tham gia mạng này nên khởi động sau DE.
Trên máy mới cần nạp dữ liệu LaDe và tạo bảng Gold theo hướng dẫn DE.
Health chỉ xác nhận tiến trình Backend đang chạy. Truy vấn regions kiểm tra kết nối thực.

## Kiểm thử Backend

Sau khi build, chạy từ gốc repo. Bộ test dùng HTTP giả lập và khóa thử riêng.

```sh
docker run --rm -v "$PWD/backend/tests:/service/tests:ro" vasha-backend-api python -m unittest discover -s tests -v
```

Khi dừng, chạy docker compose down cho Backend trước DE để giải phóng mạng chung.
Giữ các volume dữ liệu. Khi đổi khóa, tạo lại cả hai container API để nạp biến môi trường mới.

## Lấy mẫu và kiểm tra kết nối DE

Chạy từ thư mục backend. Script lấy mẫu gọi trực tiếp DE qua cổng 8080, tự đọc khóa và chỉ giữ dòng đầu của mỗi danh sách. Bài tích hợp dùng DE đang chạy và bảng Gold đã có dữ liệu Shanghai.

```sh
python3 sample_de.py time-trend --city Shanghai
python3 sample_de.py pickup-sla --city UnknownCity
docker compose run --rm --no-deps -T -e LIVE_DE=1 -v "$PWD/tests:/service/tests:ro" api python -m unittest discover -s tests -v
```

Backend phục vụ 8 báo cáo BE-18 đến BE-25. Xem [bộ lọc từng API](report/03%20-%20Danh%20mục%20và%20hướng%20dẫn%20API.md) và [tên trường, quy tắc xử lý dữ liệu rỗng](report/04%20-%20Ánh%20xạ%20dữ%20liệu%20và%20thiết%20kế%20schema.md).

## Xuất mẫu JSON trực tiếp từ Data Engineering

Tại thư mục `backend`, chọn một trong các lệnh sau.

```bash
python3 sample_de.py list
python3 sample_de.py all --city Shanghai
python3 sample_de.py logistics
python3 sample_de.py regions --city Shanghai
```

- `list` đọc OpenAPI và liệt kê phương thức cùng đường dẫn.
- `all` (mặc định) xuất mẫu 20 GET của FastAPI DE. Không chạy webhook, đồng bộ kho hay kích hoạt pipeline.
- `logistics` xuất riêng 8 báo cáo. Bộ lọc thành phố chỉ áp dụng cho nhóm này.
- Tên báo cáo đơn như `regions` in một JSON ra Terminal.

Mỗi lần xuất nhóm tạo thư mục mới dưới `de-samples/`. Mở `index.json` để tra đường dẫn ứng với mỗi file. Mảng bản ghi chỉ giữ phần tử đầu, danh sách tên cột được giữ nguyên. Mảng trống cho biết DE không trả bản ghi cho truy vấn này.

Để minh họa API cần tham số, script chọn bảng đầu từ danh sách schema, dùng khóa Parquet tương ứng để xem một dòng và chọn cột số đầu tiên để thống kê. Đây là mẫu dữ liệu thật, nên kiểm tra trước khi chia sẻ.

Từ thư mục `backend`, chạy `code de-samples/` để mở các mẫu trong VS Code. Git bỏ qua thư mục này để tránh đưa dữ liệu thật lên repo.
