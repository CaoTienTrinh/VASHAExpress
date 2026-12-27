import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = {
  description:
    "Khám phá kho hàng, vận tải và điểm giao nhận trong không gian logistics 3D của VASHA Express.",
  icons: { icon: "/assets/vasha-logo.svg" },
};
export const viewport: Viewport = { themeColor: "#ffffff" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="vi">
      <body>
        <div id="root" style={{ display: "contents" }}>
          {children}
        </div>
      </body>
    </html>
  );
}
