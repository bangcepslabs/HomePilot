import { expect, test } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

async function signedIn(page: import("@playwright/test").Page, notificationFixture: { items: unknown[]; total: number; unread_count: number; limit: number; offset: number } = { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 }) {
  await page.route("**/api/v1/auth/me", async (route) => {
    if (route.request().method() === "GET") await route.fulfill({ status: 200, json: { username: "테스트 관리자" } });
    else await route.continue();
  });
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: notificationFixture }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.3.0", environment: "test-fixture", started_at_utc: "2026-12-21T00:00:00Z", uptime_seconds: 2400, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: "2026-12-21T00:00:00Z", consecutive_failures: 0, database_size_bytes: 65536, database_wal_size_bytes: 0 } }));
  await page.route("**/api/v1/dashboard/summary", (route) => route.fulfill({ json: { services: { total: 1, enabled: 1, health: { UNKNOWN: 0, HEALTHY: 1, DEGRADED: 0, UNHEALTHY: 0, OFFLINE: 0, STALE: 0 } }, events_last_24h: {}, docker: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED" } } }));
  await page.route("**/api/v1/host/metrics/current", (route) => route.fulfill({ json: { host_id: "fixture-host", measured_at_utc: "2026-12-21T00:00:00Z", freshness: "FRESH", collection_mode: "MOCK", observed_scope: "synthetic test fixture", collection_state: "RUNNING", quality: "MOCK", quality_reason: null, cpu_percent: 31.4, cpu_per_core_percent: [31.4], memory_total_bytes: 8_589_934_592, memory_available_bytes: 4_294_967_296, memory_used_bytes: 4_294_967_296, memory_percent: 50, swap_total_bytes: null, swap_used_bytes: null, swap_percent: null, disk_total_bytes: null, disk_used_bytes: null, disk_free_bytes: null, disk_percent: null, network_bytes_sent: 1024, network_bytes_received: 2048, uptime_seconds: 3600, temperatures_celsius: {}, unsupported: {} } }));
  await page.route("**/api/v1/host/metrics/history?**", (route) => route.fulfill({ json: { host_id: "fixture-host", start_utc: "2026-12-20T23:00:00Z", end_utc: "2026-12-21T00:00:00Z", bucket_seconds: null, points: [], truncated: false } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 8, offset: 0 } }));
  await page.route("**/api/v1/events/summary", (route) => route.fulfill({ json: { window_start_utc: "2026-12-20T00:00:00Z", counts: {} } }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /좋은 하루예요/ })).toBeVisible();
}

test("AI analysis panel submits a read-only job and renders the saved result", async ({ page }) => {
  const now = new Date().toISOString();
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "ai-fixture-admin" } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.1.0", environment: "test", started_at_utc: now, uptime_seconds: 20, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: now, consecutive_failures: 0, database_size_bytes: 4096, database_wal_size_bytes: 0 } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/dashboard/summary", (route) => route.fulfill({ json: { services: { total: 0, enabled: 0, health: {} }, events_last_24h: {}, docker: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED" } } }));
  await page.route("**/api/v1/analysis/status", (route) => route.fulfill({ json: { enabled: true, algorithm_version: "stat-v1", interval_seconds: 60, min_samples: 30, short_baseline_hours: 1, baseline_hours: 24, last_run: null } }));
  await page.route("**/api/v1/analysis/anomalies?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/analysis/trends?*", (route) => route.fulfill({ json: { items: [], total: 0 } }));
  await page.route("**/api/v1/analysis/incidents?*", (route) => route.fulfill({ json: { incident_count: 0, open_count: 0, resolved_count: 0, mean_resolution_seconds: null, repeated_target_count: 0, action_count: 0, verified_recovery_count: 0, execution_success_count: 0 } }));
  await page.route("**/api/v1/services?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { selected_provider: "RULE", provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/usage", (route) => route.fulfill({ json: { scope: "HomePilot-local-provider-calls", provider_calls_today: 0, daily_limit: 3, timezone: "Asia/Seoul", tokens: null, cost: null } }));
  await page.route("**/api/v1/ai/reports?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));
  const savedJob = { id: "ai-fixture-job", analysis_type: "ANOMALY_ANALYSIS", target_key: "system", provider: "RULE", status: "SUCCEEDED", created_at: now, started_at: now, completed_at: now, error_code: null, result: { schema_version: "1", analysis_type: "ANOMALY_ANALYSIS", summary: "Fixture result uses observed evidence only.", severity: "UNKNOWN", findings: [], possible_causes: [], evidence_refs: [], uncertainty: ["Insufficient evidence."], recommended_checks: [], recommended_actions: [], limitations: [], generated_at: now } };
  let created = false;
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: created ? [savedJob] : [], total: created ? 1 : 0, limit: 20, offset: 0 } }));
  await page.route("**/api/v1/ai/jobs", async (route) => { created = true; await route.fulfill({ status: 202, json: { deduplicated: false, job: savedJob } }); });
  await page.goto("/analysis");
  await expect(page.locator(".ai-provider-row")).toContainText("RULE");
  await page.locator(".ai-form button").click();
  await expect(page.locator(".ai-result")).toContainText("Fixture result uses observed evidence only.");
  await expect(page.locator(".ai-safety-note")).toBeVisible();
});

