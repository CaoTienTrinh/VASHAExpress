import {
  geography,
  gold,
  InvalidFilter,
  overview,
  pipeline,
  tasks,
} from "../../../../server/de";

const allowed = new Set([
  "time-trend",
  "compare-modes",
  "regions",
  "couriers",
  "delivery-duration",
  "pickup-duration",
  "pickup-sla",
  "spatial-density",
]);
function json(data: unknown, status = 200) {
  return Response.json(data, {
    status,
    headers: { "Cache-Control": "no-store" },
  });
}
export async function GET(
  request: Request,
  context: { params: Promise<{ endpoint: string }> },
) {
  const { endpoint } = await context.params;
  const url = new URL(request.url);
  const cookie = request.headers
    .get("cookie")
    ?.split(/;\s*/)
    .find((value) => value.startsWith("access_token="));
  if (!cookie) return json({ error: "Chưa đăng nhập" }, 401);
  try {
    const auth = await fetch(
      (process.env.ACCOUNT_API_ORIGIN || "http://127.0.0.1:8000") +
        "/api/v1/users/me",
      {
        headers: { cookie },
        cache: "no-store",
        signal: AbortSignal.timeout(5000),
        redirect: "error",
      },
    );
    if (!auth.ok)
      return json(
        { error: "Không xác thực được phiên" },
        auth.status === 401 ? 401 : 503,
      );
    const { data } = await auth.json();
    if (!data?.is_active || data.must_change_password !== false)
      return json({ error: "Cần đổi mật khẩu" }, 403);
  } catch {
    return json({ error: "Máy chủ tài khoản chưa sẵn sàng" }, 503);
  }
  try {
    switch (endpoint) {
      case "map-geography":
        return json(geography);
      case "map-overview":
        return json(await overview(url.searchParams));
      case "map-tasks":
        return json(await tasks(url.searchParams));
      case "map-pipeline":
        return json(await pipeline());
    }
    if (!allowed.has(endpoint)) return json({ error: "Unknown endpoint" }, 404);
    const { data, status } = await gold(endpoint, url.search, request.signal);
    return json(data, status);
  } catch (error) {
    if (error instanceof InvalidFilter)
      return json({ error: "Invalid map filter" }, 400);
    return json({ error: "DE unavailable" }, 502);
  }
}
