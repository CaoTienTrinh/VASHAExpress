import { authenticatedFetch } from "./accounts";
import type { Daily, Filters, Gold } from "../types/logistics";
function combine(delivery: Daily[], pickup: Daily[]) {
  const rows = new Map<
    string,
    { id: string; delivery: number; pickup: number }
  >();
  for (const [kind, days] of [
    ["delivery", delivery],
    ["pickup", pickup],
  ] as const) {
    for (const { event_date: id, task_count } of days) {
      const row = rows.get(id) ?? { id, delivery: 0, pickup: 0 };
      row[kind] = task_count;
      rows.set(id, row);
    }
  }
  return [...rows.values()].sort((a, b) => a.id.localeCompare(b.id));
}

export async function reportFor(
  { view, city, taskType, from, to, mode, courierType, limit, sort }: Filters,
  signal: AbortSignal,
) {
  async function read<K extends keyof Gold>(
    endpoint: K,
    query: Record<string, string> = {},
  ): Promise<Gold[K]> {
    const params = new URLSearchParams(
      Object.entries({ city, ...query }).filter(([, v]) => v),
    );
    const response = await authenticatedFetch(
      "/api/logistics/" + endpoint + "?" + params,
      {
        signal,
        cache: "no-store",
      },
    );
    if (!response.ok)
      throw Error(
        response.status === 503
          ? "Kho Gold chưa sẵn sàng."
          : "Không tải được dữ liệu từ FastAPI. Hãy thử lại.",
      );
    return response.json();
  }
  const valid = !from || !to || from <= to;
  const period = { date_from: from, date_to: to };
  const modes = () => read("compare-modes");
  const regions = () =>
    read("regions", { task_type: taskType, top_regions: city ? "200" : "25" });
  const staffFor = (sort_by: string, n = "10") =>
    read("couriers", { task_type: courierType, limit: n, sort_by });
  const daily = async (kind: string): Promise<Daily[]> =>
    !valid || (taskType !== "all" && taskType !== kind)
      ? []
      : (await read("time-trend", { ...period, task_type: kind })).daily;
  const series = async () =>
    combine(...(await Promise.all([daily("delivery"), daily("pickup")])));
  switch (view) {
    case "overview": {
      const [modeData, courierData, regional, points, pickupQuality] =
        await Promise.all([
          modes(),
          read("couriers", { task_type: "all", limit: "1" }),
          regions(),
          series(),
          read("pickup-sla"),
        ]);
      return { modeData, courierData, regional, points, pickupQuality };
    }
    case "trends": {
      const [modeData, points, duration] = await Promise.all([
        modes(),
        series(),
        read(`${mode}-duration`),
      ]);
      return { modeData, points, buckets: duration.distribution_buckets };
    }
    case "regions": {
      const [modeData, regional] = await Promise.all([modes(), regions()]);
      return { modeData, regional };
    }
    case "quality":
      return { pickupQuality: valid ? await read("pickup-sla", period) : null };
    case "operations": {
      const staff = staffFor(sort, limit);
      const ranking = (key: string) =>
        key === sort
          ? staff.then((data) => ({ couriers: data.couriers.slice(0, 10) }))
          : staffFor(key);
      const [modeData, rows, total, rate] = await Promise.all([
        modes(),
        staff,
        ranking("total_tasks"),
        ranking("tasks_per_active_day"),
      ]);
      return { modeData, staff: rows, rankings: { total, rate } };
    }
    default:
      throw Error("Unknown report");
  }
}
