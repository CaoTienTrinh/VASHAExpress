# Quy ước làm việc nhóm và kiểm soát chất lượng

Mỗi pull request cần cho người duyệt biết hành vi thay đổi, cách kiểm chứng và cách khôi phục nếu có sự cố. Dùng một nhánh cho một tác vụ. Khi hai người cùng sửa database, thống nhất người phụ trách và số thứ tự script trước khi viết SQL.

## 1. Từ tác vụ đến merge

```mermaid
flowchart TD
    A["Nhánh theo tác vụ"] --> B["Chạy kiểm tra local"]
    B --> C["Pull request và bằng chứng"]
    C --> D{"backend-quality thành công?"}
    D -->|Không| E["Sửa lỗi trên cùng nhánh"]
    E --> B
    D -->|Có| F["Đồng đội duyệt nghiệp vụ và rủi ro"]
    F --> G["Merge theo quy tắc của nhánh"]
```

Ví dụ tên nhánh là `backend/BE-19-region-filter`. Đồng bộ với nhánh đích của nhóm trước khi làm. Chỉ stage file thuộc tác vụ và kiểm tra `git diff --cached --name-status` trước khi commit. Không xóa thư mục SQL đang được Git theo dõi để tránh xung đột.

## 2. Những gì CI kiểm tra tự động

| Kiểm tra | Ví dụ làm kiểm tra thất bại | Cách sửa |
|---|---|---|
| File Git trong Backend | Theo dõi .env, khóa .key hoặc thư mục de-samples | Bỏ khỏi index, giữ bản local. Đổi khóa nếu đã công bố. Kiểm tra này chỉ xét tên và đường dẫn. |
| Ruff và pip check | Import thừa, biến chưa định nghĩa hoặc dependency không tương thích | Chạy lại lệnh bên dưới và sửa lỗi được báo |
| Ranh giới kiến trúc | Service Accounts import SQLAlchemy, Analytics import Accounts hoặc application gọi thẳng HTTPX | Chuyển truy vấn vào repository hoặc adapter và dùng port |
| API quản trị | Thêm thao tác dưới users, roles hoặc permissions mà chưa kiểm thử người dùng ẩn danh | Bổ sung trường hợp hợp lệ về đầu vào và kiểm tra 401 trong tests/accounts/test_api.py |
| Hợp đồng Analytics | Xóa một trong tám GET hoặc làm mất trường mảng đại diện trong data | Kiểm tra schema và kế hoạch chuyển đổi của giao diện |
| PostgreSQL | Không chạy nhóm kiểm thử tài khoản, hoặc bỏ qua bài bắt buộc | Dùng PostgreSQL kiểm thử riêng, kiểm tra log fixture |
| Docker | Không build được image từ backend/Dockerfile | Kiểm tra dependency và file đưa vào build context |

Kiểm tra kiến trúc xét import tĩnh trực tiếp. Kiểm tra OpenAPI chỉ bảo vệ một phần hợp đồng. Người duyệt vẫn cần xem quy tắc nghiệp vụ, quyền của từng vai trò, tên trường, đơn vị đo và trường hợp dữ liệu rỗng.

## 3. Demo kiểm tra trước khi gửi code

Chạy từ thư mục backend với môi trường Python 3.12 riêng. Lệnh đầu cài thêm công cụ phát triển.

```bash
python -m pip install -r requirements-dev.txt
python -m pip check
python scripts/check_tracked_files.py
python -m ruff check app scripts tests sample_de.py export_logs.py
python -m pytest -q tests/test_architecture.py tests/test_analytics.py
```

Để chạy đủ như CI trên Ubuntu, dùng cụm PostgreSQL 14 tạm. Không dùng chuỗi kết nối của database phát triển hay production.

```bash
pg_virtualenv -v 14 bash -ec '
  createdb vasha_test
  export TEST_DATABASE_URL="postgresql+psycopg://$PGUSER:$PGPASSWORD@127.0.0.1:$PGPORT/vasha_test"
  python -m pytest -q --strict-markers -rs --junitxml=.pytest_cache/backend-tests.xml
  python scripts/check_test_results.py .pytest_cache/backend-tests.xml
'
docker build -t vasha-backend-ci .
```

Trong CI, PostgreSQL là service tạm và không cần kho DE thật. Chỉ bài tích hợp DE được phép bỏ qua. Khi sửa tích hợp DE, chạy thêm bài có LIVE_DE theo [[06 - Kiểm thử và mở rộng]] và ghi kết quả vào pull request.

## 4. Quy ước review và thay đổi SQL

- Tác giả nêu lý do, kết quả kiểm thử và tác động tới module khác. Người duyệt chạy lại ít nhất một tình huống ảnh hưởng nghiệp vụ.
- Khi bảng đã triển khai thay đổi, thêm script mới theo số thứ tự đã thống nhất. CREATE TABLE IF NOT EXISTS không cập nhật cấu trúc bảng đã tồn tại. Thử trên cả database trống và bản thử có dữ liệu trước khi triển khai.
- Không đưa khóa thật, file mẫu lấy từ hệ thống hoặc mật khẩu vào mô tả pull request. Không dùng tài khoản quản trị PostgreSQL cho ứng dụng đang phục vụ người dùng.
- Thay đổi quyền cần kiểm tra người chưa đăng nhập, người đăng nhập thiếu quyền và người được phép. Kiểm tra 401 tự động không thay thế hai tình huống sau.

## 5. Thiết lập cần quản trị viên GitHub

Sau khi workflow đã chạy trên GitHub, đề xuất bật ruleset cho nhánh tích hợp và nhánh phát hành mà nhóm sử dụng. Yêu cầu pull request, ít nhất một người khác duyệt, giải quyết thảo luận và kiểm tra backend-quality thành công. Hạn chế force push và xóa nhánh được bảo vệ. Khi có thay đổi mới, yêu cầu duyệt lại nếu nội dung ảnh hưởng quyết định trước đó.

Workflow nằm tại `.github/workflows/backend.yml`. Chỉ thêm file vào repo chưa kích hoạt quy tắc chặn merge. Tên người duyệt và nhánh bảo vệ do nhóm thống nhất.

[Mục lục](01%20-%20Mục%20lục.md)
