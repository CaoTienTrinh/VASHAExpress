import { useLayoutEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Icon } from "../../components/Common";
import { Button, Field } from "../../components/ui/Controls";
import { useLanguage } from "../../hooks/useLanguage";
import { cities, taskType } from "../../utils/workspaceQuery";
import type { ReportView } from "../../types/logistics";
import { Report } from "./Report";
import { scopeNote } from "./scope";
import { sections, moduleView } from "./modules";
import "../../styles/analysis.css";
import "../../styles/insights.css";
import "../../styles/spatial.css";

const tabs: Record<ReportView, [string, string]> = {
  overview: ["Tổng quan", "Phân tích hoạt động giao nhận"],
  trends: ["Thời gian", "Khối lượng giao nhận theo thời gian"],
  regions: ["Khu vực", "So sánh giữa các khu vực"],
  operations: ["Chi tiết vận hành", "Chi tiết vận hành"],
  quality: ["Chất lượng dịch vụ", "Chất lượng dịch vụ"],
};
function Module({ id }: { id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const root = ref.current!;
    const controller = new AbortController();
    void moduleView(root, id, controller.signal);
    return () => {
      controller.abort();
      root.replaceChildren();
    };
  }, [id]);
  return <div ref={ref} style={{ display: "contents" }} />;
}
export default function Dashboard() {
  const params = useSearchParams();
  const language = useLanguage();
  const [expanded, toggle] = useState(true);
  const [resetKey, reset] = useState(0);
  const id = params.get("section") || "overview";
  const module = Object.hasOwn(sections, id);
  const view = Object.hasOwn(tabs, id) ? (id as ReportView) : "overview";
  const city = cities.find((c) => c === params.get("city")) || "";
  const mode = taskType(params.get("task_type"));
  const from = params.get("date_from") || "",
    to = params.get("date_to") || "";
  const dates = view !== "operations" && view !== "regions";
  function change(key: string, value: string) {
    const q = new URLSearchParams(location.search);
    if (value) q.set(key, value);
    else q.delete(key);
    history.replaceState(null, "", "?" + q);
  }
  function clear() {
    const q = new URLSearchParams(location.search);
    for (const key of ["city", "task_type", "date_from", "date_to"])
      q.delete(key);
    history.replaceState(null, "", "?" + q);
    reset((n) => n + 1);
  }
  function link(key: string, name: string, active: boolean, icon = false) {
    const q = new URLSearchParams(params.toString());
    if (key === "overview") q.delete("section");
    else q.set("section", key);
    const href = "?" + q;
    return (
      <a
        key={key}
        href={href}
        aria-current={active ? "page" : undefined}
        onClick={(e) => {
          if (e.ctrlKey || e.shiftKey || e.altKey || e.metaKey) return;
          e.preventDefault();
          if (!active) history.pushState(null, "", href);
        }}
      >
        {icon && <Icon name={key} />}
        {name}
      </a>
    );
  }
  const summary = [
    city,
    view !== "quality" &&
      mode !== "all" &&
      (mode === "delivery" ? "Giao hàng" : "Lấy hàng"),
    dates && from && "≥ " + from,
    dates && to && "≤ " + to,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <div
      className={
        view === "overview" && !module
          ? "analysis-view"
          : "analysis-view analysis-detail-view"
      }
    >
      <nav className="vx-tabs sp-modules" aria-label="Phân hệ">
        {Object.entries({ overview: "Vận hành", ...sections }).map(
          ([key, label]) =>
            link(key, label, key === (module ? id : "overview"), true),
        )}
      </nav>
      {module ? (
        <Module id={id} />
      ) : (
        <>
          <header className="analysis-heading">
            <h1>{tabs[view][1]}</h1>
          </header>
          <nav className="vx-tabs" aria-label="Phân tích hoạt động giao nhận">
            {Object.entries(tabs).map(([key, [label]]) =>
              link(key, label, key === view),
            )}
          </nav>
          <form
            className="analysis-filters analysis-panel"
            onSubmit={(e) => e.preventDefault()}
          >
            <Button
              className="vx-filter-toggle"
              aria-controls="analysis-fields"
              aria-expanded={expanded}
              onClick={() => toggle(!expanded)}
            >
              Bộ lọc
            </Button>
            <span className="vx-filter-summary" hidden={expanded}>
              {summary || (language === "en" ? "All data" : "Toàn bộ dữ liệu")}
            </span>
            <div
              id="analysis-fields"
              className="analysis-filter-grid"
              hidden={!expanded}
            >
              <label className="analysis-field">
                Thành phố
                <select
                  value={city}
                  onChange={(e) => change("city", e.target.value)}
                >
                  <option value="">Tất cả thành phố</option>
                  {cities.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              {view !== "quality" && (
                <label className="analysis-field">
                  Nguồn tác vụ
                  <select
                    value={mode}
                    onChange={(e) => change("task_type", e.target.value)}
                  >
                    <option value="all">Tất cả nghiệp vụ</option>
                    <option value="delivery">Giao hàng</option>
                    <option value="pickup">Lấy hàng</option>
                  </select>
                </label>
              )}
              {dates && (
                <>
                  <Field
                    label="Từ ngày"
                    type="date"
                    name="date_from"
                    value={from}
                    onChange={(e) => change("date_from", e.target.value)}
                  />
                  <Field
                    label="Đến ngày"
                    type="date"
                    name="date_to"
                    value={to}
                    onChange={(e) => change("date_to", e.target.value)}
                  />
                </>
              )}
            </div>
            <Button className="analysis-button" onClick={clear}>
              Đặt lại
            </Button>
            <p hidden={!expanded} className="analysis-note">
              {scopeNote(view, city, language)}
            </p>
          </form>
          <Report
            key={view + mode + resetKey}
            view={view}
            city={city}
            taskType={mode}
            from={from}
            to={to}
          />
        </>
      )}
    </div>
  );
}