test("dashboard distinguishes fixture metrics and unknown data without fabricating missing values", async ({ page }) => {
  await signedIn(page);
  await expect(page.getByText("MOCK", { exact: true })).toBeVisible();
  await expect(page.getByText("확인 불가").first()).toBeVisible();
  if (test.info().project.name === "mobile") expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  mkdirSync("../artifacts/verification/phase3", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/phase3/dashboard-${test.info().project.name}.png`, fullPage: true });
});

test("docker screen shows not configured and does not fabricate containers", async ({ page }) => {
  await signedIn(page);
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: /Docker 발견/ }).click();
  await expect(page.getByRole("heading", { name: "Docker Collector가 구성되지 않았습니다" })).toBeVisible();
  await expect(page.getByText("실제 컨테이너 데이터를 표시하지 않고 미구성 상태를 유지합니다.")).toBeVisible();
});

test("docker screen exposes bounded Collector refresh diagnostics", async ({ page }) => {
  await signedIn(page);
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: {
    source: "DOCKER_COLLECTOR", quality: "OBSERVED", observed_at: new Date().toISOString(),
    items: [], registered_services: [], total: 0, limit: 100, offset: 0,
    refresh_failures_total: 5, consecutive_refresh_failures: 0, last_refresh_error: null,
  } }));
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: /Docker 발견/ }).click();
  await expect(page.getByTestId("collector-refresh-diagnostics")).toContainText("누적 5회 · 현재 연속 0회");
  await expect(page.getByText("refresh 실패 기록")).toBeVisible();
});

test("unauthenticated sessions are directed to the administrator login", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 401, json: { error: { code: "unauthorized", message: "Authentication required" } } }));
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "다시 오셨군요" })).toBeVisible();
});

test("login failure is visible without exposing credentials", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 401, json: { error: { code: "unauthorized", message: "Authentication required" } } }));
  await page.route("**/api/v1/auth/login", (route) => route.fulfill({ status: 429, headers: { "Retry-After": "20" }, json: { error: { code: "login_locked", message: "Login temporarily unavailable" } } }));
  await page.goto("/login");
  await page.getByLabel("사용자 이름").fill("fixture-user");
  await page.getByLabel("비밀번호").fill("not-a-real-secret");
  await page.getByRole("button", { name: "안전하게 로그인" }).click();
  await expect(page.getByRole("alert")).toContainText("Login temporarily unavailable");
  await expect(page).toHaveURL(/\/login$/);
});

test("service list, events and local theme controls stay usable", async ({ page }) => {
  await signedIn(page);
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { items: [{ id: "sample-service", name: "Sample service", service_type: "HTTP", description: null, host_id: "fixture-host", adapter_type: "HTTP", enabled: true, execution_state: "UNKNOWN", health_state: "UNKNOWN", task_state: "UNKNOWN", task_name: null, source: "NONE", quality: "UNOBSERVED", last_observed_at: null, response_ms: null, error_type: null, last_success_at: null, last_failure_at: null }], total: 1, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/services/dependency-graph?*", (route) => route.fulfill({ json: { nodes: [{ id: "sample-service", name: "Sample service", enabled: true, health_state: "UNKNOWN", quality: "UNOBSERVED", layer: 0, dependencies_ready: true, blocker_count: 0 }], edges: [], total: 1, truncated: false, cycle_detected: false } }));
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: /^서비스$/ }).click();
  await expect(page.locator("a.service-name")).toContainText("Sample service");
  await expect(page.getByRole("heading", { name: "의존 관계 지도" })).toBeVisible();
  await page.getByRole("button", { name: "테마 전환" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: "이벤트" }).click();
  await expect(page.getByRole("heading", { name: "상태 변경 이력" })).toBeVisible();
});

test("service registration and settings use only the existing same-origin registry API", async ({ page }) => {
  await signedIn(page);
  const created = { id: "fixture-http", name: "Fixture HTTP", service_type: "HTTP", description: "synthetic fixture", host_id: "fixture-host", adapter_type: "HTTP", target_url: "http://127.0.0.1:18081/health", check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2, enabled: true, registered_at: "2026-12-21T00:00:00Z", modified_at: "2026-12-21T00:00:00Z", last_observed_at: null, execution_state: "UNKNOWN", health_state: "UNKNOWN", task_state: "UNKNOWN", task_name: null, error_type: null, source: "NONE", quality: "UNOBSERVED", http_status: null, response_ms: null, consecutive_successes: 0, consecutive_failures: 0, last_success_at: null, last_failure_at: null };
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { items: [created], total: 1, limit: 100, offset: 0 } }));
  let postBody: Record<string, unknown> | undefined; let postOrigin: string | undefined;
  await page.route("**/api/v1/services", async (route) => { postBody = route.request().postDataJSON() as Record<string, unknown>; postOrigin = route.request().headers()["origin"]; await route.fulfill({ status: 201, json: created }); });
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: /^서비스$/ }).click();
  await page.getByRole("button", { name: "서비스 등록" }).click();
  await page.getByLabel("표시 이름").fill("Fixture HTTP"); await page.getByLabel("고유 ID").fill("fixture-http");
  await page.getByLabel("Health URL").fill("http://127.0.0.1:18081/health");
  await page.getByRole("button", { name: "등록", exact: true }).click();
  await expect(page.getByText("Fixture HTTP").first()).toBeVisible();
  expect(postBody?.check_interval_seconds).toBe(30);
  expect(postBody?.timeout_seconds).toBe(3);
  expect(postOrigin).toBe("http://127.0.0.1:5173");
});

test("alert center renders notification and incident states from explicit API fixtures", async ({ page }) => {
  await signedIn(page, { items: [{ id: "notification-fixture", incident_id: "incident-fixture", notification_type: "TRIGGERED", severity: "CRITICAL", title: "Fixture CPU alert", message: "Synthetic fixture threshold breach", created_at: "2026-12-22T00:00:00Z", read_at: null }], total: 1, unread_count: 1, limit: 50, offset: 0 });
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [{ id: "incident-fixture", rule_id: "rule-fixture", rule_name: "CPU fixture", target_type: "HOST", target_id: null, status: "OPEN", severity: "CRITICAL", first_seen_at: "2026-12-22T00:00:00Z", last_observed_at: "2026-12-22T00:01:00Z", resolved_at: null, observed_value: 96, cause: "Synthetic threshold breach", acknowledgement_note: null, closure_reason: null }], total: 1, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/alert-rules", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/notification-channels", (route) => route.fulfill({ json: [{ id: "in-app", name: "HomePilot internal", channel_type: "IN_APP", enabled: true, config: {}, created_at: "2026-12-22T00:00:00Z", updated_at: "2026-12-22T00:00:00Z" }] }));
  await page.route("**/api/v1/notification-deliveries?**", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 100, offset: 0 } }));

  await page.getByRole("link", { name: /^알림센터, 미확인 \d+건$/ }).click();
  await expect(page.getByRole("heading", { name: "알림센터" })).toBeVisible();
  await expect(page.getByText("Fixture CPU alert")).toBeVisible();
  await expect(page.getByText("미확인 1건")).toBeVisible();
  await page.getByRole("tab", { name: "장애 사건" }).click();
  await expect(page.getByText("Synthetic threshold breach")).toBeVisible();
  mkdirSync("../artifacts/verification/phase5", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/phase5/alerts-${test.info().project.name}.png`, fullPage: true });
});


