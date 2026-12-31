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
    <html lang="vi" suppressHydrationWarning>
      <head>
        {/* Apply the local preference before the browser paints the body. */}
        <script
          dangerouslySetInnerHTML={{
            __html: `try {
              const theme = localStorage.getItem("vasha-theme") ?? localStorage.getItem("vasha-login-theme");
              document.documentElement.dataset.theme = theme === "dark" ? "dark" : "light";
            } catch {}`,
          }}
        />
        <style>{`
          html { min-width: 1024px; }
          @media (width < 1024px) and (pointer: coarse) {
            html { min-width: 0; }
            html body { display: none !important; }
            html::before { content: "Vui lòng mở VASHA Express trên máy tính."; }
          }
        `}</style>
      </head>
      <body>
        <div id="root" style={{ display: "contents" }}>
          {children}
        </div>
      </body>
    </html>
  );
}
