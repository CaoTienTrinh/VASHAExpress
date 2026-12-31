import { test, expect, devices } from "@playwright/test";

for (const name of ["iPhone 13", "Pixel 5"]) {
  test(
    name + " receives no application UI in either orientation",
    async ({ browser, baseURL }) => {
      const { userAgent, viewport } = devices[name];
      const page = await browser.newPage({
        baseURL,
        userAgent,
        hasTouch: true,
        isMobile: true,
      });
      for (const size of [
        viewport,
        { width: viewport.height, height: viewport.width },
      ]) {
        await page.setViewportSize(size);
        for (const path of [
          "/",
          "/login",
          "/login.html?change=1",
          "/workspace",
          "/vasha-admin.html",
          "/dashboard",
          "/density",
          "/admin/accounts",
          "/dieu-khoan.html",
          "/quyen-rieng-tu.html",
          "/luu-tru.html",
        ]) {
          const response = await page.goto(path);
          expect(response?.status(), path).toBe(403);
          expect(response?.headers()["content-type"]).toContain("text/plain");
          await expect(
            page.locator("#root, #vasha-buddy, script, form"),
          ).toHaveCount(0);
        }
      }
      await page.close();
    },
  );
}
