"""Cấp quyền cho các role do Docker Compose quản lý trên PostgreSQL riêng của Backend."""
import argparse
import os
import re

import psycopg
from psycopg import sql


def provision(conn, name: str, password: str, kind: str) -> None:
    """Tạo hoặc cập nhật tài khoản PostgreSQL theo nhóm quyền account, operational hoặc reader."""
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name) or name.startswith("pg_") or not password:
        raise ValueError("Cần tên role PostgreSQL hợp lệ và mật khẩu khác rỗng")
    role = sql.Identifier(name)
    db = sql.Identifier(conn.info.dbname)
    # Dấu nhận diện trong COMMENT ON ROLE giúp tránh sửa nhầm tài khoản cùng tên.
    marker = f"vasha-managed-{kind}"
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("""
            SELECT shobj_description(oid, 'pg_authid'), rolsuper OR rolcreatedb OR rolcreaterole
                   OR rolreplication OR rolbypassrls OR EXISTS (
                       SELECT 1 FROM pg_auth_members WHERE member = pg_roles.oid)
            FROM pg_roles WHERE rolname = %s
        """, (name,))
        existing = cur.fetchone()
        if existing is None:
            cur.execute(sql.SQL("CREATE ROLE {} LOGIN").format(role))
            cur.execute(sql.SQL("COMMENT ON ROLE {} IS {}").format(role, marker))
        elif existing != (marker, False):
            raise ValueError(f"Từ chối thay đổi role ngoài phạm vi quản lý: {name}")
        cur.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(role, password))
        cur.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(db, role))
        cur.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
        if kind == "account":
            cur.execute(sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON users, roles, permissions, "
                "role_permissions, refresh_tokens TO {}"
            ).format(role))
            cur.execute(sql.SQL("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {}").format(role))
        elif kind == "operational":
            # Loader cần bảng tạm khi COPY. Thu hồi quyền mặc định để DE không được hưởng qua PUBLIC.
            cur.execute(sql.SQL("REVOKE TEMP ON DATABASE {} FROM PUBLIC").format(db))
            cur.execute(sql.SQL("GRANT TEMP ON DATABASE {} TO {}").format(db, role))
            cur.execute(sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON delivery_orders, pickup_orders TO {}"
            ).format(role))
        else:
            cur.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(role))
            cur.execute(sql.SQL("GRANT SELECT ON delivery_orders, pickup_orders TO {}").format(role))
            cur.execute(sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(role))
            # Kiểm tra quyền thực tế vì người dùng có thể tắt chế độ chỉ đọc mặc định.
            cur.execute("""
                SELECT has_database_privilege(%s, current_database(), 'CREATE,TEMP')
                    OR has_schema_privilege(%s, 'public', 'CREATE')
                    OR EXISTS (SELECT FROM pg_class WHERE relnamespace = 'public'::regnamespace
                       AND relkind IN ('r', 'p', 'v', 'f')
                       AND has_table_privilege(%s, oid,
                                               'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'))
            """, (name, name, name))
            if cur.fetchone()[0]:
                raise ValueError("Tài khoản DE còn quyền ghi")


def main() -> None:
    """Dùng --runtime để cấp quyền cho backend. Mặc định tạo và thử đăng nhập bằng tài khoản DE."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", choices=["account", "operational"])
    args = parser.parse_args()
    # DE dùng cùng máy chủ Operational nhưng có thông tin đăng nhập riêng.
    prefix = (args.runtime or "operational").upper()
    env = os.environ
    user_key = prefix + "_DB" if args.runtime else "DE_READER"
    name = env[user_key + "_USERNAME"]
    password = env[user_key + "_PASSWORD"]
    params = dict(host=env[prefix + "_DB_HOST"], dbname=env[prefix + "_DB_NAME"], connect_timeout=5)
    with psycopg.connect(**params, user="postgres", password=env[prefix + "_ADMIN_PASSWORD"]) as conn:
        provision(conn, name, password, args.runtime or "reader")
    if not args.runtime:
        with psycopg.connect(**params, user=name, password=password) as reader:
            for table in ("delivery_orders", "pickup_orders"):
                if not reader.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(
                    sql.Identifier(table)
                )).fetchone():
                    raise ValueError(f"{table} trống")
        print("DE đã kết nối và đọc được cả hai bảng Operational.")


if __name__ == "__main__":
    main()