test("virtual office shows registered services, keeps stale separate, and provides a text list", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "office-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: "2026-12-22T00:00:00Z", uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: null, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  const serviceItems = [{ id: "blogpilot-fixture", name: "BlogPilot fixture", service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "BLOGPILOT", enabled: true, execution_state: "RUNNING", health_state: "STALE", task_state: "RUNNING", task_name: "fixture task", source: "MOCK", quality: "MOCK", last_observed_at: "2026-12-21T00:00:00Z", response_ms: null, error_type: null, last_success_at: null, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 }];
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: serviceItems.length, limit: 100, offset: 0, items: serviceItems } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: [{ service_id: "blogpilot-fixture", state: "WORKING", reason: "fixture only", observed_at: "2026-12-21T00:00:00Z", task_completed_at: null }] }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));
  await page.goto("/office");
  await expect(page.getByTestId("office-page-title")).toBeVisible();
  const motionToggle = page.locator(".office-motion-toggle");
  await expect(motionToggle).not.toBeChecked();
  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(motionToggle).toBeChecked();
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await expect(motionToggle).not.toBeChecked();
  await expect(page.getByText("BlogPilot fixture").first()).toBeVisible();
  await expect(page.getByTestId("office-character-state")).toHaveText("상태 확인 중");
  await expect(page.getByText("오래된 관측").first()).toBeVisible();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-stale-count", "1");
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-scene-height", "900");
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("aria-label", /오래된 관측 1건/);
  await expect(page.getByText("확인된 작업 중")).toHaveCount(0);
  await expect.poll(async () => await page.getByTestId("office-canvas").count() + await page.getByTestId("office-canvas-fallback").count(), { timeout: 15000 }).toBe(1);
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  const initialOrder = await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.order);
  expect(initialOrder).toEqual(["blogpilot-fixture"]);
  await page.getByTestId("office-zoom-in").click();
  await expect(page.getByText("115%")).toBeVisible();
  await page.getByRole("button", { name: "화면 맞춤" }).click();
  await page.getByTestId("office-layout-edit").click();
  const canvas = page.getByTestId("office-canvas").locator("canvas");
  await canvas.scrollIntoViewIfNeeded();
  const bounds = await canvas.boundingBox();
  expect(bounds).not.toBeNull();
  const scale = bounds!.width / 1020;
  await page.mouse.move(bounds!.x + 510 * scale, bounds!.y + 380 * scale);
  await page.mouse.down();
  await page.mouse.move(bounds!.x + 650 * scale, bounds!.y + 380 * scale, { steps: 5 });
  await page.mouse.up();
  await page.getByTestId("office-layout-save").click();
  const savedLayout = await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.positions);
  expect(savedLayout["blogpilot-fixture"].x).toBeGreaterThan(600);
  await page.reload();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await page.getByTestId("office-layout-edit").click();
  await page.getByTestId("office-canvas").focus();
  await page.keyboard.press("ArrowRight");
  await page.getByTestId("office-layout-save").click();
  const nudgedLayout = await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.positions);
  expect(nudgedLayout["blogpilot-fixture"].x).toBeGreaterThan(savedLayout["blogpilot-fixture"].x);
  serviceItems.unshift({ ...serviceItems[0]!, id: "new-api-service", name: "New API service", health_state: "UNKNOWN", task_state: "UNKNOWN", task_name: null });
  await page.reload();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  const expandedLayout = await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.positions);
  const expandedOrder = await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.order);
  expect(expandedOrder).toEqual(["blogpilot-fixture", "new-api-service"]);
  expect(expandedLayout["blogpilot-fixture"]).toEqual(nudgedLayout["blogpilot-fixture"]);
  mkdirSync("../artifacts/verification/autonomous/office-placement", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-placement/office-fixture-${test.info().project.name}.png`, fullPage: true });
  if (test.info().project.name === "mobile") expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.locator("canvas").evaluate((canvas) => canvas.dispatchEvent(new Event("webglcontextlost", { cancelable: true })));
  await expect(page.getByTestId("office-canvas-fallback")).toBeVisible();
  await expect(page.getByTestId("office-canvas")).toHaveCount(0);
});

test("idle office character breathes while stationary and pauses for reduced motion", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const now = new Date().toISOString();
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "idle-motion-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: now, uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: now, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  const service = { id: "idle-motion-fixture", name: "Idle motion fixture", service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "HTTP", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY", task_state: "UNKNOWN", task_name: null, source: "MOCK", quality: "MOCK", last_observed_at: now, response_ms: null, error_type: null, last_success_at: now, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 };
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: 1, limit: 100, offset: 0, items: [service] } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: [{ service_id: service.id, state: "IDLE", reason: "fixture has no active task", observed_at: now, task_completed_at: null }] }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));

  await page.goto("/office");
  const office = page.getByTestId("office-canvas");
  await expect(office).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await page.locator("canvas").scrollIntoViewIfNeeded();
  await expect.poll(async () => office.getAttribute("data-meeting-visitors"), { timeout: 8000 }).toBe("1");

  const idleBefore = await page.locator("canvas").screenshot();
  await page.waitForTimeout(800);
  const idleAfter = await page.locator("canvas").screenshot();
  expect(Buffer.compare(idleBefore, idleAfter)).not.toBe(0);

  await page.emulateMedia({ reducedMotion: "reduce" });
  await expect(page.locator(".office-motion-toggle")).toBeChecked();
  await page.waitForTimeout(250);
  const pausedBefore = await page.locator("canvas").screenshot();
  await page.waitForTimeout(700);
  const pausedAfter = await page.locator("canvas").screenshot();
  expect(Buffer.compare(pausedBefore, pausedAfter)).toBe(0);
});

test("virtual office replans decorative routes after saving a moved workstation", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "office-layout-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: 1, limit: 100, offset: 0, items: [{ id: "layout-idle", name: "Layout IDLE fixture", service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "GENERIC", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY", task_state: "IDLE", task_name: null, source: "MOCK", quality: "MOCK", last_observed_at: "2026-12-21T00:00:00Z", response_ms: null, error_type: null, last_success_at: null, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 }] } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: [{ service_id: "layout-idle", state: "IDLE", reason: "fixture only", observed_at: "2026-12-21T00:00:00Z", task_completed_at: null }] }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.goto("/office");
  const office = page.getByTestId("office-canvas");
  await expect(office).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await expect(office).toHaveAttribute("data-layout-replan-count", "0");
  await page.getByTestId("office-layout-edit").click();
  const canvas = office.locator("canvas");
  await canvas.scrollIntoViewIfNeeded();
  const bounds = await canvas.boundingBox();
  expect(bounds).not.toBeNull();
  const scale = bounds!.width / 1020;
  await page.mouse.move(bounds!.x + 510 * scale, bounds!.y + 380 * scale);
  await page.mouse.down();
  await page.mouse.move(bounds!.x + 650 * scale, bounds!.y + 380 * scale, { steps: 5 });
  await page.mouse.up();
  await page.getByTestId("office-layout-save").click();
  await expect.poll(async () => Number(await office.getAttribute("data-layout-replan-count"))).toBeGreaterThan(0);
  const movedBounds = await office.locator("canvas").boundingBox();
  expect(movedBounds).not.toBeNull();
  await page.mouse.click(movedBounds!.x + 650 * scale, movedBounds!.y + 425 * scale);
  await expect(page.getByTestId("office-character-state")).toHaveAttribute("data-character-state", "IDLE");
});

test("virtual office layout editing preserves an idle character's current room position", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const now = new Date().toISOString();
  const service = { id: "layout-current-position", name: "Layout current position", service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "GENERIC", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY", task_state: "IDLE", task_name: null, source: "MOCK", quality: "MOCK", last_observed_at: now, response_ms: null, error_type: null, last_success_at: now, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 };
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "layout-current-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: now, uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: now, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: 1, limit: 100, offset: 0, items: [service] } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: [{ service_id: service.id, state: "IDLE", reason: "fixture has no active task", observed_at: now, task_completed_at: null }] }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));

  await page.goto("/office");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await canvas.scrollIntoViewIfNeeded();
  await expect.poll(() => canvas.getAttribute("data-meeting-visitors"), { timeout: 12000 }).toBe("1");
  const positionBefore = await page.evaluate(() => JSON.parse(document.querySelector<HTMLElement>('[data-testid="office-canvas"]')?.dataset.characterPositions ?? "[]"));
  expect(positionBefore[0]).toMatchObject({ id: "layout-current-position", x: 470 });
  expect(Math.abs(positionBefore[0].y - 70)).toBeLessThan(1);
  await page.getByTestId("office-layout-edit").click();
  const positionAfter = await page.evaluate(() => JSON.parse(document.querySelector<HTMLElement>('[data-testid="office-canvas"]')?.dataset.characterPositions ?? "[]"));
  expect(positionAfter[0]).toMatchObject({ id: "layout-current-position", x: 470 });
  expect(Math.abs(positionAfter[0].y - positionBefore[0].y)).toBeLessThan(1);
});

test("virtual office layout editing rejects a drag into another character's current position", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  const now = new Date().toISOString();
  const makeService = (id: string) => ({ id, name: id, service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "GENERIC", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY", task_state: "RUNNING", task_name: "fixture work", source: "MOCK", quality: "MOCK", last_observed_at: now, response_ms: null, error_type: null, last_success_at: now, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 });
  const services = [makeService("collision-first"), makeService("collision-second")];
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "layout-collision-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: now, uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: now, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: services.length, limit: 100, offset: 0, items: services } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: services.map((service) => ({ service_id: service.id, state: "WORKING", reason: "fixture work", observed_at: now, task_completed_at: null })) }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));

  await page.goto("/office");
  const office = page.getByTestId("office-canvas");
  await expect(office).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  const rendered = async () => page.evaluate(() => JSON.parse(document.querySelector<HTMLElement>('[data-testid="office-canvas"]')?.dataset.characterPositions ?? "[]"));
  const before = await rendered();
  const first = before.find((item: { id: string }) => item.id === "collision-first");
  const second = before.find((item: { id: string }) => item.id === "collision-second");
  expect(first).toBeTruthy();
  expect(second).toBeTruthy();

  await page.getByTestId("office-layout-edit").click();
  const canvas = office.locator("canvas");
  await canvas.scrollIntoViewIfNeeded();
  const bounds = await canvas.boundingBox();
  expect(bounds).not.toBeNull();
  const scale = bounds!.width / 1020;
  await page.mouse.move(bounds!.x + first.x * scale, bounds!.y + (first.y - 24) * scale);
  await page.mouse.down();
  await page.mouse.move(bounds!.x + second.x * scale, bounds!.y + (second.y - 24) * scale, { steps: 8 });
  await page.mouse.up();
  await page.getByTestId("office-layout-save").click();
  const after = await rendered();
  const moved = after.find((item: { id: string }) => item.id === "collision-first");
  const blocker = after.find((item: { id: string }) => item.id === "collision-second");
  expect(moved).toBeTruthy();
  expect(blocker).toBeTruthy();
  expect(Math.abs(moved.x - blocker.x) >= 128 || Math.abs(moved.y - blocker.y) >= 108).toBe(true);
});

test("virtual office lets two idle characters reach their adjacent meeting seats", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const now = new Date().toISOString();
  const services = ["meeting-first", "meeting-second"].map((id) => ({ id, name: id, service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "GENERIC", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY", task_state: "IDLE", task_name: null, source: "MOCK", quality: "MOCK", last_observed_at: now, response_ms: null, error_type: null, last_success_at: now, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 }));
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "meeting-clearance-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: now, uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: now, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: services.length, limit: 100, offset: 0, items: services } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: services.map((service) => ({ service_id: service.id, state: "IDLE", reason: "fixture has no active task", observed_at: now, task_completed_at: null })) }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));

  await page.goto("/office");
  const office = page.getByTestId("office-canvas");
  await expect(office).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await office.scrollIntoViewIfNeeded();
  const visited = new Set<string>();
  await expect.poll(async () => {
    const positions = await page.evaluate(() => JSON.parse(document.querySelector<HTMLElement>('[data-testid="office-canvas"]')?.dataset.characterPositions ?? "[]"));
    for (const position of positions) {
      const seat = position.id === "meeting-first" ? { x: 470, y: 70 } : { x: 530, y: 70 };
      if (Math.hypot(position.x - seat.x, position.y - seat.y) < 5) visited.add(position.id);
    }
    return visited.size;
  }, { timeout: 20000 }).toBe(2);
  expect([...visited].sort()).toEqual(["meeting-first", "meeting-second"]);
});

test("virtual office keeps the final service labels inside 5, 10 and 30 service scenes", async ({ page }) => {
  await page.goto("/demo/office");
  const scenario = page.locator(".demo-scenario select");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toBeVisible();
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  for (const [value, height] of [["small", "900"], ["ten", "1024"], ["thirty", "1528"]]) {
    await scenario.selectOption(value);
    await expect(canvas).toHaveAttribute("data-scene-height", height);
  }
  await expect(canvas).toHaveAttribute("data-appearance-count", "30");
  await expect(page.getByLabel("캐릭터 외형").locator("option")).toHaveCount(31);
  mkdirSync("../artifacts/verification/product/office-30", { recursive: true });
  await canvas.screenshot({ path: `../artifacts/verification/product/office-30/${test.info().project.name}.png` });
  await page.getByLabel("캐릭터 외형").selectOption("29");
  await page.getByRole("button", { name: "저장", exact: true }).click();
  await page.reload();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await scenario.selectOption("thirty");
  await expect(page.getByLabel("캐릭터 외형")).toHaveValue("29");
});

test("virtual office records comparable 5, 10 and 30 service renderer samples", async ({ page, browser }, testInfo) => {
  // Mobile DPR 3 software rendering can make the unchanged 8 x 1-second
  // observations take longer than two minutes on a hosted runner.
  test.setTimeout(180_000);
  const evidenceDirectory = process.env.HOMEPILOT_RENDER_EVIDENCE_DIR ?? "../artifacts/verification/product/office-performance";
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/demo/office");
  const scenario = page.getByLabel("시나리오");
  const mount = page.getByTestId("office-canvas");
  await expect(mount).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  const renderer = await mount.locator("canvas").evaluate((canvas) => {
    const gl = canvas.getContext("webgl2") ?? canvas.getContext("webgl");
    if (!gl) return "unavailable";
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    return info ? String(gl.getParameter(info.UNMASKED_RENDERER_WEBGL)) : String(gl.getParameter(gl.RENDERER));
  });
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Performance.enable");
  const performanceMetrics = async () => new Map((await cdp.send("Performance.getMetrics")).metrics.map((metric) => [metric.name, metric.value]));
  const browserCdp = await browser.newBrowserCDPSession();
  const processMetrics = async () => {
    try {
      return new Map((await browserCdp.send("SystemInfo.getProcessInfo")).processInfo.map((process) => [process.id, { type: process.type, cpuTime: process.cpuTime }]));
    } catch {
      return null;
    }
  };
  const scenarios = [];
  for (const [value, services, height] of [["small", 5, "900"], ["ten", 10, "1024"], ["thirty", 30, "1528"]] as const) {
    await scenario.selectOption(value);
    await expect(mount).toHaveAttribute("data-scene-height", height, { timeout: 10000 });
    await page.waitForTimeout(2000);
    const rendererResolution = Number(await mount.getAttribute("data-renderer-resolution"));
    expect(rendererResolution, "renderer resolution is recorded for each scene size").toBeGreaterThan(0);
    expect(rendererResolution).toBeLessThanOrEqual(1);
    if (services === 30) {
      expect(rendererResolution, "large scenes should use the bounded pixel-area profile").toBeGreaterThan(0.8);
      expect(rendererResolution, "large scenes should keep sufficient pixel density").toBeLessThan(0.95);
    }
    else {
      expect(rendererResolution).toBeGreaterThan(0.95);
      expect(rendererResolution).toBeLessThanOrEqual(1);
    }
    const drawCountBeforeZoom = Number(await mount.getAttribute("data-draw-count"));
    const resizeCountBeforeZoom = Number(await mount.getAttribute("data-renderer-resize-count"));
    await page.locator(".office-controls button").nth(1).click();
    await expect.poll(async () => Number(await mount.getAttribute("data-draw-count"))).toBeGreaterThan(drawCountBeforeZoom);
    await expect(mount).toHaveAttribute("data-renderer-resize-count", String(resizeCountBeforeZoom));
    const drawCountAfterZoom = Number(await mount.getAttribute("data-draw-count"));
    await page.locator(".office-controls button").nth(0).click();
    await expect.poll(async () => Number(await mount.getAttribute("data-draw-count"))).toBeGreaterThan(drawCountAfterZoom);
    await expect(mount).toHaveAttribute("data-renderer-resize-count", String(resizeCountBeforeZoom));
    const samples = [];
    for (let sample = 0; sample < 8; sample += 1) {
      await expect(mount, "renderer resize instrumentation is available").toHaveAttribute("data-renderer-resize-count", /^\d+$/);
      const resizeCountBefore = Number(await mount.getAttribute("data-renderer-resize-count"));
      const before = await performanceMetrics();
      const processesBefore = await processMetrics();
      await page.waitForTimeout(1000);
      const after = await performanceMetrics();
      const resizeCountAfter = Number(await mount.getAttribute("data-renderer-resize-count"));
      expect(resizeCountAfter, "steady-size animation must not resize the Pixi renderer").toBe(resizeCountBefore);
      const processesAfter = await processMetrics();
      const sampleSeconds = (after.get("Timestamp") ?? 0) - (before.get("Timestamp") ?? 0);
      const pageRendererCpuPercent = sampleSeconds > 0 && before.has("ProcessTime") && after.has("ProcessTime")
        ? Math.max(0, ((after.get("ProcessTime")! - before.get("ProcessTime")!) / sampleSeconds) * 100)
        : null;
      const processCpuPercent = (typePattern?: RegExp) => {
        if (sampleSeconds <= 0 || processesBefore === null || processesAfter === null) return null;
        const cpuSeconds = [...processesAfter.entries()].reduce((total, [id, process]) => {
          const prior = processesBefore.get(id);
          return prior && (!typePattern || typePattern.test(process.type)) ? total + Math.max(0, process.cpuTime - prior.cpuTime) : total;
        }, 0);
        return (cpuSeconds / sampleSeconds) * 100;
      };
      samples.push({
        ...await mount.evaluate((element) => ({
        fps: Number(element.getAttribute("data-fps")),
        frameMeanMs: Number(element.getAttribute("data-frame-mean-ms")),
        frameP95Ms: Number(element.getAttribute("data-frame-p95-ms")),
        frameMaxMs: Number(element.getAttribute("data-frame-max-ms")),
        })),
        sampleSeconds,
        rendererProcessCpuPercent: pageRendererCpuPercent,
        browserProcessCpuPercent: processCpuPercent(),
        gpuProcessCpuPercent: processCpuPercent(/gpu/i),
        jsHeapUsedBytes: after.get("JSHeapUsedSize") ?? null,
        jsHeapTotalBytes: after.get("JSHeapTotalSize") ?? null,
      });
    }
    mkdirSync(evidenceDirectory, { recursive: true });
    await page.screenshot({ path: `${evidenceDirectory}/${services}-services-${testInfo.project.name}.png`, fullPage: true });
    scenarios.push({ services, rendererResolution, samples });
  }
  const devicePixelRatio = await page.evaluate(() => window.devicePixelRatio);
  const evidence = {
    sourceRevision: process.env.GITHUB_SHA ?? "local-working-tree",
    comparisonArtifact: "artifacts/verification/product/performance/office-rendering-5-10-30.json",
    method: `browser ticker and Chromium CDP Performance samples after 2-second warmup; eight 1-second observations per scene; viewport 1440x1000; DPR ${devicePixelRatio}`,
    cpuMetric: "Chromium page renderer ProcessTime delta / CDP Timestamp delta; percentage of one CPU core; null when unavailable",
    browserCpuMetric: "sum of Chromium process cpuTime deltas / CDP Timestamp delta; percentage of one logical core and may exceed 100; null when unavailable",
    gpuCpuMetric: "Chromium process cpuTime deltas for GPU process types; percentage of one logical core and may exceed 100; null when unavailable",
    memoryMetric: "Chromium page renderer JavaScript heap used/total bytes; OS process RSS and total browser RAM are not measured",
    renderer,
    browser: await page.evaluate(() => navigator.userAgent),
    devicePixelRatio,
    maxFpsConfigured: 30,
    scenarios,
  };
  mkdirSync(evidenceDirectory, { recursive: true });
  writeFileSync(`${evidenceDirectory}/rendering-${testInfo.project.name}.json`, `${JSON.stringify(evidence, null, 2)}\n`);
  expect(scenarios).toHaveLength(3);
  expect(scenarios.every((scenario) => scenario.samples.every((sample) => Number.isFinite(sample.fps) && sample.fps > 0))).toBe(true);
});

test("idle demo characters visit separate meeting seats without changing their API state", async ({ page }) => {
  test.setTimeout(90_000);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/demo/office");
  await page.getByLabel("시나리오").selectOption("small");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await canvas.scrollIntoViewIfNeeded();
  await expect.poll(async () => Number(await canvas.getAttribute("data-unique-walking-pose-count"))).toBeGreaterThan(0);
  await expect.poll(async () => Number(await canvas.getAttribute("data-unique-walking-active-count")), { timeout: 15000 }).toBeGreaterThan(0);
  mkdirSync("../artifacts/verification/autonomous/office-movement", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-movement/walking-pose-${test.info().project.name}.png`, fullPage: true });
  await expect.poll(async () => Number(await canvas.getAttribute("data-meeting-visitors")), { timeout: 15000 }).toBeGreaterThan(0);
  await expect(page.getByText("IDLE 캐릭터의 회의실·라운지 이동은 장식 애니메이션입니다. 서비스 상태와 작업 결과는 바뀌지 않습니다.")).toBeVisible();
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-movement/meeting-room-${test.info().project.name}.png`, fullPage: true });
  await expect.poll(async () => Number(await canvas.getAttribute("data-lounge-visitors")), { timeout: 55_000 }).toBeGreaterThan(0);
  await expect.poll(async () => Number(await canvas.getAttribute("data-lounge-caption-aligned-count"))).toBeGreaterThan(0);
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-movement/lounge-caption-${test.info().project.name}.png`, fullPage: true });
});

