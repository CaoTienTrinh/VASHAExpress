import type { TaskType } from "../types/logistics";
export const cities = ["Chongqing", "Hangzhou", "Jilin", "Shanghai", "Yantai"];
export function taskType(value: string | null): TaskType | "all" {
  return value === "delivery" || value === "pickup" ? value : "all";
}
export function workspaceQuery(search: string, next: string) {
  const q = new URLSearchParams(search);
  const start = q.get("date_from") || q.get("day");
  const end = q.get("date_to") || q.get("end");
  for (const key of ["section", "tool", "day", "end", "date_from", "date_to"])
    q.delete(key);
  if (next === "map") {
    if (start || end) {
      q.set("day", start || end!);
      q.set("end", end || start!);
    }
  } else {
    q.delete("hour");
    if (start) q.set("date_from", start);
    if (end) q.set("date_to", end);
  }
  q.set("view", next);
  return q;
}
