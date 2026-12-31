import { expect, test } from "@playwright/test";

test("Saved theme and login are visible before Next.js starts", async ({
  page,
}) => {
  await page.addInitScript(() => localStorage.setItem("vasha-theme", "dark"));
  await page.route("**/*", (route) =>
    route.request().resourceType() === "script"
      ? route.abort()
      : route.continue(),
  );
  for (const path of [
    "/",
    "/dieu-khoan.html",
    "/quyen-rieng-tu.html",
    "/luu-tru.html",
  ]) {
    await page.goto(path);
    await expect(page.locator("body")).toHaveCSS(
      "background-color",
      "rgb(20, 35, 33)",
    );
  }
  await page.goto("/login.html");
  await expect(page.locator("body")).toHaveCSS(
    "background-color",
    "rgb(16, 20, 22)",
  );
  await expect(page.locator("#username")).toBeVisible();
  await expect(page.locator(".login-panel")).toHaveJSProperty("inert", true);
  await expect(page.locator(".login-rider")).toBeVisible();
  await page.goto("/login.html?view=forgot");
  await expect(page.locator("#recovery-screen")).toBeVisible();
  for (const path of ["/vasha-admin.html", "/vasha-user.html"]) {
    await page.goto(path);
    await expect(page.locator(".ws-loading")).toBeVisible();
    await expect(page.locator(".va-account")).toHaveCount(0);
  }
});

test("Login keeps the saved theme and the password recovery flow", async ({
  page,
}) => {
  await page.addInitScript(() =>
    localStorage.setItem("vasha-login-theme", "dark"),
  );
  await page.goto("/login");
  await expect(page.locator(".login-panel")).toHaveJSProperty("inert", false);
  await expect(page.locator("#theme-switch")).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await page.click("#theme-switch");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.click("#account-help");
  await page.click("#back-to-login");
  await expect(page.locator("#username")).toBeVisible();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await expect(page.locator("#vasha-buddy, .vasha-settings")).toHaveCount(0);
});

for (const role of ["ADMIN", "USER"]) {
  test(
    "Workspace skeleton waits for " + role + " session",
    async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      if (role === "ADMIN")
        await page.addInitScript(() =>
          localStorage.setItem("vasha-theme", "dark"),
        );
      let release!: () => void;
      const pending = new Promise<void>((resolve) => {
        release = resolve;
      });
      await page.route("**/api/v1/users/me", async (route) => {
        await pending;
        await route.fulfill({
          json: {
            success: true,
            data: {
              id: "example",
              username: "demo",
              role: { name: role },
              must_change_password: false,
            },
          },
        });
      });
      const requested = page.waitForRequest("**/api/v1/users/me");
      await page.goto("/vasha-" + role.toLowerCase() + ".html");
      await requested;
      try {
        const skeleton = page.locator(".ws-loading");
        await expect(skeleton).toBeVisible();
        await expect(skeleton).toHaveCSS(
          "background-color",
          role === "ADMIN" ? "rgb(20, 35, 33)" : "rgb(255, 255, 255)",
        );
        await expect(skeleton.locator("i").first()).toHaveCSS(
          "animation-name",
          "none",
        );
        await expect(page.locator(".va-header, .va-welcome")).toHaveCount(0);
      } finally {
        release();
      }
      await expect(page.locator(".va-welcome")).toBeVisible();
      await expect(page.locator(".ws-loading")).toHaveCount(0);
    },
  );
}

test("An expired session returns to login without showing the workspace", async ({
  page,
}) => {
  await page.route("**/api/v1/**", (route) =>
    route.fulfill({ status: 401, json: { success: false } }),
  );
  await page.goto("/vasha-user.html");
  await expect(page).toHaveURL("/login.html");
  await expect(page.locator("#username")).toBeVisible();
  await expect(page.locator(".ws-loading")).toHaveCount(0);
});
