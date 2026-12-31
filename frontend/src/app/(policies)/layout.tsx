"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useLayoutEffect, type ReactNode } from "react";
import PageEffects from "../../components/PageEffects";
import { trackPolicyIndex } from "../../utils/policy";
import "../../styles/homepage.css";
import "../../styles/preferences.css";
import "../../styles/policy.css";

const policies = [
  {
    href: "/quyen-rieng-tu.html",
    icon: "privacy",
    label: "Chính sách riêng tư",
  },
  { href: "/dieu-khoan.html", icon: "terms", label: "Điều khoản sử dụng" },
  { href: "/luu-tru.html", icon: "storage", label: "Lưu trữ trình duyệt" },
];

export default function PolicyLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();

  useLayoutEffect(() => {
    document.documentElement.dataset.scrollBehavior = "smooth";
    return () => {
      delete document.documentElement.dataset.scrollBehavior;
    };
  }, []);

  useLayoutEffect(() => {
    // Bookmarks from the original single-page policy document.
    function redirectBookmark() {
      if (pathname !== "/dieu-khoan.html") return;
      if (location.hash === "#quyen-rieng-tu")
        router.replace("/quyen-rieng-tu.html");
      if (location.hash === "#luu-tru") router.replace("/luu-tru.html");
    }
    redirectBookmark();
    window.addEventListener("hashchange", redirectBookmark);
    const stopTracking = trackPolicyIndex();
    return () => {
      window.removeEventListener("hashchange", redirectBookmark);
      stopTracking();
    };
  }, [pathname, router]);

  return (
    <div className="policy" id="dau-trang">
      <header className="container policy-header">
        <a className="brand" href="/">
          <img src="/assets/vasha-logo.svg" width="32" height="38" alt="" />
          <span className="va-brand-text">
            VASHA Express<small>Nhìn toàn cảnh. Hiểu từng chuyển động</small>
          </span>
        </a>
        <div className="header-actions">
          <a href="/login.html">Đăng nhập</a>
        </div>
      </header>
      <main>
        <nav
          className="container policy-pages"
          aria-label="Điều khoản và quyền riêng tư"
        >
          {policies.map(({ href, icon, label }) => (
            <Link
              key={href}
              href={href}
              scroll={false}
              aria-current={pathname === href ? "page" : undefined}
            >
              <svg aria-hidden="true">
                <use href={`/assets/policy.svg#${icon}`} />
              </svg>
              <span>{label}</span>
            </Link>
          ))}
        </nav>
        {children}
      </main>
      <footer className="vasha-footer">
        <div className="vasha-footer-row">
          <small>© 2026 VASHA Express</small>
          <nav aria-label="Điều khoản và quyền riêng tư">
            {policies.map(({ href, label }) => (
              <Link key={href} href={href}>
                {label}
              </Link>
            ))}
          </nav>
        </div>
      </footer>
      <PageEffects />
    </div>
  );
}
