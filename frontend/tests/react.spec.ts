import { test, expect, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

test.describe.configure({ mode: "parallel" });
test.beforeEach(({ page }) => {
  page.on("pageerror", (error) => {
    throw error;
  });
});
async function signIn(page: Page, name: string, password: string) {
  await page.fill("#username", name);
  await page.fill("#password", password);
  await expect(page.locator("#login-form .submit")).toBeEnabled();
  await expect(page.locator("#login-consent")).toHaveCount(0);
  await expect(page.locator("#consent-text a")).toHaveCount(2);
  await page.click("#login-form .submit");
}
async function start(page: Page, role: "ADMIN" | "USER") {
  await page.goto("/login");
  await page.waitForSelector("#username");
  const secret = process.env["E2E_" + role + "_PASSWORD"];
  const username = process.env["E2E_" + role + "_USERNAME"];
  if (!secret || !username) throw Error("Cần tài khoản E2E riêng cho " + role);
  await signIn(page, username, secret);
  await expect(page.locator(".va-welcome")).toBeVisible();
}
async function preference(page: Page, key: string, value: string) {
  await page.click(".vasha-settings-trigger");
  await page.click("[aria-controls=pref-" + key + "]");
  await page.click("button[name=" + key + "][value=" + value + "]");
}
for (const width of [1024, 1366, 1920]) {
  test("Home and login " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 850 });
    await page.goto("/");
    await expect(page.locator(".hero")).toBeVisible();
    await page.locator(".system-scene").scrollIntoViewIfNeeded();
    await expect(page.locator(".system-legend button").first()).toBeEnabled();
    await page.locator(".system-legend button").nth(1).click();
    await expect(page.locator(".system-legend button").nth(1)).toHaveAttribute(
      "aria-current",
      "step",
    );
    await preference(page, "motion", "paused");
    await expect(page.locator("html")).toHaveAttribute(
      "data-home-motion",
      "paused",
    );
    await page.goto("/login");
    await expect(page.locator("#vasha-buddy")).toHaveCount(0);
    await page.click("#account-help");
    await expect(page.locator("#vasha-buddy")).toHaveCount(0);
    await expect(page.locator("#recovery-screen")).toBeVisible();
    await page.click("#back-to-login");
    await page.click("#password-toggle");
    await expect(page.locator("#password")).toHaveAttribute("type", "text");
    await page.click("#theme-switch");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await signIn(page, "absent", randomUUID());
    await expect(page.locator("#login-status")).not.toBeEmpty();
  });
  for (const role of ["ADMIN", "USER"] as const)
    test(role + " " + width, async ({ page }) => {
      await page.setViewportSize({ width, height: 850 });
      await start(page, role);
      await page.click(".va-session [data-nav=profile]");
      await expect(page.locator("[data-profile-tab]")).toHaveCount(7);
      await expect(page.locator("[data-action=profileEdit]")).toHaveCount(
        role === "ADMIN" ? 1 : 0,
      );
      await page.click(".va-nav [data-nav=analysis]");
      for (const language of ["vi", "en"]) {
        if (language === "en") {
          await preference(page, "theme", "dark");
          await preference(page, "language", "en");
        }
        for (let i = 0; i < 5; i++) {
          await page.locator(".analysis-heading + nav a").nth(i).click();
          await expect(
            page.locator(".analysis-content .analysis-panel").first(),
          ).toBeVisible();
          await expect(page.locator(".analysis-status")).toBeEmpty();
        }
      }
      await page.goto("/dashboard/trends?city=Shanghai");
      await expect(
        page.locator(".analysis-heading + nav [aria-current]"),
      ).toHaveAttribute("href", /section=trends/);
      if (role === "USER") {
        await page.goto("/vasha-admin.html?view=accounts");
        await expect(page.locator(".va-welcome")).toBeVisible();
        await expect(page.locator("[data-action=create]")).toHaveCount(0);
      }
    });
}
test("Policy icons are styled before JavaScript runs", async ({
  browser,
  baseURL,
}) => {
  const page = await browser.newPage({ javaScriptEnabled: false, baseURL });
  try {
    for (const name of ["dieu-khoan", "luu-tru", "quyen-rieng-tu"]) {
      await page.goto("/" + name + ".html");
      const icons = page.locator(".policy-pages svg");
      await expect(icons).toHaveCount(3);
      for (const icon of await icons.all()) {
        await expect(icon).toHaveCSS("fill", "none");
        await expect(icon).not.toHaveCSS("stroke", "none");
        const box = await icon.boundingBox();
        expect(box?.width).toBeLessThan(40);
        expect(box?.height).toBeLessThan(40);
      }
      await expect(page.locator(".policy-art svg:last-child")).toHaveCSS(
        "position",
        "absolute",
      );
      await expect(page.locator(".policy-layout h2 svg").first()).toHaveCSS(
        "fill",
        "none",
      );
    }
  } finally {
    await page.close();
  }
});
test("Policy routes", async ({ page }) => {
  for (const name of ["dieu-khoan", "luu-tru", "quyen-rieng-tu"]) {
    await page.goto("/" + name + ".html");
    await expect(page.locator(".policy-index [aria-current]")).toHaveCount(1);
  }
});
test("Policy links keep the header and update the article without reloading", async ({
  page,
}) => {
  await page.goto("/dieu-khoan.html");
  await page.locator(".vasha-settings-trigger").waitFor();
  const header = await page.locator(".policy-header").elementHandle();
  const navigation = await page.locator(".policy-pages").elementHandle();
  const active = page.locator(".policy-pages [aria-current=page]");
  for (const href of [
    "/quyen-rieng-tu.html",
    "/luu-tru.html",
    "/dieu-khoan.html",
  ]) {
    const link = page.locator(`.policy-pages a[href="${href}"]`);
    const label = await link.innerText();
    await link.click();
    await expect(page).toHaveURL(href);
    await expect(active).toHaveAttribute("href", href);
    await expect(page.locator("h1")).toHaveText(label);
    await expect(page).toHaveTitle(label);
    await expect(page.locator(".policy-index [aria-current]")).toHaveAttribute(
      "href",
      "#muc-1",
    );
    expect(await header.evaluate((node) => node.isConnected)).toBe(true);
    expect(await navigation.evaluate((node) => node.isConnected)).toBe(true);
  }
  await page.goBack();
  await expect(active).toHaveAttribute("href", "/luu-tru.html");
  await page.goForward();
  await expect(active).toHaveAttribute("href", "/dieu-khoan.html");
  await page.locator('.policy-index a[href="#muc-2"]').click();
  await expect(page.locator(".policy-index [aria-current]")).toHaveAttribute(
    "href",
    "#muc-2",
  );
  await page.locator('.vasha-footer a[href="/quyen-rieng-tu.html"]').click();
  await expect(active).toHaveAttribute("href", "/quyen-rieng-tu.html");
  expect(await header.evaluate((node) => node.isConnected)).toBe(true);
});
test("Policy navigation retains the selected language and theme", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("vasha-language", "en");
    localStorage.setItem("vasha-theme", "dark");
  });
  await page.goto("/luu-tru.html");
  await expect(page.locator("h1")).toHaveText("Browser storage");
  await page.locator('.policy-pages a[href="/dieu-khoan.html"]').click();
  await expect(page.locator("h1")).toHaveText("Terms of use");
  await expect(page).toHaveTitle("Terms of use");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});
