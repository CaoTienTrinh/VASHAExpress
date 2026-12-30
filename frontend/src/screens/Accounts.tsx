import { Modal } from "../components/ui/Modal";
import { Button, DataTable } from "../components/ui/Controls";
import { useState, useEffect, type FormEvent } from "react";
import {
  accounts,
  message,
  request,
  type Detail,
  type Role,
  type Permission,
  type UserPage,
} from "../services/accounts";
import { useSession } from "../contexts/Session";
import { Icon, initials, heading } from "../components/Common";

function useRecords<T>(path: string, revision: number) {
  const [result, setResult] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    let live = true;
    setResult({});
    const timer = setTimeout(
      () =>
        request<T>(path)
          .then((data) => {
            if (live) setResult({ data });
          })
          .catch((e) => {
            if (live) setResult({ error: message(e) });
          }),
      path.includes("search=") ? 250 : 0,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [path, revision]);
  return result;
}

export default function Accounts({ roles }: { roles: boolean }) {
  const { user, update } = useSession();
  const [revision, reload] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, fail] = useState("");
  const [notice, notify] = useState("");
  const [editor, edit] = useState<Detail | "new" | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [filters, setFilters] = useState({
    search: "",
    role_id: "",
    is_active: "",
    page: "1",
  });
  const catalog = useRecords<Role[]>("roles", revision);
  const list = catalog.data ?? [];
  async function run(job: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    fail("");
    notify("");
    try {
      await job();
    } catch (e) {
      fail(message(e));
    } finally {
      setBusy(false);
      setConfirm(false);
    }
  }
  function refresh(text: string) {
    notify(text);
    reload((n) => n + 1);
  }
  const current = editor === "new" ? null : editor;
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const value = (key: string) => String(fields.get(key) ?? "");
    const body = {
      full_name: value("name").trim(),
      email: value("email").trim() || null,
      role_id: value("role_id"),
    };
    void run(async () => {
      const saved = current
        ? await accounts.update(current.id, body)
        : await request<Detail>("users", "POST", {
            ...body,
            username: value("username").trim(),
            password: value("password"),
          });
      if (saved.id === user.id) {
        if (saved.role.name !== user.role) return location.reload();
        update({
          ...user,
          name: saved.full_name || saved.username,
          email: saved.email || "",
        });
      }
      edit(saved);
      refresh(
        current
          ? "Đã lưu thay đổi."
          : "Đã tạo tài khoản. Người dùng cần đổi mật khẩu khi đăng nhập lần đầu.",
      );
    });
  }
  const status = (
    <div id="va-status" className="va-status" role="status">
      {error || catalog.error ? (
        <span className="va-error">{error || catalog.error}</span>
      ) : (
        notice
      )}
    </div>
  );
  if (roles)
    return (
      <>
        <Roles {...{ list, busy, run, refresh, revision }} />
        {status}
      </>
    );
  if (editor) {
    const self = current?.id === user.id;
    return (
      <>
        {heading(
          current ? "Thông tin tài khoản" : "Tạo tài khoản",
          current
            ? current.username +
                " · " +
                (current.is_active ? "Đang hoạt động" : "Đã vô hiệu hóa")
            : "Người dùng sẽ đổi mật khẩu trong lần đăng nhập đầu tiên.",
        )}
        <form
          id="va-account-form"
          className="va-form"
          onSubmit={save}
          key={current?.id ?? "new"}
        >
          <div className="va-fields">
            <label>
              Họ và tên
              <input
                name="name"
                required
                maxLength={255}
                defaultValue={current?.full_name ?? ""}
              />
            </label>
            <label>
              Tên đăng nhập
              <input
                name="username"
                required
                disabled={!!current}
                maxLength={100}
                defaultValue={current?.username}
              />
            </label>
            <label>
              Email
              <input
                type="email"
                name="email"
                maxLength={255}
                defaultValue={current?.email ?? ""}
              />
            </label>
            <label>
              Vai trò
              <select
                required
                name="role_id"
                key={list.length}
                defaultValue={
                  current?.role.id ??
                  list.find((r) => r.name === "USER")?.id ??
                  ""
                }
              >
                <option value="" disabled>
                  Chọn vai trò
                </option>
                {list.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </label>
            {!current && (
              <label className="va-wide">
                Mật khẩu khởi tạo
                <input
                  type="password"
                  autoComplete="new-password"
                  required
                  minLength={8}
                  maxLength={128}
                  name="password"
                  placeholder="Từ 8 đến 128 ký tự"
                />
              </label>
            )}
          </div>
          {current && (
            <p className="va-small">
              Đăng nhập gần nhất ·{" "}
              {current.last_login_at
                ? new Date(current.last_login_at).toLocaleString("vi-VN")
                : "Chưa đăng nhập"}
              {current.must_change_password ? " · Cần đổi mật khẩu" : ""}
            </p>
          )}
          <div className="va-actions">
            <Button
              type="submit"
              disabled={busy || !list.length}
              data-action="submitForm"
              className="va-button va-primary"
            >
              {current ? "Lưu thay đổi" : "Tạo tài khoản"}
            </Button>
            <Button
              disabled={busy}
              onClick={() => {
                edit(null);
                fail("");
                notify("");
              }}
            >
              Về danh sách
            </Button>
            {current && !self && (
              <Button
                disabled={busy}
                data-action={current.is_active ? "deactivate" : "activate"}
                onClick={() => setConfirm(true)}
              >
                {current.is_active ? "Vô hiệu hóa" : "Kích hoạt"}
              </Button>
            )}
          </div>
        </form>
        {current && confirm && (
          <Modal
            title={
              current.is_active
                ? "Vô hiệu hóa tài khoản?"
                : "Kích hoạt tài khoản?"
            }
            onCancel={() => setConfirm(false)}
          >
            <p>{current.username}</p>
            <div className="va-actions">
              <Button
                disabled={busy}
                data-action="cancel"
                onClick={() => setConfirm(false)}
              >
                Hủy
              </Button>
              <Button
                disabled={busy}
                data-action="confirmStatus"
                onClick={() =>
                  run(async () => {
                    await request("users/" + current.id + "/status", "PATCH", {
                      is_active: !current.is_active,
                    });
                    edit({ ...current, is_active: !current.is_active });
                    refresh("Đã cập nhật trạng thái.");
                  })
                }
              >
                Xác nhận
              </Button>
            </div>
          </Modal>
        )}
        {status}
      </>
    );
  }
  return (
    <>
      {heading(
        "Quản lý tài khoản",
        "Tìm người dùng, cập nhật vai trò và trạng thái truy cập.",
        <Button
          className="va-button va-primary"
          disabled={busy || !list.length}
          data-action="create"
          onClick={() => {
            edit("new");
            fail("");
            notify("");
          }}
        >
          <Icon name="plus" /> Tạo tài khoản
        </Button>,
      )}
      <section className="va-content">
        <div className="va-toolbar">
          <label className="va-search">
            Tìm tài khoản
            <input
              id="va-search"
              type="search"
              maxLength={255}
              value={filters.search}
              onChange={(e) =>
                setFilters({ ...filters, search: e.target.value, page: "1" })
              }
            />
          </label>
          <label className="va-filter">
            Vai trò
            <select
              id="va-role"
              value={filters.role_id}
              onChange={(e) =>
                setFilters({ ...filters, role_id: e.target.value, page: "1" })
              }
            >
              <option value="">Tất cả</option>
              {list.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </label>
          <label className="va-filter">
            Trạng thái
            <select
              id="va-active"
              value={filters.is_active}
              onChange={(e) =>
                setFilters({ ...filters, is_active: e.target.value, page: "1" })
              }
            >
              <option value="">Tất cả</option>
              <option value="true">Đang hoạt động</option>
              <option value="false">Đã vô hiệu hóa</option>
            </select>
          </label>
        </div>
        <Users
          query={new URLSearchParams(
            Object.entries(filters).filter(([, v]) => v),
          ).toString()}
          page={Number(filters.page)}
          revision={revision}
          go={(page) => setFilters({ ...filters, page: String(page) })}
          open={(id) =>
            run(async () => edit(await request<Detail>("users/" + id)))
          }
        />
      </section>
      {status}
    </>
  );
}

function Users({
  query,
  page,
  revision,
  go,
  open,
}: {
  query: string;
  page: number;
  revision: number;
  go: (page: number) => void;
  open: (id: string) => void;
}) {
  const { data, error } = useRecords<UserPage>("users?" + query, revision);
  if (!data)
    return (
      <p role="status" className="va-empty">
        {error || "Đang tải tài khoản…"}
      </p>
    );
  return (
    <div id="va-results">
      <div className="va-table-wrap">
        <DataTable
          headers={[
            "Tài khoản",
            "Vai trò",
            "Trạng thái",
            "Ngày tạo",
            "Thao tác",
          ]}
        >
          {data.items.map((u) => (
            <tr key={u.id}>
              <td>
                <div className="va-name">
                  <span className="va-avatar">
                    {initials(u.full_name || u.username)}
                  </span>
                  <div>
                    <strong>{u.full_name}</strong>
                    <div className="va-small">{u.username}</div>
                  </div>
                </div>
              </td>
              <td>{u.role.name}</td>
              <td>
                <span
                  className={"va-badge " + (u.is_active ? "" : "va-inactive")}
                >
                  {u.is_active ? "Đang hoạt động" : "Đã vô hiệu hóa"}
                </span>
              </td>
              <td>{new Date(u.created_at).toLocaleDateString("vi-VN")}</td>
              <td>
                <button className="va-link" onClick={() => open(u.id)}>
                  Chi tiết
                </button>
              </td>
            </tr>
          ))}
        </DataTable>
      </div>
      <div className="va-table-foot">
        {data.pagination.total_items} tài khoản · Trang {page} /{" "}
        {data.pagination.total_pages || 1}
        <Button disabled={page <= 1} onClick={() => go(page - 1)}>
          Trước
        </Button>
        <Button
          disabled={page >= data.pagination.total_pages}
          onClick={() => go(page + 1)}
        >
          Sau
        </Button>
      </div>
    </div>
  );
}

type RoleProps = {
  list: Role[];
  busy: boolean;
  run: (job: () => Promise<void>) => Promise<void>;
  refresh: (s: string) => void;
  revision: number;
};
function Roles({ list, busy, run, refresh, revision }: RoleProps) {
  const [selected, select] = useState<string>();
  if (!list.length) return <p role="status">Đang tải vai trò…</p>;
  const role = list.find((r) => r.id === (selected ?? list[0]?.id));
  const fixed = role && ["ADMIN", "USER"].includes(role.name);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void run(async () => {
      const saved = await request<Role>(
        role ? "roles/" + role.id : "roles",
        role ? "PATCH" : "POST",
        {
          name: data.get("name"),
          description: data.get("description") || null,
        },
      );
      select(saved.id);
      refresh("Đã lưu vai trò.");
    });
  }
  return (
    <>
      {heading(
        "Vai trò & phân quyền",
        "Các thao tác quản trị yêu cầu cả vai trò ADMIN và quyền tương ứng. Gán quyền cho vai trò khác không mở trang quản trị.",
      )}
      <div className="va-toolbar">
        <label>
          Vai trò
          <select
            id="role-picker"
            value={role?.id ?? ""}
            disabled={busy}
            onChange={(e) => select(e.target.value)}
          >
            {list.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
            <option value="">Tạo vai trò mới</option>
          </select>
        </label>
      </div>
      <form key={role?.id ?? "new"} onSubmit={submit} className="va-form">
        <div className="va-fields">
          <label>
            Tên vai trò
            <input
              required
              name="name"
              maxLength={50}
              readOnly={fixed}
              defaultValue={role?.name}
            />
          </label>
          <label>
            Mô tả
            <input name="description" defaultValue={role?.description ?? ""} />
          </label>
        </div>
        <div className="va-actions">
          <Button
            className="va-button va-primary"
            disabled={busy || !list.length}
            type="submit"
          >
            {role ? "Lưu vai trò" : "Tạo vai trò"}
          </Button>
          {role && !fixed && (
            <Button
              disabled={busy}
              onClick={() => {
                if (window.confirm("Xóa vai trò " + role.name + "?"))
                  void run(async () => {
                    await request("roles/" + role.id, "DELETE");
                    select(undefined);
                    refresh("Đã xóa vai trò.");
                  });
              }}
            >
              Xóa vai trò
            </Button>
          )}
        </div>
      </form>
      {role && (
        <Grants
          key={"grants-" + role.id}
          {...{ role, busy, run, refresh, revision }}
        />
      )}
    </>
  );
}
function Grants({
  role,
  busy,
  run,
  refresh,
  revision,
}: Omit<RoleProps, "list"> & { role: Role }) {
  const path = "roles/" + role.id + "/permissions";
  const all = useRecords<Permission[]>("permissions", 0);
  const granted = useRecords<Permission[]>(path, revision);
  if (!all.data || !granted.data)
    return (
      <p role="status">{all.error || granted.error || "Đang tải quyền…"}</p>
    );
  const admin = role.name === "ADMIN";
  return (
    <>
      <hr className="va-rule" />
      <form
        className="va-form"
        onSubmit={(event) => {
          event.preventDefault();
          const permission_ids = new FormData(event.currentTarget).getAll(
            "permission",
          );
          void run(async () => {
            await request(path, "PUT", { permission_ids });
            refresh("Đã lưu quyền của " + role.name + ".");
          });
        }}
      >
        <h2>Quyền của {role.name}</h2>
        <div className="va-fields">
          {all.data.map((p) => (
            <label className="va-check" key={p.id}>
              <input
                name="permission"
                type="checkbox"
                disabled={admin || busy}
                value={p.id}
                defaultChecked={granted.data?.some((g) => g.id === p.id)}
              />
              {p.description || p.code}
            </label>
          ))}
        </div>
        {admin ? (
          <p>Quyền quản trị thiết yếu được bảo vệ.</p>
        ) : (
          <div>
            <Button type="submit" disabled={busy}>
              Lưu quyền
            </Button>
          </div>
        )}
      </form>
    </>
  );
}