test("reenabling one idle character joins its next shared ambient slot", async ({ page }) => {
  test.setTimeout(60_000);
  await page.addInitScript(() => localStorage.setItem("homepilot.office.preferences.v1", JSON.stringify({
    version: 1,
    state: { characters: { blogpilot: { name: "BlogPilot", role: "operator", palette: -1, bubble: true, animation: false } } },
  })));
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/demo/office");
  await page.locator(".demo-scenario select").selectOption("small");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15_000 });

  const preferences = page.getByTestId("office-preferences");
  await preferences.locator("select").nth(2).selectOption("blogpilot");
  const characterMotion = preferences.locator('input[type="checkbox"]').last();
  await expect(characterMotion).not.toBeChecked();
  await characterMotion.check();
  await preferences.getByRole("button", { name: "저장" }).click();

  const overlapSamples = await page.evaluate(() => new Promise<Array<{ walking: number; meetings: number; lounge: number }>>((resolve, reject) => {
    const element = document.querySelector<HTMLElement>('[data-testid="office-canvas"]');
    if (!element) { reject(new Error("office canvas not found during ambient sampling")); return; }
    const samples: Array<{ walking: number; meetings: number; lounge: number }> = [];
    const timer = window.setInterval(() => {
      const data = element.dataset;
      samples.push({ walking: Number(data.walkingCount), meetings: Number(data.meetingVisitors), lounge: Number(data.loungeVisitors) });
      if (samples.length >= 90) { window.clearInterval(timer); resolve(samples); }
    }, 100);
  }));
  for (const [sample, frame] of overlapSamples.entries()) {
    expect(frame.walking + frame.meetings + frame.lounge, JSON.stringify({ sample, frame })).toBeLessThanOrEqual(1);
  }
  expect(overlapSamples.some((frame) => frame.walking + frame.meetings + frame.lounge === 1)).toBe(true);
});

