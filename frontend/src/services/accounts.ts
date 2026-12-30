export interface Account {
  id: string;
  name: string;
  username: string;
  role: string;
  email: string;
  change: boolean;
}
export interface Member {
  id: string;
  username: string;
  full_name: string | null;
  email: string | null;
  role: { id: string; name: string };
  is_active: boolean;
  created_at: string;
}
interface Profile extends Omit<Member, "created_at"> {
  must_change_password: boolean;
}
export interface Detail extends Member {
  must_change_password: boolean;
  last_login_at: string | null;
}
export interface Role {
  id: string;
  name: string;
  description: string | null;
}
export interface Permission {
  id: string;
  code: string;
  description: string | null;
}
export interface UserPage {
  items: Member[];
  pagination: { total_items: number; total_pages: number };
}
const root = "/api/v1/";
let refreshing: Promise<Response> | undefined;
export async function authenticatedFetch(url: string, init: RequestInit = {}) {
  const send = () => fetch(url, { cache: "no-store", ...init });
  let response = await send();
  if (response.status === 401) {
    refreshing ??= fetch(root + "auth/refresh", { method: "POST" }).finally(
      () => {
        refreshing = undefined;
      },
    );
    const refresh = await refreshing;
    response = refresh.ok ? await send() : refresh;
    if (response.status === 401 && location.pathname !== "/login.html")
      location.replace("/login.html");
  }
  return response;
}
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}
export async function request<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const send = path.startsWith("auth/") ? fetch : authenticatedFetch;
  const response = await send(root + path, {
    method,
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
    ...(body
      ? {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {}),
  });
  const result = await response.json().catch(() => null);
  if (!response.ok || !result?.success)
    throw new ApiError(
      result?.message || "Không kết nối được máy chủ tài khoản.",
      response.status,
    );
  return result.data;
}
export function message(error: unknown) {
  return error instanceof ApiError
    ? error.message
    : "Không kết nối được máy chủ tài khoản. Hãy thử lại.";
}
function account(p: Profile): Account {
  return {
    id: p.id,
    name: p.full_name || p.username,
    email: p.email || "",
    username: p.username,
    role: p.role.name,
    change: p.must_change_password,
  };
}
export const accounts = {
  current: () => request<Profile>("users/me").then(account),
  signIn: (username: string, password: string) =>
    request<Profile>("auth/login", "POST", { username, password }).then(
      account,
    ),
  signOut: () => request("auth/logout", "POST"),
  changePassword: (current_password: string, new_password: string) =>
    request("users/me/password", "PATCH", { current_password, new_password }),
  update: (
    id: string,
    fields: { full_name: string; email: string | null; role_id?: string },
  ) => request<Detail>("users/" + id, "PATCH", fields),
};
