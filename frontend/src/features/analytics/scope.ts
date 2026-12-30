import type { ReportView } from "../../types/logistics";
export function scopeNote(view: ReportView, city: string, language: string) {
  const t = (vi: string, en: string) => (language === "en" ? en : vi);
  return {
    overview: t(
      "Ngày và nghiệp vụ lọc số tác vụ theo ngày. So sánh khu vực theo nghiệp vụ. KPI tính toàn kỳ, cả hai nghiệp vụ.",
      "Dates and type filter daily volumes. Regions follow task type. KPIs cover all dates and types.",
    ),
    regions: city
      ? t(
          "Toàn kỳ · Vùng được phân biệt theo nghiệp vụ. Tỷ trọng tính trên tổng tác vụ của thành phố sau khi lọc.",
          "All dates · Regions are specific to task type. Shares use the filtered city total.",
        )
      : t(
          "Toàn kỳ · So sánh thành phố dùng cả hai nghiệp vụ. Bộ lọc áp dụng cho bảng, vùng và AOI.",
          "All dates · City comparisons show both types. Filters apply to table, regions and AOI.",
        ),
    trends: t(
      "Ngày nhận tác vụ · Năm tham chiếu 2021. Biểu đồ theo giờ và phân bố thời gian xử lý dùng toàn kỳ.",
      "Acceptance date · Reference year 2021. Hourly volume and handling time distribution use all dates.",
    ),
    quality: t(
      "Chỉ lấy hàng · Ngày nhận tác vụ · Sớm và đúng khung đều được tính là trước hoặc đúng hạn.",
      "Pickup only · Acceptance date · Early and in-window pickups both meet the deadline.",
    ),
    operations: t(
      "Toàn kỳ · Bộ lọc nghiệp vụ áp dụng cho bảng nhân viên và hai biểu đồ Top 10.",
      "All dates · The task type filter applies to the courier table and both Top 10 charts.",
    ),
  }[view];
}