test("idle demo character visits the illustrated lounge as decorative motion", async ({ page }) => {
  test.setTimeout(70_000);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/demo/office");
  await page.getByLabel("시나리오").selectOption("small");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await expect.poll(async () => Number(await canvas.getAttribute("data-lounge-visitors")), { timeout: 60_000 }).toBeGreaterThan(0);
  await expect(page.getByText(/서비스 상태와 작업 결과는 바뀌지 않습니다/)).toBeVisible();
  mkdirSync("../artifacts/verification/autonomous/office-lounge", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-lounge/lounge-visit-${test.info().project.name}.png`, fullPage: true });
});

test("demo work state transition returns characters from the meeting room to their workstations", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/demo/office");
  const scenario = page.locator(".demo-scenario select");
  const canvas = page.getByTestId("office-canvas");
  await scenario.selectOption("small");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await expect.poll(async () => Number(await canvas.getAttribute("data-meeting-visitors")), { timeout: 15000 }).toBeGreaterThan(0);

  await scenario.selectOption("working");
  await expect.poll(async () => Number(await canvas.getAttribute("data-state-return-walkers")), { timeout: 5000 }).toBeGreaterThan(0);
  mkdirSync("../artifacts/verification/autonomous/office-movement", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-movement/working-return-${test.info().project.name}.png`, fullPage: true });
  await expect.poll(async () => Number(await canvas.getAttribute("data-state-return-walkers")), { timeout: 5000 }).toBe(0);
  await expect(canvas).toHaveAttribute("data-meeting-visitors", "0");
});

test("virtual office remains available when optional walking atlases fail to load", async ({ page }) => {
  await page.route("**/office-characters-legacy-walking-v1*.webp", (route) => route.abort());
  await page.route("**/office-characters-unique-walking-v2*.webp", (route) => route.abort());
  await page.route("**/office-characters-unique-walking-alt-v1*.webp", (route) => route.abort());
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.goto("/demo/office");
  await page.getByLabel("시나리오").selectOption("small");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await expect(canvas).toHaveAttribute("data-unique-walking-pose-count", "0");
  await expect.poll(async () => Number(await canvas.getAttribute("data-meeting-visitors")), { timeout: 15000 }).toBeGreaterThan(0);
});

test("demo office exposes an interactive service list when graphics contexts are unavailable", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "gpu", { configurable: true, value: undefined });
    const denyGraphicsContext = function () {
      return null;
    };
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", { configurable: true, value: denyGraphicsContext });
    if (typeof OffscreenCanvas !== "undefined") {
      Object.defineProperty(OffscreenCanvas.prototype, "getContext", { configurable: true, value: denyGraphicsContext });
    }
  });
  await page.goto("/demo/office");
  const fallback = page.getByTestId("office-canvas-fallback");
  await expect(fallback).toBeVisible();
  await expect(fallback.getByRole("listitem")).toHaveCount(12);
  const firstService = fallback.getByRole("button").first();
  const serviceName = await firstService.locator("strong").innerText();
  await firstService.click();
  await expect(firstService).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".demo-state-note").last()).toContainText(`선택 서비스: ${serviceName}`);
  mkdirSync("../artifacts/verification/product/office-rendering", { recursive: true });
  await fallback.screenshot({ path: `../artifacts/verification/product/office-rendering/graphics-fallback-${test.info().project.name}.png` });
  if (test.info().project.name === "mobile") {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test("mobile virtual office pinch zoom updates the saved zoom setting", async ({ page, context }) => {
  test.skip(test.info().project.name !== "mobile", "Pinch interaction is a mobile-only behavior");
  await page.goto("/demo/office");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await canvas.scrollIntoViewIfNeeded();
  const bounds = await canvas.boundingBox();
  expect(bounds).not.toBeNull();
  const cdp = await context.newCDPSession(page);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [
    { id: 1, x: bounds!.x + bounds!.width * 0.36, y: bounds!.y + bounds!.height * 0.55 },
    { id: 2, x: bounds!.x + bounds!.width * 0.64, y: bounds!.y + bounds!.height * 0.55 },
  ] });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [
    { id: 1, x: bounds!.x + bounds!.width * 0.2, y: bounds!.y + bounds!.height * 0.55 },
    { id: 2, x: bounds!.x + bounds!.width * 0.8, y: bounds!.y + bounds!.height * 0.55 },
  ] });
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await expect(page.locator(".office-controls")).toContainText("160%");
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.zoom)).toBe(1.6);
});