test("Admin profile, account creation and first login", async ({ page }) => {
  await start(page, "ADMIN");
  await page.click(".va-account");
  await page.click("[data-action=profileEdit]");
  await page.click("[data-profile-tab=basic]");
  await page.fill("[data-employee=surname]", "");
  await page.fill("[data-employee=givenName]", "Test");
  await page.click("[data-action=profileSave]");
  await expect(page.locator("#va-header-name")).toHaveText("Test");
  await page.click(".va-session [data-nav=accounts]");
  await page.click("[data-action=create]");
  const secret = randomUUID();
  await page.fill("[name=name]", "Demo");
  const name = "e2e-" + randomUUID();
  await page.fill("[name=username]", name);
  await page.fill("[name=password]", secret);
  await page.click("[data-action=submitForm]");
  await page.click("[data-action=deactivate]");
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.click("[data-action=deactivate]");
  await page.click("[data-action=confirmStatus]");
  await page.click("[data-action=activate]");
  await page.click("[data-action=confirmStatus]");
  await expect(page.locator("[data-action=deactivate]")).toBeVisible();
  await page.click(".va-logout");
  await signIn(page, name, secret);
  await page.fill("[name=current_password]", secret);
  expect(
    (await page.request.get("/api/logistics/map-geography")).status(),
  ).toBe(403);
  const replacement = randomUUID();
  await expect(page.locator("#vasha-buddy")).toHaveCount(0);
  await page.fill("[name=new_password]", replacement);
  await page.fill("[name=confirm_password]", replacement);
  await page.click("#change-form .submit");
  await page.waitForURL(/changed=1/);
  await signIn(page, name, replacement);
  await expect(page.locator(".va-welcome")).toBeVisible();
  await expect(page).toHaveURL(/vasha-user/);
  expect((await page.request.get("/api/v1/users")).status()).toBe(403);
  expect((await page.request.get("/api/v1/roles")).status()).toBe(403);
});

