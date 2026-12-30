import { randomBytes } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

const frontend = resolve(import.meta.dirname, "..");
const backend = resolve(process.argv[2] || resolve(frontend, "../../VASHAExpress-Backend/backend"));
if (!["app/db/seed.py", "database/scripts/001_create_account_schema.sql"].every(
  (file) => existsSync(resolve(backend, file)),
)) {
  console.error("Chưa tìm thấy backend/thanh-huy. Chạy npm run dev:env -- <đường-dẫn-tới-backend> theo README.");
  process.exit(1);
}

function create(path, contents) {
  try {
    writeFileSync(path, contents, { flag: "wx", mode: 0o600 });
    console.log("Đã tạo", path);
  } catch (error) {
    if (error.code !== "EEXIST") throw error;
    console.log("Giữ nguyên", path);
  }
}

const template = readFileSync(resolve(import.meta.dirname, ".env.example"), "utf8");
const settings = template.replace(
  /^(SEED_ADMIN_PASSWORD|ACCOUNT_DB_PASSWORD|JWT_SECRET)=$/gm,
  (_, key) => key + "=" + randomBytes(key === "SEED_ADMIN_PASSWORD" ? 16 : 32).toString("base64url"),
);
create(resolve(backend, ".env"), settings);
create(resolve(frontend, ".env"), readFileSync(resolve(frontend, ".env.example")));
console.log("Mở backend/.env để xem SEED_ADMIN_USERNAME và SEED_ADMIN_PASSWORD. Chỉ dùng khi khởi tạo Admin lần đầu.");
