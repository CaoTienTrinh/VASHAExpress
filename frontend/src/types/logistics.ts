export type TaskType = "delivery" | "pickup";
export type ReportView =
  "overview" | "trends" | "regions" | "quality" | "operations";
export type Filters = {
  view: ReportView;
  city: string;
  taskType: TaskType | "all";
  from: string;
  to: string;
  mode: TaskType;
  courierType: TaskType | "all";
  limit: string;
  sort: string;
};
type Daily = { event_date: string; task_count: number };
type Mode = {
  task_type: TaskType;
  task_count: number;
  avg_duration_min: number | null;
};
type Area = { city: string; task_count: number };
type Courier = {
  courier_id: string | number;
  city: string;
  task_type: TaskType;
  total_tasks: number;
  tasks_per_active_day: number;
  active_days: number;
  avg_duration_min: number | null;
};
type Sla = {
  early_pct: number | null;
  in_window_pct: number | null;
  late_pct: number | null;
};
type Duration = {
  distribution_buckets: { duration_bucket: string; task_count: number }[];
};
export type Gold = {
  "time-trend": { daily: Daily[] };
  "compare-modes": {
    overall: Mode[];
    by_hour: unknown[];
    by_city: (Mode & { city: string })[];
  };
  regions: {
    by_city: Area[];
    top_regions: (Area & { region_id: string | number })[];
  };
  couriers: { couriers: Courier[]; summary: { total_couriers: number } };
  "delivery-duration": Duration;
  "pickup-duration": Duration;
  "pickup-sla": { overall: Sla; by_city: Sla[]; by_hour: Sla[] };
};
export type { Daily };