test("virtual office camera pan persists across reloads", async ({ page }) => {
  await page.goto("/demo/office");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  const bounds = await canvas.boundingBox();
  expect(bounds).not.toBeNull();
  await page.mouse.move(bounds!.x + bounds!.width * 0.12, bounds!.y + bounds!.height * 0.12);
  await page.mouse.down();
  await page.mouse.move(bounds!.x + bounds!.width * 0.22, bounds!.y + bounds!.height * 0.18, { steps: 4 });
  await page.mouse.up();
  const savedPan = await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.pan);
  expect(savedPan).toEqual({ x: expect.any(Number), y: expect.any(Number) });
  expect(Math.abs(savedPan.x) + Math.abs(savedPan.y)).toBeGreaterThan(0);
  mkdirSync("../artifacts/verification/autonomous/office-movement", { recursive: true });
  await page.screenshot({ path: `../artifacts/verification/autonomous/office-movement/camera-pan-${test.info().project.name}.png`, fullPage: true });
  await page.reload();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.pan)).toEqual(savedPan);
});

test("PWA keeps API data out of its offline cache", async ({ page, context }) => {
  await page.goto("/demo/office");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const cachedPaths = await page.evaluate(async () => {
    const cache = await caches.open("homepilot-static-v2");
    return (await cache.keys()).map((request) => new URL(request.url).pathname);
  });
  expect(cachedPaths).toContain("/icons/homepilot-192.svg");
  expect(cachedPaths).toContain("/index.html");
  expect(cachedPaths.some((path) => path.startsWith("/api/"))).toBe(false);
  await page.evaluate(async () => { try { await fetch("/api/v1/pwa-offline-probe"); } catch { /* the dev API is intentionally absent */ } });
  await context.setOffline(true);
  const offlineApiResult = await page.evaluate(async () => {
    try { const response = await fetch("/api/v1/pwa-offline-probe"); return response.status; }
    catch { return null; }
  });
  expect(offlineApiResult).toBeNull();
});

test("virtual office expands a crowded saved layout and renders 30 working identities", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const ids = Array.from({ length: 16 }, (_, index) => ["homepilot", "blogpilot", "publichub", "immich", "demo-api", "demo-worker", "demo-db", "demo-cache"][index % 8]! + (index < 8 ? "" : `-${String(index + 1).padStart(2, "0")}`));
  const positions = Object.fromEntries(ids.map((id, index) => [id, { x: [140, 420, 700, 910][index % 4], y: [412, 620, 828, 1036][Math.floor(index / 4)] }]));
  const now = new Date().toISOString();
  const services = Array.from({ length: 30 }, (_, index) => ({ id: ["homepilot", "blogpilot", "publichub", "immich", "demo-api", "demo-worker", "demo-db", "demo-cache"][index % 8]! + (index < 8 ? "" : `-${String(index + 1).padStart(2, "0")}`), name: `Service ${index + 1}`, service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture-host", adapter_type: "HTTP", enabled: true, execution_state: "RUNNING", health_state: "HEALTHY", task_state: "IDLE", task_name: null, source: "MOCK", quality: "MOCK", last_observed_at: now, response_ms: null, error_type: null, last_success_at: null, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 }));
  await page.addInitScript((saved) => localStorage.setItem("homepilot.office.preferences.v1", JSON.stringify({ state: { positions: saved }, version: 1 })), positions);
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "layout-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: now, uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: now, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: services.length, limit: 100, offset: 0, items: services } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: services.map((service) => ({ service_id: service.id, state: "WORKING", reason: "fixture task state", observed_at: now, task_completed_at: null })) }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));
  await page.goto("/office");
  expect(await page.evaluate(() => Object.keys(JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state.positions ?? {}).length)).toBe(16);
  const canvas = page.getByTestId("office-canvas");
  const scene = page.locator(".office-canvas");
  await expect(page.locator(".office-service-list li")).toHaveCount(30);
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await canvas.scrollIntoViewIfNeeded();
  await expect(canvas).toHaveAttribute("data-working-alternate-available-count", "30");
  await expect.poll(async () => Number(await canvas.getAttribute("data-working-main-frame-count")), { timeout: 5000 }).toBeGreaterThan(0);
  await expect.poll(async () => Number(await canvas.getAttribute("data-working-alternate-frame-count")), { timeout: 5000 }).toBeGreaterThan(0);
  await expect.poll(async () => Number(await canvas.getAttribute("data-scene-height"))).toBeGreaterThan(1138);
  mkdirSync("../artifacts/verification/autonomous/office-placement", { recursive: true });
  await scene.screenshot({ path: `../artifacts/verification/autonomous/office-placement/working-layout-30-${test.info().project.name}.png` });
  await page.getByLabel("조명").selectOption("DAY");
  await expect(scene).toHaveCSS("background-image", /office-backdrop-pixel-day-v1/);
  await page.getByLabel("조명").selectOption("NIGHT");
  await expect(scene).toHaveCSS("background-image", /office-backdrop-pixel-night-v1/);
});

test("virtual office fixture presents each API character state without inferred work", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "no-preference" });
  const states = ["UNKNOWN", "IDLE", "WORKING", "SUCCESS", "WARNING", "ERROR", "OFFLINE"] as const;
  await page.addInitScript((ids) => {
    const characters = Object.fromEntries(ids.map((state) => [`state-${state.toLowerCase()}`, { name: `${state} fixture`, role: "operator", palette: -1, bubble: true, animation: false }]));
    characters["state-working"] = { name: "WORKING legacy", role: "operator", palette: 0, bubble: true, animation: true };
    characters["state-idle"].animation = true;
    characters["state-error"].animation = true;
    characters["state-warning"] = { name: "WARNING fixture", role: "operator", palette: -1, bubble: true, animation: true };
    localStorage.setItem("homepilot.office.preferences.v1", JSON.stringify({ version: 1, state: { characters } }));
  }, states);
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "character-fixture" } }));
  await page.route("**/api/v1/notifications?*", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: { version: "0.4.0", environment: "fixture", started_at_utc: "2026-12-22T00:00:00Z", uptime_seconds: 30, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: null, consecutive_failures: 0, database_size_bytes: 1024, database_wal_size_bytes: 0 } }));
  const now = new Date().toISOString();
  const services = states.map((state) => ({ id: `state-${state.toLowerCase()}`, name: `${state} fixture`, service_type: "APPLICATION", description: null, target_url: null, host_id: "fixture", adapter_type: "HTTP", enabled: state !== "OFFLINE", execution_state: state === "OFFLINE" ? "STOPPED" : "UNKNOWN", health_state: state === "WARNING" ? "DEGRADED" : state === "ERROR" ? "UNHEALTHY" : state === "OFFLINE" ? "OFFLINE" : "HEALTHY", task_state: state === "WORKING" ? "RUNNING" : state === "SUCCESS" ? "SUCCESS" : "UNKNOWN", task_name: state === "WORKING" ? "Fixture task" : null, source: "MOCK", quality: "MOCK", last_observed_at: now, response_ms: null, error_type: null, last_success_at: null, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 }));
  await page.route("**/api/v1/services?**", (route) => route.fulfill({ json: { total: services.length, limit: 100, offset: 0, items: services } }));
  await page.route("**/api/v1/characters/states", (route) => route.fulfill({ json: states.map((state) => ({ service_id: `state-${state.toLowerCase()}`, state, reason: "fixture only", observed_at: now, task_completed_at: null, recovery_status: state === "ERROR" || state === "IDLE" ? "RUNNING" : state === "WARNING" ? "AWAITING_APPROVAL" : state === "OFFLINE" ? "REQUESTED" : null })) }));
  await page.route("**/api/v1/docker/containers?**", (route) => route.fulfill({ json: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED", items: [], registered_services: [], total: 0, limit: 100, offset: 0 } }));
  await page.route("**/api/v1/events?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/incidents?**", (route) => route.fulfill({ json: { items: [], total: 0, limit: 5, offset: 0 } }));
  await page.route("**/api/v1/ai/provider", (route) => route.fulfill({ json: { provider: "RULE", rule_available: true, mock_available: false, codex_enabled: false, codex_status: "DISABLED", automatic_enabled: false, daily_limit: 3, concurrency: 1, timezone: "Asia/Seoul", daily_reports_enabled: false, daily_report_time: "08:00", weekly_reports_enabled: false, weekly_report_weekday: 0, weekly_report_time: "08:00", report_retention_days: 365 } }));
  await page.route("**/api/v1/ai/jobs?*", (route) => route.fulfill({ json: { items: [], total: 0, limit: 20, offset: 0 } }));
  await page.goto("/office");
  await expect(page.getByTestId("office-page-title")).toBeVisible();
  await expect(page.locator(".office-service-list li")).toHaveCount(7);
  await expect(page.locator('.office-recovery-state[data-recovery-status="RUNNING"]')).toHaveCount(2);
  await expect(page.locator('.office-recovery-state[data-recovery-status="AWAITING_APPROVAL"]')).toHaveCount(1);
  await expect(page.locator('.office-recovery-state[data-recovery-status="REQUESTED"]')).toHaveCount(1);
  await expect.poll(async () => await page.getByTestId("office-canvas").count() + await page.getByTestId("office-canvas-fallback").count(), { timeout: 15000 }).toBe(1);
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await expect(canvas).toHaveAttribute("data-recovery-visual-count", "4");
  await expect(canvas).toHaveAttribute("data-recovery-running-count", "2");
  await canvas.scrollIntoViewIfNeeded();
  await expect.poll(async () => Number(await canvas.getAttribute("data-recovery-workers")), { timeout: 5000 }).toBeGreaterThan(0);
  mkdirSync("../artifacts/verification/product/recovery-visual-states", { recursive: true });
  await canvas.locator("canvas").screenshot({ path: `../artifacts/verification/product/recovery-visual-states/${test.info().project.name}-running.png` });
  await page.locator(".office-service-list li").filter({ hasText: "ERROR fixture" }).getByRole("button").click();
  await expect(page.getByTestId("office-character-state")).toHaveAttribute("data-character-state", "ERROR");
  await expect(page.locator('.office-facts [data-health-state="UNHEALTHY"]')).toHaveCount(1);
  await expect(page.locator(".office-facts [data-recovery-status]")).toHaveAttribute("data-recovery-status", "RUNNING");
  await expect(canvas).toHaveAttribute("data-recovery-running-count", "2");
  await expect(canvas).toHaveAttribute("data-unique-working-pose-count", "0");
  mkdirSync("../artifacts/verification/product/character-work-poses", { recursive: true });
  await canvas.scrollIntoViewIfNeeded();
  await expect(canvas).toHaveAttribute("data-working-alternate-available-count", "1");
  await expect.poll(async () => Number(await canvas.getAttribute("data-working-main-frame-count")), { timeout: 5000 }).toBe(1);
  await page.screenshot({ path: `../artifacts/verification/product/character-work-poses/${test.info().project.name}-work-main.png`, fullPage: true });
  await expect.poll(async () => Number(await canvas.getAttribute("data-working-alternate-frame-count")), { timeout: 5000 }).toBe(1);
  await page.screenshot({ path: `../artifacts/verification/product/character-work-poses/${test.info().project.name}.png`, fullPage: true });

  await page.evaluate(() => {
    const key = "homepilot.office.preferences.v1";
    const stored = JSON.parse(localStorage.getItem(key) ?? "{}") as { state?: { characters?: Record<string, { animation?: boolean }> } };
    for (const preference of Object.values(stored.state?.characters ?? {})) preference.animation = false;
    if (stored.state?.characters?.["state-warning"]) stored.state.characters["state-warning"].animation = true;
    localStorage.setItem(key, JSON.stringify(stored));
  });
  await page.reload();
  await expect(page.getByTestId("office-page-title")).toBeVisible();
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15000 });
  await canvas.scrollIntoViewIfNeeded();
  const firstWarningFrame = await canvas.locator("canvas").screenshot();
  await page.waitForTimeout(520);
  const laterWarningFrame = await canvas.locator("canvas").screenshot();
  expect(Buffer.compare(firstWarningFrame, laterWarningFrame)).not.toBe(0);
  mkdirSync("../artifacts/verification/product/character-status-motions", { recursive: true });
  await canvas.locator("canvas").screenshot({ path: `../artifacts/verification/product/character-status-motions/${test.info().project.name}-warning.png` });
});