test("Next.js serves the public homepage before hydration", async ({
  browser,
  baseURL,
}) => {
  const page = await browser.newPage({ javaScriptEnabled: false, baseURL });
  try {
    await page.goto("/");
    await expect(page.locator(".hero")).toBeVisible();
    await expect(page.locator(".header-login")).toHaveAttribute(
      "href",
      "/login",
    );
  } finally {
    await page.close();
  }
});

test("Short links preserve filters and signed-out workspace routes require login", async ({
  request,
  page,
}) => {
  for (const [path, view] of [
    ["/dashboard/trends", "analysis"],
    ["/density", "map"],
    ["/admin/accounts", "accounts"],
  ]) {
    const response = await request.get(path + "?city=Shanghai");
    const url = new URL(response.url());
    expect(url.searchParams.get("city")).toBe("Shanghai");
    expect(url.searchParams.get("view")).toBe(view);
    if (view === "analysis")
      expect(url.searchParams.get("section")).toBe("trends");
  }
  await page.goto("/workspace");
  await expect(page.locator("#username")).toBeVisible();
  await expect(page).toHaveURL(/login\.html$/);
});

test("DE filters and endpoint allowlist", async ({ page }) => {
  const request = page.request;
  expect((await request.get("/api/logistics/map-overview")).status()).toBe(401);
  await start(page, "USER");
  for (const suffix of [
    "map-tasks?city=Unknown",
    "map-overview?day=2021-02-29",
    "map-tasks?city=Jilin&day=2021-06-08&hour=25",
    "map-overview?day=2021-06-08&task_type=invalid",
  ]) {
    expect((await request.get("/api/logistics/" + suffix)).status()).toBe(400);
  }
  expect((await request.get("/api/logistics/sql")).status()).toBe(404);
  const response = await request.get("/api/logistics/map-overview");
  expect(response.ok()).toBeTruthy();
  const { cities, day } = await response.json();
  const jilin = cities.find((row: { city: string }) => row.city === "Jilin");
  const details = await request.get(
    "/api/logistics/map-tasks?city=Jilin&day=" + day,
  );
  expect((await details.json()).length).toBe(Math.min(5000, jilin.tasks));
});

test("Dashboard retries after a DE outage", async ({ page }) => {
  await start(page, "USER");
  await page.route("**/api/logistics/compare-modes*", (r) =>
    r.fulfill({ status: 503 }),
  );
  await page.click(".va-nav [data-nav=analysis]");
  await expect(page.locator(".analysis-status")).toContainText("Gold");
  await page.unroute("**/api/logistics/compare-modes*");
  await page.locator(".analysis-content > button").click();
  await expect(page.locator(".analysis-metrics dd").first()).toBeVisible();
  await page.locator("#analysis-fields select").first().selectOption("Jilin");
  await expect(page.locator(".analysis-content[aria-busy]")).toHaveCount(0);
  await expect(page.locator(".analysis-status")).toBeEmpty();
  await expect(page).toHaveURL(/city=Jilin/);
});
test("Role creation, permission persistence and deletion", async ({ page }) => {
  await start(page, "ADMIN");
  await page.click(".va-session [data-nav=accounts]");
  await page.click("[data-nav=roles]");
  const picker = page.locator("#role-picker");
  await expect(
    picker.locator("option").filter({ hasText: "ADMIN" }),
  ).toHaveCount(1);
  await picker.selectOption("");
  const name = "QA-" + randomUUID();
  await page.fill("[name=name]", name);
  await page.getByRole("button", { name: "Tạo vai trò", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Quyền của " + name }),
  ).toBeVisible();
  const permission = page.locator("[name=permission]").first();
  await permission.check();
  await page.getByRole("button", { name: "Lưu quyền" }).click();
  await expect(page.locator("#va-status")).toContainText("Đã lưu quyền");
  await page.reload();
  await picker.selectOption({ label: name });
  await expect(permission).toBeChecked();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Xóa vai trò" }).click();
  await expect(page.locator("#va-status")).toContainText("Đã xóa");
});
test("Refresh and logout", async ({ page, context }) => {
  await start(page, "USER");
  await context.clearCookies({ name: "access_token" });
  await page.reload();
  await expect(page.locator(".va-welcome")).toBeVisible();
  await page.click(".va-logout");
  await page.waitForURL(/login\.html$/);
  expect((await page.request.get("/api/v1/users/me")).status()).toBe(401);
  expect(
    (await page.request.get("/api/logistics/map-geography")).status(),
  ).toBe(401);
});
