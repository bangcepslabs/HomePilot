import { expect, request, test } from "@playwright/test";
import { mkdirSync } from "node:fs";

const output = "../artifacts/verification/phase5/screenshots";

async function login(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.getByLabel("사용자 이름").fill(process.env.HOMEPILOT_PHASE5_E2E_USERNAME!);
  await page.getByLabel("비밀번호").fill(process.env.HOMEPILOT_PHASE5_E2E_PASSWORD!);
  await page.getByRole("button", { name: /안전하게 로그인/ }).click();
  await expect(page).toHaveURL("/");
  await expect(page.locator(".app-shell")).toBeVisible();
}

async function api<T>(page: import("@playwright/test").Page, path: string, method = "GET", body?: unknown): Promise<T> {
  return page.evaluate(async ({ path, method, body }) => {
    const response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!response.ok) throw new Error(`${method} ${path}: HTTP ${response.status}`);
    return response.status === 204 ? null as T : await response.json() as T;
  }, { path, method, body });
}

test("real FastAPI session, alert rule/channel APIs, and logout", async ({ page }) => {
  await login(page);
  const ruleName = `Phase 5 live browser rule ${test.info().project.name}`;
  const unauthenticatedContext = await request.newContext();
  const unauthenticated = await unauthenticatedContext.get("http://127.0.0.1:8094/api/v1/alert-rules");
  expect(unauthenticated.status()).toBe(401);
  await unauthenticatedContext.dispose();
  const sessionCookie = (await page.context().cookies()).find((cookie) => cookie.name === "homepilot_session");
  expect(sessionCookie).toBeDefined();
  const csrfContext = await request.newContext();
  const csrfBlocked = await csrfContext.post("http://127.0.0.1:8094/api/v1/notification-channels", {
    headers: { Origin: "http://attacker.invalid", Cookie: `homepilot_session=${sessionCookie!.value}` },
    data: { name: "Rejected cross-origin channel", channel_type: "TELEGRAM", enabled: false },
  });
  expect(csrfBlocked.status()).toBe(403);
  await csrfContext.dispose();

  const created = await api<{ id: string; enabled: boolean }>(page, "/api/v1/alert-rules", "POST", {
    name: ruleName,
    rule_type: "CPU",
    target_type: "HOST",
    target_id: null,
    enabled: true,
    warning_threshold: 70,
    critical_threshold: 90,
    duration_seconds: 0,
    critical_duration_seconds: 0,
    consecutive_failures: 1,
    recovery_successes: 2,
    cooldown_seconds: 300,
    channel_ids: [],
  });
  expect(created.enabled).toBe(true);
  const updated = await api<{ warning_threshold: number; enabled: boolean }>(page, `/api/v1/alert-rules/${created.id}`, "PUT", {
    name: ruleName,
    rule_type: "CPU",
    target_type: "HOST",
    target_id: null,
    enabled: false,
    warning_threshold: 75,
    critical_threshold: 90,
    duration_seconds: 0,
    critical_duration_seconds: 0,
    consecutive_failures: 1,
    recovery_successes: 2,
    cooldown_seconds: 300,
    channel_ids: [],
  });
  expect(updated).toMatchObject({ enabled: false, warning_threshold: 75 });

  await page.goto("/alerts");
  await page.getByRole("tab", { name: "규칙" }).click();
  await expect(page.getByText(ruleName).first()).toBeVisible();
  mkdirSync(output, { recursive: true });
  await page.screenshot({ path: `${output}/live-alert-rules-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });

  const telegram = await api<{ enabled: boolean; config: Record<string, unknown> }>(page, "/api/v1/notification-channels", "POST", {
    name: "Phase 5 disabled Telegram",
    channel_type: "TELEGRAM",
    enabled: false,
  });
  const ntfy = await api<{ enabled: boolean; config: Record<string, unknown> }>(page, "/api/v1/notification-channels", "POST", {
    name: "Phase 5 disabled ntfy",
    channel_type: "NTFY",
    enabled: false,
    server_url: "https://1.1.1.1",
    topic: "phase5-isolated-test",
  });
  expect(telegram.enabled).toBe(false);
  expect(telegram.config).toEqual({});
  expect(ntfy.enabled).toBe(false);
  expect(ntfy.config).toEqual({ server_url: "https://1.1.1.1", topic_configured: true });
  expect(JSON.stringify(ntfy.config)).not.toContain("phase5-isolated-test");

  await page.reload();
  await page.getByRole("tab", { name: "채널 및 전송" }).click();
  await expect(page.getByText("Phase 5 disabled Telegram").first()).toBeVisible();
  await expect(page.getByText("Phase 5 disabled ntfy").first()).toBeVisible();
  await page.screenshot({ path: `${output}/live-notification-channels-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });

  await api(page, "/api/v1/auth/logout", "POST");
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  const afterLogoutContext = await request.newContext();
  const afterLogout = await afterLogoutContext.get("http://127.0.0.1:8094/api/v1/alert-rules");
  expect(afterLogout.status()).toBe(401);
  await afterLogoutContext.dispose();
});
