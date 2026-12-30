import { useLayoutEffect, useRef, useState } from "react";
import { Button, Metrics } from "../../components/ui/Controls";
import { reportFor } from "../../services/logistics";
import type { Filters, Gold } from "../../types/logistics";
import { drawCharts } from "./charts";
import { useLanguage } from "../../hooks/useLanguage";

type Summary = {
  modeData: Gold["compare-modes"];
  courierData: Gold["couriers"];
};
function Indicators({ data }: { data: Summary }) {
  const modes = data.modeData.overall;
  return (
    <>
      <p className="analysis-note">
        {useLanguage() === "en"
          ? "All dates · Both task types"
          : "Toàn kỳ · Cả hai nghiệp vụ"}
      </p>
      <Metrics
        items={[
          {
            label: "Tổng tác vụ",
            value: modes.reduce((sum, r) => sum + r.task_count, 0),
          },
          {
            label: "Giao hàng",
            value: modes.find((r) => r.task_type === "delivery")?.task_count,
          },
          {
            label: "Lấy hàng",
            value: modes.find((r) => r.task_type === "pickup")?.task_count,
          },
          {
            label: "Nhóm nhân viên giao nhận",
            value: data.courierData.summary.total_couriers,
            note: "Theo nhân viên, thành phố và nghiệp vụ",
          },
        ]}
      />
    </>
  );
}

type Base = Pick<Filters, "view" | "city" | "taskType" | "from" | "to">;
export function Report({ view, city, taskType, from, to }: Base) {
  const language = useLanguage();
  const canvas = useRef<HTMLDivElement>(null);
  const [options, setOptions] = useState({
    limit: "30",
    sort: "total_tasks",
    mode: "delivery" as Filters["mode"],
    courierType: taskType,
  });
  const [summary, setSummary] = useState<Summary | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [attempt, retry] = useState(0);
  useLayoutEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const target = canvas.current!;
    const filters = {
      ...options,
      view,
      city,
      taskType,
      from,
      to,
      mode: taskType === "all" ? options.mode : taskType,
    };
    setBusy(true);
    setError("");
    async function load() {
      const report = await reportFor(filters, signal);
      if (signal.aborted) return;
      const next = document.createElement("div");
      next.className = "analysis-content";
      await drawCharts(
        next,
        report,
        filters,
        (key: keyof typeof options, value: string) =>
          setOptions((prev) => ({ ...prev, [key]: value })),
        signal,
      );
      if (signal.aborted) return;
      target.replaceChildren(next);
      setSummary(
        report.modeData && report.courierData
          ? { modeData: report.modeData, courierData: report.courierData }
          : null,
      );
      setBusy(false);
      if (location.hash)
        document.getElementById(location.hash.slice(1))?.scrollIntoView();
    }
    load().catch((reason) => {
      if (signal.aborted) return;
      target.replaceChildren();
      setSummary(null);
      setBusy(false);
      setError(
        reason instanceof Error ? reason.message : "Không tải được dữ liệu.",
      );
    });
    return () => controller.abort();
  }, [view, city, taskType, from, to, options, language, attempt]);
  return (
    <>
      <p
        role="status"
        className={busy ? "analysis-status vx-loading" : "analysis-status"}
      >
        {busy ? "Đang tải dữ liệu…" : error}
      </p>
      <div
        className="analysis-content"
        aria-busy={busy || undefined}
        inert={busy}
      >
        {error && (
          <Button
            className="analysis-button"
            onClick={() => retry((n) => n + 1)}
          >
            Thử lại
          </Button>
        )}
        {summary && <Indicators data={summary} />}
        <div ref={canvas} style={{ display: "contents" }} />
      </div>
    </>
  );
}
