const de = process.env.DE_API_URL || "http://127.0.0.1:8080";
const prefect = process.env.PREFECT_API_URL || "http://127.0.0.1:4200/api";

// DE reopens DuckDB in write mode when initializing /warehouse/sql.
// Gold queries can run together. Silver needs exclusive access, including
// while DuckDB initializes. A new reader always waits for queued writers.
let writer = Promise.resolve();
const readers = new Set<Promise<void>>();
function shared<T>(operation: () => Promise<T>) {
  const result = writer.then(operation);
  const done = result.then(
    () => {},
    () => {},
  );
  readers.add(done);
  void done.then(() => readers.delete(done));
  return result;
}
function exclusive<T>(operation: () => Promise<T>) {
  const result = Promise.all([writer, ...readers]).then(operation);
  writer = result.then(
    () => {},
    () => {},
  );
  return result;
}

async function post(url: string, payload: object) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(12000),
  });
  if (!response.ok) throw new Error("DE unavailable");
  return response.json();
}

export function gold(endpoint: string, query: string, signal: AbortSignal) {
  return shared(async () => {
    const response = await fetch(de + "/api/v1/logistics/" + endpoint + query, {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.any([signal, AbortSignal.timeout(12000)]),
    });
    return {
      status: response.status,
      data: response.ok ? await response.json() : { error: "DE unavailable" },
    };
  });
}

function warehouse(sql: string): Promise<Record<string, unknown>[]> {
  return exclusive(
    async () =>
      (await post(de + "/warehouse/sql", { sql, max_rows: 5000 })).rows,
  );
}

type Run = {
  id: string;
  name: string;
  state_type: string;
  start_time: string;
  total_run_time: number;
};
function summary({ name, state_type, start_time, total_run_time }: Run) {
  return { name, state_type, start_time, total_run_time };
}
export async function pipeline() {
  const runs: Run[] = await post(prefect + "/flow_runs/filter", {
    flows: { name: { any_: ["build-logistics-medallion"] } },
    sort: "START_TIME_DESC",
    limit: 5,
  });
  return Promise.all(
    runs.map(async (run) => {
      const tasks: Run[] = await post(prefect + "/task_runs/filter", {
        flow_runs: { id: { any_: [run.id] } },
        limit: 100,
      });
      return { ...summary(run), tasks: tasks.map(summary) };
    }),
  );
}

const cities = [
  {
    city: "Chongqing",
    center: [106.55, 29.56],
    bounds: [
      [105.2, 28.1],
      [110.3, 32.3],
    ],
  },
  {
    city: "Hangzhou",
    center: [120.16, 30.27],
    bounds: [
      [118.3, 29.1],
      [121, 30.7],
    ],
  },
  {
    city: "Jilin",
    center: [126.555, 43.87],
    bounds: [
      [125.5, 42],
      [131.3, 45],
    ],
  },
  {
    city: "Shanghai",
    center: [121.47, 31.23],
    bounds: [
      [120.8, 30.6],
      [122.2, 31.9],
    ],
  },
  {
    city: "Yantai",
    center: [121.45, 37.46],
    bounds: [
      [119.5, 36.2],
      [122, 38.5],
    ],
  },
];
const scope = process.env.VASHA_MAP_CITIES?.split(",");
export const geography = cities.filter(
  ({ city }) => !scope || scope.includes(city),
);
export class InvalidFilter extends Error {}
function validDate(value: string) {
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    Number.isFinite(Date.parse(value)) &&
    new Date(value).toISOString().slice(0, 10) === value
  );
}
function windowFilter(params: URLSearchParams, day: string) {
  const end = params.get("end") ?? day;
  const hour = Number(params.get("hour") ?? 24);
  const type = params.get("task_type") ?? "all";
  if (
    !validDate(day) ||
    !validDate(end) ||
    end < day ||
    !Number.isInteger(hour) ||
    hour < 1 ||
    hour > 24 ||
    !["all", "pickup", "delivery"].includes(type)
  )
    throw new InvalidFilter();
  const where =
    `event_date BETWEEN DATE '${day}' AND DATE '${end}' AND hour_of_day < ${hour}` +
    (type === "all" ? "" : ` AND task_type='${type}'`);
  return { where, end };
}
const source =
  "FROM silver.unified_tasks WHERE is_valid_coord AND event_date IS NOT NULL";
export async function tasks(params: URLSearchParams) {
  const item = geography.find((r) => r.city === params.get("city"));
  if (!item) throw new InvalidFilter();
  const from = source + ` AND city='${item.city}'`;
  const day = params.get("day");
  if (!day)
    return warehouse(
      `SELECT event_date AS day,count(*) AS n ${from} GROUP BY event_date ORDER BY day`,
    );
  return warehouse(`SELECT order_id,courier_key,region_id,task_type,lat,lng,accept_dt,finish_dt,
    is_valid_duration,count(*) OVER () AS total ${from} AND ${windowFilter(params, day).where}
    ORDER BY accept_dt,task_type,order_id LIMIT 5000`);
}
export async function overview(params: URLSearchParams) {
  if (!geography.length) return { cities: [] };
  const from =
    source +
    " AND city IN (" +
    geography.map((r) => "'" + r.city + "'").join(",") +
    ")";
  let day = params.get("day");
  if (!day) {
    const [row] =
      await warehouse(`SELECT event_date AS day ${from} GROUP BY event_date
      ORDER BY count(DISTINCT city) DESC,count(*) DESC,event_date DESC LIMIT 1`);
    if (!row) return { cities: [] };
    day = String(row.day);
  }
  const { where, end } = windowFilter(params, day);
  const cities =
    await warehouse(`WITH catalog AS (SELECT DISTINCT city ${from}),
    stats AS (SELECT city,count(*) AS tasks,count(DISTINCT courier_key) AS groups_count,
    count(*) FILTER (WHERE task_type='pickup') AS pickup,count(*) FILTER (WHERE task_type='delivery') AS delivery,
    count(DISTINCT event_date) AS days,min(lng) AS west,min(lat) AS south,max(lng) AS east,max(lat) AS north
    ${from} AND ${where} GROUP BY city)
    SELECT * FROM catalog LEFT JOIN stats USING (city) ORDER BY city`);
  return { cities, day, end };
}
