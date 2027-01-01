# VASHA Express · Frontend

Ứng dụng dùng Next.js 16 App Router, React 19 và TypeScript. Trang chủ và chính sách được dựng sẵn khi build. Đăng nhập, Workspace, Canvas và MapLibre chạy trên trình duyệt với phiên do FastAPI xác thực.

## Chạy trên máy cá nhân

Dùng Node.js 24 và npm. Từ thư mục `frontend/` chạy

```sh
npm ci
npm run dev
```

Mở [trang chủ](http://127.0.0.1:3000/) hoặc [đăng nhập](http://127.0.0.1:3000/login). Chỉ hỗ trợ máy tính từ 1024 px. Với trình duyệt tự nhận là điện thoại, Next.js trả về thông báo văn bản (HTTP 403) thay cho trang ứng dụng. Quy tắc này không áp dụng cho API. Các màn hình đăng nhập, quên và đổi mật khẩu không tải trợ lý AI. Next.js sẽ cập nhật giao diện khi sửa mã nguồn.

- `npm run build` kiểm tra kiểu TypeScript và tạo `.next/`.
- Sau khi build, chạy `npm start` hoặc `npm run preview`. Dừng máy chủ phát triển trước để giải phóng cổng 3000. Lệnh cũ `python -B serve.py` cũng khởi chạy Next.js bằng Node.js.
- Khởi chạy backend tài khoản theo hướng dẫn bên dưới trước khi đăng nhập.
- `npm test` sau khi build dùng Chrome đã cài và Playwright với hồ sơ tạm, tự mở máy chủ thử ở cổng 4173. Khi máy chủ Next.js đang chạy, dùng `node tests/spatial.cjs admin` và `node tests/spatial.cjs user` để kiểm tra thêm bản đồ.
- Khi chuyển từ Vite, chạy lại `npm ci` và `npm run build`. Thư mục `dist/` cũ không còn được sử dụng. Các đường dẫn ngắn trong `next.config.ts` chuyển đến URL .html cũ và giữ tham số truy vấn. Khi triển khai, chuyển tiếp cả đường dẫn `/_next/` đến Next.js.

## Phân chia công việc

| Phạm vi | Tệp trong `frontend/` |
| --- | --- |
| Điểm vào, đường dẫn cũ và kiểm tra phiên | `src/app/(public)/`, `src/app/(workspace)/`, `next.config.ts`, `src/screens/AuthenticatedWorkspace.tsx` |
| Trang chủ và đăng nhập | `src/screens/Home.tsx`, `src/screens/Login.tsx` |
| Admin và User dùng chung | `src/screens/Workspace.tsx`, `Profile.tsx`, `Accounts.tsx` trong cùng thư mục |
| Phiên và tài khoản | `src/contexts/Session.tsx`, `src/services/accounts.ts` |
| Phân tích và bản đồ | `src/features/analytics/`, `src/features/map/`, `src/types/logistics.ts`, `src/utils/workspaceQuery.ts` |
| Thành phần chung và ngôn ngữ | `src/components/`, `src/hooks/`, `src/utils/` |
| CSS, hoạt cảnh, ảnh và thư viện bản đồ | `src/styles/`, `src/graphics/`, `public/` |
| Chính sách | `src/screens/Terms.tsx`, `Privacy.tsx`, `Storage.tsx` trong cùng thư mục |

Các component React quản lý điều hướng, biểu mẫu, trạng thái và quyền hiển thị. Các mô-đun JavaScript xử lý Canvas, video, MapLibre, dịch giao diện, tùy chọn và mascot. Giữ các thao tác DOM của mô-đun đồ họa trong vùng riêng do React cấp.

## Kết nối dữ liệu

Máy này dùng ba thư mục cùng cấp `VASHAExpress-Frontend`, `VASHAExpress-Backend` và `VASHAExpress-DE`. Từ `VASHAExpress-Frontend/frontend/`, bật Docker Desktop rồi chạy với bộ dữ liệu đã chuẩn bị trên máy.

```sh
docker compose -f ../../VASHAExpress-DE/dataengineer/docker-compose.yml up -d --wait minio prefect-server fastapi
curl -fsS http://127.0.0.1:8080/health
```

`src/services/logistics.ts` ghép báo cáo theo tab. `src/app/api/logistics/[endpoint]/route.ts` chỉ nhận GET cho danh sách cho phép. `src/server/de.ts` đọc Gold, truy vấn Silver bằng mẫu cố định và đọc lịch sử Prefect. Có thể đổi URL máy chủ và giới hạn thành phố bản đồ trong `.env.local` theo `.env.example`. Chỉ chạy cục bộ với dữ liệu thử vì phiên demo chưa xác thực phía máy chủ.

Trên trang chủ, **Cài đặt giao diện → Chuyển động** có hai lựa chọn. **Theo thiết bị** tôn trọng chế độ giảm chuyển động của hệ điều hành. **Tạm dừng** dừng hoạt cảnh tự chạy và chuyển động khi rê chuột. Trình duyệt lưu lựa chọn trong `localStorage` với khóa `vasha-home-motion` (`auto` hoặc `paused`). Các trang khác không dùng tùy chọn này.

### Bảng màu trang chủ đã chốt

Dùng các biến trong `src/styles/homepage.css` cho cả hai giao diện. Giữ nền xanh đậm `--deep` (#063E3C) cho nhãn **Tính năng** và **Cách hoạt động**, với chữ vàng `--signal` (#FFC940). Dùng cùng màu vàng cho nút chính. Các màu bổ trợ gồm cyan `--cyan` (#2EC7BD), san hô `--coral` (#FF9877) và kem `--cream` (#FFF7E6). Với chữ và nền thay đổi theo giao diện, dùng các biến theo vai trò như `--ink`, `--muted` và `--wash`.

### Tài khoản và hồ sơ

- Đăng nhập lần đầu bằng `SEED_ADMIN_USERNAME` (mặc định `admin`) và `SEED_ADMIN_PASSWORD` trong `VASHAExpress-Backend/backend/.env`. Admin và User mới phải đổi mật khẩu lần đầu.
- Admin tạo tài khoản, gán vai trò, sửa tên và email, khóa hoặc mở lại tài khoản. API chưa hỗ trợ cấp lại mật khẩu. Các trường hồ sơ nhân sự khác chỉ tồn tại trong phiên trang.
- Cả hai vai trò mở **Hồ sơ cá nhân** bằng avatar hoặc tên ở đầu trang và có thể chọn **Đổi mật khẩu**. Thanh chức năng không có mục hồ sơ riêng.
- FastAPI xác thực bằng cookie HttpOnly. Next.js chuyển tiếp /api/v1 tới ACCOUNT_API_ORIGIN (mặc định http://127.0.0.1:8000, giữ giống nhau khi build và chạy). Các API /api/logistics kiểm tra /users/me và yêu cầu hoàn thành đổi mật khẩu. Dịch vụ DE trực tiếp trên cổng 8080 vẫn độc lập.
- Các API quản trị kiểm tra cả vai trò ADMIN và quyền tương ứng. USER và vai trò tùy chỉnh dùng giao diện người dùng. Các quyền quản trị gán riêng cho vai trò tùy chỉnh không đủ để truy cập API quản trị.

<a id="admin-dev"></a>

### Tạo .env và tài khoản Admin trên máy mới

Từ thư mục chứa VASHAExpress-Frontend, tải backend nếu chưa có. Cần Node.js 24, Python 3.12 và Docker Compose.

```sh
git clone --single-branch -b backend/thanh-huy https://github.com/CaoTienTrinh/VASHAExpress.git VASHAExpress-Backend
cd VASHAExpress-Frontend/frontend
npm run dev:env
```

Lệnh tạo `frontend/.env` và `VASHAExpress-Backend/backend/.env` từ hai file mẫu, giữ nguyên file đã có. Nếu đặt backend ở nơi khác, chạy `npm run dev:env -- /đường/dẫn/backend` rồi điều chỉnh đường dẫn trong lệnh bên dưới.

Mở **VASHAExpress-Backend/backend/.env** để xem tên đăng nhập và mật khẩu ngẫu nhiên ở hai dòng `SEED_ADMIN_USERNAME` và `SEED_ADMIN_PASSWORD`. Có thể thay cả hai trước lần seed đầu tiên (mật khẩu 8–128 ký tự). Không đưa file này lên Git. Với backend dùng chung, liên hệ người quản trị để được cấp tài khoản.

Tiếp tục từ thư mục frontend. Giữ cửa sổ chạy FastAPI và mở cửa sổ khác để chạy Next.js.

```sh
cd ../../VASHAExpress-Backend/backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
docker compose --project-directory . --env-file .env -f ../../VASHAExpress-Frontend/frontend/dev/compose.accounts.yml up -d --wait
.venv/bin/python -m app.db.seed
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Seed chỉ tạo tài khoản khi chưa có Admin. Sửa .env hoặc chạy lại seed không đổi tài khoản đã tồn tại. Sau lần đổi đầu tiên, dùng mật khẩu mới và xóa giá trị SEED_ADMIN_PASSWORD trong .env. Đổi mật khẩu tiếp theo tại Hồ sơ cá nhân → Đổi mật khẩu. Backend hiện chưa hỗ trợ đổi username qua API.

### Kiểm thử tích hợp

Dùng database kiểm thử riêng. Playwright tạo tài khoản và thay đổi hồ sơ quản trị. Cung cấp E2E_ADMIN_USERNAME, E2E_ADMIN_PASSWORD, E2E_USER_USERNAME, E2E_USER_PASSWORD của hai tài khoản đã đổi mật khẩu. Chạy `VASHA_URL=http://127.0.0.1:3000 npm test -- --workers=1` để các lần đăng nhập cùng tài khoản không thu hồi phiên làm mới của nhau. Với máy chủ tự khởi chạy cổng 4173, thêm http://127.0.0.1:4173 vào ALLOWED_ORIGINS.

### Phân tích và bản đồ

Năm tab dùng Gold. React quản lý tab, trạng thái tải, bộ lọc và KPI. Khi chuyển giữa Phân tích và Bản đồ, tiện ích `workspaceQuery` chuyển cặp ngày `date_from/date_to` sang `day/end` và ngược lại. Khi chỉ chọn một mốc, bản đồ dùng riêng ngày đó. Tác vụ bản đồ lấy từ Silver, tối đa 5.000 dòng mỗi truy vấn. Lớp nền cần WebGL 2 và Internet. Luồng dữ liệu cần Prefect và lịch sử build-logistics-medallion. Khi không có số liệu, kiểm tra kết nối và ngày đã chọn. Đăng nhập hiển thị thông báo cùng hai liên kết điều khoản và quyền riêng tư, không yêu cầu đánh dấu.

## Phối hợp qua Git

1. Thống nhất nhánh tích hợp với team. Kiểm tra `git status --short` và `git fetch origin`. Khi thư mục làm việc sạch, tạo nhánh riêng bằng `git switch -c feat/ten-tinh-nang origin/ten-nhanh-tich-hop`. Thay hai tên mẫu bằng tên thực tế.
2. Mỗi pull request (PR) tập trung vào một tính năng. Báo trước khi sửa cùng tệp, đổi công nghệ, phiên bản Node.js, cổng, cấu trúc API hoặc định dạng dữ liệu trình duyệt. Ghi cách chuyển đổi và cập nhật tài liệu trong cùng PR.
3. Trước khi commit, xem cả thay đổi trên đĩa và nội dung đã đưa vào vùng chờ. Chỉ dùng `git add` với các đường dẫn thuộc phần việc của mình.

   ```sh
   git status --short --untracked-files=all -- frontend
   git diff -- frontend
   git diff --cached --name-status
   git diff --cached --check
   ```

   Nếu thấy `AD` ở bộ tệp cũ hoặc `??` ở `frontend/public/` và `frontend/serve.py`, hãy đối chiếu với người đang làm trước khi commit. Git chỉ ghi nội dung đã đưa vào vùng chờ. Một commit chỉ chứa README sẽ chưa đủ để đồng đội chạy ứng dụng nếu mã nguồn mới vẫn chưa được theo dõi.

4. Cập nhật từ nhánh tích hợp theo quy trình của team, xử lý xung đột theo từng phần rồi chạy lại các bước kiểm tra bên dưới. Trong PR, ghi phiên bản Node.js, màn hình đã thử, kết quả và phần chưa kiểm tra.

## Kiểm tra trước khi gửi PR

- Mở trang chủ và đăng nhập. Kiểm tra Console và Network để phát hiện lỗi JavaScript, tệp thiếu hoặc sai chữ hoa/thường.
- Nếu sửa tài khoản hoặc header, thử cả User và Admin. Bấm avatar, chuyển tab hồ sơ, kiểm tra quyền chỉnh sửa, đổi mật khẩu và đăng xuất bằng tài khoản thử.
- Nếu sửa giao diện, thử màn hình máy tính 1024 px, 1366 px và 1920 px, sáng/tối và tiếng Việt/Anh. Chuyển qua lại giữa đăng nhập và quên mật khẩu, kiểm tra xe luôn nằm trong màn hình.
- Chạy kiểm thử với DE đang hoạt động và dữ liệu mẫu có Jilin. Kiểm tra cả năm tab, lỗi kết nối và nút thử lại.

Xem thêm [quy ước cho trợ lý lập trình](AGENTS.md).

## Mascot VASHA

Trang chủ, chính sách và không gian làm việc dùng chung `src/utils/mascot.js` và `public/mascot.css`. Mascot dùng hình giao hàng có sẵn. Sau 25 giây không tương tác, lời nhắc xuất hiện tối đa một lần cho mỗi màn hình trong phiên tab. Trạng thái tắt nhắc và các mục đã mở nằm trong `sessionStorage` với khóa `vasha-mascot-v1`.

Gọi `window.VashaMascot.connect(provider)` sau khi `mascot.js` đã chạy để bật ô nhập. Hàm nhận một đối tượng gồm `message` (câu hỏi), `view` (màn hình), `language` (vi hoặc en) và `signal` (AbortSignal). Trả về chuỗi hoặc Promise chứa chuỗi. Chuyển signal cho fetch để hủy yêu cầu khi người dùng đóng hộp thoại hoặc chuyển màn hình. Giữ khóa API ở máy chủ. Gọi `window.VashaMascot.connect(null)` để ngắt kết nối.

Có thể thử giao diện trong Console mà không gọi dịch vụ ngoài.

```js
window.VashaMascot.connect(async ({ language, message }) =>
  language === 'vi' ? `Mình đã nhận câu hỏi “${message}”` : `I received your question “${message}”`
);
```

## Mật độ giao thông trên Bản đồ 3D

Khi có dữ liệu thành phố, mở **Lớp dữ liệu → Mật độ giao thông → Chọn tệp giao thông**. Trình duyệt đọc một ảnh chụp dữ liệu theo thời điểm, tối đa 5 MB. Tệp không được gửi lên máy chủ. Đổi thành phố hoặc rời bản đồ sẽ gỡ dữ liệu.

Dùng GeoJSON `FeatureCollection` với các trường cấp gốc sau.

- `city` trùng tên thành phố đã chọn, ví dụ `Shanghai`.
- `source` ghi nguồn số liệu, tối đa 100 ký tự.
- `observed_at` là thời điểm đo theo ISO 8601 có múi giờ.
- `features` chứa các đoạn đường `LineString` theo WGS84, mỗi điểm có kinh độ rồi vĩ độ. Mỗi đoạn có `properties.vehicles_per_km` là số xe trên mỗi km tại thời điểm đo, giá trị số không âm.

Thang màu đi từ xanh qua vàng, cam đến đỏ theo các mốc 0, 20, 50 và 100 xe/km. Đây là thang hiển thị mật độ. Để đánh giá ùn tắc còn cần vận tốc, số làn và khả năng thông hành. Bấm vào đoạn có màu để xem giá trị cụ thể. Không dùng số tác vụ để suy ra số xe.

### Công trình bổ sung

Từ mức thu phóng 14, `src/graphics/building-tiles.js` đọc các vùng byte cần thiết của [Overture Maps Buildings](https://docs.overturemaps.org/examples/overture-tiles/) bản 2026-11-18.0 trên S3. Chỉ các ô bản đồ đang xem được yêu cầu. Trình duyệt giữ tối đa chín thư mục chỉ mục và dùng bộ nhớ đệm ô của MapLibre. Trình duyệt không hỗ trợ giải nén gzip qua DecompressionStream tiếp tục dùng lớp OpenFreeMap.

Lớp bổ sung loại các hình có nguồn hình học OpenStreetMap và công trình ngầm. Dữ liệu địa phương gồm [hình bao công trình Đông Á](https://doi.org/10.5281/zenodo.8174931). Xem [nguồn và giấy phép của Overture](https://docs.overturemaps.org/attribution/). Đây là dữ liệu tham khảo theo đợt phát hành, có thể khác thời điểm của tác vụ. Kiểm tra lại đường dẫn, tên trường, nén và mức thu phóng khi đổi bản lưu trữ.