test("live Phase 7 AI analysis flow uses the isolated FastAPI and SQLite backend", async ({ page }) => {
  const username = process.env.HOMEPILOT_E2E_USERNAME;
  const password = process.env.HOMEPILOT_E2E_PASSWORD;
  test.skip(!username || !password, "requires the disposable Phase 7 localhost backend");

  await page.goto("/login");
  await page.locator("#username").fill(username!);
  await page.locator("#password").fill(password!);
  const loginResponse = page.waitForResponse((response) => response.url().includes("/api/v1/auth/login") && response.request().method() === "POST");
  await page.locator(".login-card form button").click();
  expect((await loginResponse).status()).toBe(200);
  await expect(page).not.toHaveURL(/\/login$/);

  const analysisResponse = page.waitForResponse((response) => response.url().includes("/api/v1/analysis/status"));
  await page.goto("/analysis");
  expect((await analysisResponse).status()).toBe(200);
  await expect(page.getByRole("heading", { name: "종합 분석 관제" })).toBeVisible();
  await expect(page.locator(".ai-provider-row")).toContainText("RULE");

  const submittedAt = Date.now();
  await page.locator(".ai-form button").click();
  await expect.poll(async () => page.evaluate(async (since) => {
    const response = await fetch("/api/v1/ai/jobs?limit=20", { credentials: "include" });
    if (!response.ok) return `HTTP_${response.status}`;
    const payload = await response.json() as { items: Array<{ analysis_type: string; status: string; created_at: string; provider: string; result: unknown }> };
    const job = payload.items.find((item) => item.analysis_type === "ANOMALY_ANALYSIS" && Date.parse(item.created_at) >= since);
    return job ? `${job.provider}:${job.status}:${Boolean(job.result)}` : "PENDING";
  }, submittedAt), { timeout: 15_000, intervals: [200, 500, 1000] }).toBe("RULE:SUCCEEDED:true");
  await expect(page.locator(".ai-job-list").first()).toContainText("SUCCEEDED");
  mkdirSync("../artifacts/verification/phase7/screenshots", { recursive: true });
  const viewports = test.info().project.name === "desktop"
    ? [{ width: 1920, height: 1080 }, { width: 1440, height: 900 }]
    : [{ width: 390, height: 844 }, { width: 360, height: 800 }];
  for (const viewport of viewports) {
    await page.setViewportSize(viewport);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({
      path: `../artifacts/verification/phase7/screenshots/ai-overview-live-${viewport.width}x${viewport.height}.png`,
      animations: "disabled",
      mask: [page.locator(".user-chip span:nth-child(2)")],
    });
  }
  await page.getByRole("button", { name: "테마 전환" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.screenshot({
    path: `../artifacts/verification/phase7/screenshots/ai-overview-live-${test.info().project.name}-dark.png`,
    animations: "disabled",
    mask: [page.locator(".user-chip span:nth-child(2)")],
  });

  await page.goto("/office");
  await expect(page.getByTestId("office-ai-analyst")).toBeVisible();
  await expect(page.getByTestId("office-ai-state")).toHaveText("SUCCESS");

  const browser = page.context().browser();
  if (browser) {
    const anonymous = await browser.newContext();
    const response = await anonymous.request.get("http://127.0.0.1:5173/api/v1/ai/provider");
    expect(response.status()).toBe(401);
    await anonymous.close();
  }
  const originRejected = await page.context().request.put("http://127.0.0.1:8094/api/v1/ai/provider", {
    headers: { Origin: "https://attacker.invalid", "Content-Type": "application/json" },
    data: { provider: "RULE" },
  });
  expect(originRejected.status()).toBe(403);
});


test("Preferences distinguish configured components from verified security boundaries", async ({ page }) => {
  await page.route("**/api/v1/auth/me", (route) => route.fulfill({ status: 200, json: { username: "phase8-fixture" } }));
  await page.route("**/api/v1/notifications?**", (route) => route.fulfill({ json: { items: [], total: 0, unread_count: 0, limit: 1, offset: 0 } }));
  await page.route("**/api/v1/automation/backup", (route) => route.fulfill({ json: {
    configured: true, status: "SUCCEEDED", started_at_utc: "2026-12-30T00:00:00Z", finished_at_utc: "2026-12-30T00:01:00Z",
    backup_size_bytes: 4096, age_seconds: 60, history: [{ status: "SUCCEEDED", started_at_utc: "2026-12-30T00:00:00Z", finished_at_utc: "2026-12-30T00:01:00Z", backup_size_bytes: 4096 }],
    restore_verification: { status: "SUCCEEDED", started_at_utc: "2026-12-29T23:00:00Z", finished_at_utc: "2026-12-29T23:05:00Z", backup_size_bytes: 4096 },
  } }));
  await page.route("**/api/v1/automation/report", (route) => route.fulfill({ json: {
    configured: true, status: "SUCCEEDED", started_at_utc: "2027-01-01T00:00:00Z", finished_at_utc: "2027-01-01T00:01:00Z", age_seconds: 60, report_size_bytes: 8192,
    history: [
      { status: "SUCCEEDED", started_at_utc: "2027-01-01T00:00:00Z", finished_at_utc: "2027-01-01T00:01:00Z", report_size_bytes: 8192 },
      { status: "FAILED", started_at_utc: "2026-12-31T00:00:00Z", finished_at_utc: "2026-12-31T00:01:00Z", report_size_bytes: null },
    ],
  } }));
  await page.route("**/api/v1/automation/workers/history?hours=**", (route) => {
    const week = new URL(route.request().url()).searchParams.get("hours") === "168";
    return route.fulfill({ json: {
    from_utc: week ? "2026-12-23T00:00:00Z" : "2026-12-29T00:00:00Z", to_utc: "2026-12-30T00:00:00Z", sample_interval_seconds: 300, truncated: false,
    items: [{ worker_name: "service_monitor", status: "RUNNING", sampled_at_utc: "2026-12-30T00:00:00Z", heartbeat_at_utc: "2026-12-30T00:00:00Z" }],
  } });
  });
  await page.route("**/api/v1/automation/workers/trend?days=30", (route) => route.fulfill({ json: {
    from_utc: "2026-11-30T00:00:00Z", to_utc: "2026-12-30T00:00:00Z", sample_interval_seconds: 300,
    bucket_interval_seconds: 54000, source_sample_count: 12000, truncated: false,
    items: [{ worker_name: "service_monitor", status: "RUNNING", sampled_at_utc: "2026-12-29T20:00:00Z", heartbeat_at_utc: "2026-12-29T20:00:00Z" }],
  } }));
  await page.route("**/api/v1/system/status", (route) => route.fulfill({ json: {
    version: "0.3.0", environment: "fixture", started_at_utc: "2026-12-29T00:00:00Z", uptime_seconds: 30,
    collector_state: "RUNNING", collection_mode: "MOCK", host_agent_status: "STALE", docker_collector_status: "CONFIGURED_UNVERIFIED",
    executor_status: "DISABLED_AUTHORIZATION_REQUIRED", ai_provider_status: "DISABLED", external_notifications_status: "DISABLED",
    background_worker_status: { service_monitor: "RUNNING", alert_engine: "RUNNING", recovery_worker: "NOT_CONFIGURED", statistical_analysis: "RUNNING", ai_analysis: "RUNNING" },
    background_worker_last_heartbeat_at_utc: { service_monitor: "2026-12-30T00:00:15Z", alert_engine: "2026-12-30T00:00:14Z", recovery_worker: null, statistical_analysis: "2026-12-30T00:00:13Z", ai_analysis: "2026-12-30T00:00:12Z" },
  } }));
  await page.goto("/preferences");
  await expect(page.getByRole("heading", { name: "Integration boundaries" })).toBeVisible();
  const statusList = page.locator(".system-list").filter({ hasText: "Host Agent" });
  await expect(statusList).toContainText("STALE");
  await expect(statusList).toContainText("CONFIGURED_UNVERIFIED");
  await expect(statusList).toContainText("DISABLED_AUTHORIZATION_REQUIRED");
  await expect(page.getByRole("heading", { name: "Worker loop state" })).toBeVisible();
  const serviceMonitorRow = page.locator(".system-list").last().locator(":scope > div").filter({ hasText: "\uC11C\uBE44\uC2A4 \uC0C1\uD0DC \uC218\uC9D1\uAE30" });
  await expect(serviceMonitorRow).toContainText("RUNNING");
  await expect(serviceMonitorRow).toContainText("최근 heartbeat");
  await expect(page.getByRole("heading", { name: "예약 백업 상태" })).toBeVisible();
  await expect(page.locator(".backup-automation-status")).toContainText("SUCCEEDED");
  await expect(page.locator(".backup-automation-status")).toContainText("최근 실행 경과");
  await expect(page.locator(".backup-automation-status")).toContainText("1분");
  await expect(page.locator(".backup-automation-status")).toContainText("복원 검증 완료 시각");
  await expect(page.locator(".backup-automation-status")).toContainText("26. 12. 30.");
  await expect(page.getByRole("heading", { name: "\uC815\uAE30 \uC6B4\uC601 \uBCF4\uACE0\uC11C" })).toBeVisible();
  await expect(page.locator(".operations-report-status")).toContainText("SUCCEEDED");
  await expect(page.locator(".operations-report-status")).toContainText("8.0 KB");
  await expect(page.locator(".operations-report-status .history-list")).toContainText("\uC2E4\uD328");
  await expect(page.getByRole("heading", { name: "최근 24시간 Worker 상태 이력" })).toBeVisible();
  await expect(page.locator(".worker-history-row").filter({ hasText: "1개 표본" }).getByText("\uC11C\uBE44\uC2A4 \uC0C1\uD0DC \uC218\uC9D1\uAE30")).toBeVisible();
  const workerTimeline = page.getByRole("img", { name: /\uC11C\uBE44\uC2A4 \uC0C1\uD0DC \uC218\uC9D1\uAE30 \uCD5C\uADFC 24\uC2DC\uAC04 \uC0C1\uD0DC/ });
  await expect(workerTimeline.locator(".worker-history-segment")).toHaveCount(48);
  await expect(workerTimeline.locator(".status-running")).toHaveCount(1);
  await expect(workerTimeline.locator(".status-missing")).toHaveCount(47);
  const range = page.getByRole("combobox", { name: "Worker 이력 조회 범위" });
  await range.selectOption("168");
  await expect(page.getByRole("heading", { name: "최근 7일 Worker 상태 이력" })).toBeVisible();
  await expect(page.getByRole("img", { name: /\uC11C\uBE44\uC2A4 \uC0C1\uD0DC \uC218\uC9D1\uAE30 \uCD5C\uADFC 7\uC77C \uC0C1\uD0DC/ })).toHaveCount(1);
  await range.selectOption("720");
  await expect(page.getByRole("heading", { name: "최근 30일 Worker 상태 이력" })).toBeVisible();
  const monthlyTimeline = page.getByRole("img", { name: /\uC11C\uBE44\uC2A4 \uC0C1\uD0DC \uC218\uC9D1\uAE30 \uCD5C\uADFC 30\uC77C \uC0C1\uD0DC. 15\uC2DC\uAC04/ });
  await expect(monthlyTimeline.locator(".worker-history-segment")).toHaveCount(48);
  if (test.info().project.name === "mobile") {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
});

test("dashboard layout preferences persist locally and fullscreen has a graceful fallback", async ({ page }) => {
  await signedIn(page);
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: "환경 설정" }).click();
  await expect(page.getByRole("heading", { name: "위젯 배치" })).toBeVisible();
  await page.getByRole("checkbox", { name: "최근 이벤트" }).uncheck();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("homepilot-dashboard-widgets"))).not.toContain('"events"');
  if (test.info().project.name === "mobile") await page.getByRole("button", { name: "메뉴 열기" }).click();
  await page.getByRole("link", { name: "개요" }).click();
  await expect(page.locator('.lower-grid [data-visible="false"]')).toHaveCount(1);
  await page.getByRole("button", { name: "전체 화면" }).click();
  await expect.poll(() => page.evaluate(() => Boolean(document.fullscreenElement) || document.querySelector(".app-shell")?.classList.contains("focus-mode"))).toBe(true);
  if (await page.evaluate(() => Boolean(document.fullscreenElement))) await page.evaluate(() => document.exitFullscreen());
});

test("fullscreen fallback enters and exits focus mode when the browser API is unavailable", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(Element.prototype, "requestFullscreen", { configurable: true, value: undefined });
  });
  await signedIn(page);
  const fullscreenButton = page.locator(".top-actions button").first();
  await expect(fullscreenButton).toBeVisible();
  await fullscreenButton.click();
  await expect(page.locator(".app-shell")).toHaveClass(/focus-mode/);
  await fullscreenButton.click();
  await expect(page.locator(".app-shell")).not.toHaveClass(/focus-mode/);
});
