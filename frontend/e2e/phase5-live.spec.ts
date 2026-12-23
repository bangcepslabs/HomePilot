import { expect, request, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { createHash } from "node:crypto";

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

async function waitFor<T>(read: () => Promise<T>, predicate: (value: T) => boolean, label: string): Promise<T> {
  let last: T | undefined;
  const deadline = Date.now() + 45_000;
  while (Date.now() < deadline) {
    last = await read();
    if (predicate(last)) return last;
    await new Promise((resolve) => setTimeout(resolve, 1_000));
  }
  throw new Error(`${label}: timed out; last API value=${JSON.stringify(last)}`);
}

async function fixtureControl(page: import("@playwright/test").Page, path: string, body: unknown) {
  const response = await page.request.post(`${process.env.HOMEPILOT_PHASE5_FIXTURE_URL}${path}`, { data: body });
  expect(response.status()).toBe(204);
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

test("real service failure, incident acknowledgement, recovery, virtual office and stale state", async ({ page }) => {
  test.setTimeout(120_000);
  await login(page);
  mkdirSync(output, { recursive: true });
  const serviceId = `phase5-live-${test.info().project.name}`;
  const serviceName = `Phase 5 격리 테스트 서비스 ${test.info().project.name}`;
  await fixtureControl(page, "/control/health", { healthy: true });
  const created = await api<{ id: string; health_state: string }>(page, "/api/v1/services", "POST", {
    id: serviceId, name: serviceName, service_type: "HTTP", adapter_type: "HTTP",
    target_url: "http://127.0.0.1:18095/health", check_interval_seconds: 5, timeout_seconds: 2,
    failure_threshold: 1, recovery_threshold: 2, enabled: true,
  });
  expect(created.id).toBe(serviceId);
  expect(created.health_state).toBe("UNKNOWN");
  const healthy = await waitFor(() => api<{ health_state: string }>(page, `/api/v1/services/${serviceId}`),
    (value) => value.health_state === "HEALTHY", "fixture service initial health");
  expect(healthy.health_state).toBe("HEALTHY");
  await fixtureControl(page, "/control/health", { healthy: false });
  await waitFor(() => api<{ health_state: string }>(page, `/api/v1/services/${serviceId}`),
    (value) => value.health_state === "UNHEALTHY", "test service failure state");
  const open = await waitFor(() => api<{ items: Array<{ id: string; status: string; target_id: string }> }>(page,
    `/api/v1/incidents?target_id=${serviceId}`), (value) => value.items.some((item) => item.status === "OPEN"), "OPEN incident");
  const incidentId = open.items.find((item) => item.status === "OPEN")!.id;
  const triggered = await waitFor(() => api<{ items: Array<{ incident_id: string | null; notification_type: string }>; unread_count: number }>(page,
    "/api/v1/notifications"), (value) => value.unread_count > 0 && value.items.some((item) => item.incident_id === incidentId && item.notification_type === "TRIGGERED"), "internal trigger notification");
  expect(triggered.items.filter((item) => item.incident_id === incidentId && item.notification_type === "TRIGGERED")).toHaveLength(1);
  await page.goto("/alerts");
  await page.getByRole("tab", { name: "장애 사건" }).click();
  await expect(page.getByText(serviceName).first()).toBeVisible();
  await page.screenshot({ path: `${output}/live-incident-open-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  const duplicateCheck = await api<{ items: Array<{ id: string; status: string }> }>(page, `/api/v1/incidents?target_id=${serviceId}`);
  expect(duplicateCheck.items.filter((item) => item.status !== "RESOLVED")).toHaveLength(1);
  await page.getByRole("button", { name: "확인" }).click();
  const ack = await waitFor(() => api<{ items: Array<{ id: string; status: string }> }>(page,
    `/api/v1/incidents?target_id=${serviceId}`), (value) => value.items.some((item) => item.id === incidentId && item.status === "ACKNOWLEDGED"), "administrator acknowledgement via UI");
  expect(ack.items.find((item) => item.id === incidentId)?.status).toBe("ACKNOWLEDGED");
  await page.reload();
  await page.getByRole("tab", { name: "장애 사건" }).click();
  await expect(page.getByText("ACKNOWLEDGED").first()).toBeVisible();
  await page.screenshot({ path: `${output}/live-incident-ack-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  expect((await api<{ health_state: string }>(page, `/api/v1/services/${serviceId}`)).health_state).toBe("UNHEALTHY");

  await page.goto("/office");
  await expect(page.getByText("UNHEALTHY").first()).toBeVisible();
  await page.screenshot({ path: `${output}/live-office-incident-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });

  await fixtureControl(page, "/control/pause-service-monitor", {});
  await fixtureControl(page, "/control/stale", { service_id: serviceId });
  const stale = await waitFor(() => api<{ health_state: string }>(page, `/api/v1/services/${serviceId}`),
    (value) => value.health_state === "STALE", "API projected STALE state");
  expect(stale.health_state).toBe("STALE");
  await page.goto("/office");
  await page.getByText("STALE · 마지막 값만 확인됨").waitFor();
  await expect(page.getByText("현재 작업 확인 불가")).toBeVisible();
  await page.screenshot({ path: `${output}/live-stale-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  expect((await api<{ items: Array<{ id: string; status: string }> }>(page, `/api/v1/incidents?target_id=${serviceId}`)).items.find((item) => item.id === incidentId)?.status).toBe("ACKNOWLEDGED");
  await fixtureControl(page, "/control/resume-service-monitor", {});
  await fixtureControl(page, "/control/health", { healthy: true });
  const resolved = await waitFor(() => api<{ items: Array<{ id: string; status: string; closure_reason: string | null }> }>(page,
    `/api/v1/incidents?target_id=${serviceId}`), (value) => value.items.some((item) => item.id === incidentId && item.status === "RESOLVED"), "incident recovery");
  expect(resolved.items.find((item) => item.id === incidentId)?.closure_reason).toBe("RECOVERED");
  const recoveredNotification = await waitFor(() => api<{ items: Array<{ incident_id: string | null; notification_type: string }> }>(page,
    "/api/v1/notifications"), (value) => value.items.some((item) => item.incident_id === incidentId && item.notification_type === "RECOVERED"), "recovery notification");
  expect(recoveredNotification.items.filter((item) => item.incident_id === incidentId && item.notification_type === "RECOVERED")).toHaveLength(1);
  await page.goto("/alerts");
  await page.getByRole("tab", { name: "알림" }).click();
  await expect(page.getByText(/RECOVERED/).first()).toBeVisible();
  await page.screenshot({ path: `${output}/live-recovery-${test.info().project.name}.png`, fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await page.reload();
  expect((await api<{ items: Array<{ id: string; status: string }> }>(page, `/api/v1/incidents?target_id=${serviceId}`)).items.find((item) => item.id === incidentId)?.status).toBe("RESOLVED");

  const sessionCookie = (await page.context().cookies()).find((cookie) => cookie.name === "homepilot_session");
  expect(sessionCookie).toBeDefined();
  await fixtureControl(page, "/control/expire-session", { token_hash: createHash("sha256").update(sessionCookie!.value).digest("hex") });
  const expired = await page.request.get("http://127.0.0.1:8094/api/v1/services");
  expect(expired.status()).toBe(401);
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
});
