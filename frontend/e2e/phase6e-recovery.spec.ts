import { expect, test, type Page } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { join, resolve } from "node:path";

const apiBase = process.env.HOMEPILOT_PHASE6_API_URL ?? "http://127.0.0.1:8094";
const username = process.env.HOMEPILOT_PHASE6_E2E_USERNAME!;
const password = process.env.HOMEPILOT_PHASE6_E2E_PASSWORD!;
const fixturePort = Number(process.env.HOMEPILOT_PHASE6_FIXTURE_PORT);
const fixtureToken = process.env.HOMEPILOT_PHASE6_FIXTURE_TOKEN!;
const scenario = process.env.HOMEPILOT_PHASE6_SCENARIO!;
const evidence = process.env.HOMEPILOT_PHASE6_EVIDENCE_DIR
  ? resolve(process.env.HOMEPILOT_PHASE6_EVIDENCE_DIR)
  : join(process.cwd(), "..", "artifacts", "verification", "phase6", "screenshots");

async function api<T>(page: Page, path: string, method = "GET", body?: unknown, headers: Record<string, string> = {}): Promise<T> {
  const result = await page.evaluate(async ({ path, method, body, headers }) => {
    const response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: { ...(body === undefined ? {} : { "Content-Type": "application/json" }), ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    return { status: response.status, value: response.status === 204 ? null : await response.json() };
  }, { path, method, body, headers });
  expect(result.status, `${method} ${path} failed: HTTP ${result.status}`).toBeLessThan(300);
  return result.value as T;
}

async function setFixture(
  healthy: boolean,
  recover: boolean,
  taskState?: "IDLE" | "RUNNING" | "SUCCESS",
  taskStates?: Record<string, "IDLE" | "RUNNING" | "SUCCESS">,
  staleServiceIds?: string[],
) {
  const response = await fetch(`http://127.0.0.1:${fixturePort}/__test_control`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Test-Control": fixtureToken },
    body: JSON.stringify({
      healthy,
      recover,
      ...(taskState ? { task_state: taskState } : {}),
      ...(taskStates ? { task_states: taskStates } : {}),
      ...(staleServiceIds ? { stale_service_ids: staleServiceIds } : {}),
    }),
  });
  expect(response.status, "fixture test control failed").toBe(204);
}

async function waitFor<T>(page: Page, get: () => Promise<T>, ready: (value: T) => boolean, label: string, timeout = 30_000): Promise<T> {
  const deadline = Date.now() + timeout;
  let last: T;
  do {
    last = await get();
    if (ready(last)) return last;
    await page.waitForTimeout(250);
  } while (Date.now() < deadline);
  throw new Error(`${label}: condition not met within ${timeout}ms; last=${JSON.stringify(last)}`);
}

test(`실제 ${scenario} 복구 시나리오`, async ({ page }) => {
  test.skip(scenario === "office", "office observation flow uses its dedicated integration case");
  test.setTimeout(scenario === "circuit" ? 180_000 : 60_000);
  const loginResponsePromise = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/auth/login") && response.request().method() === "POST",
  );
  await page.goto("/login");
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(password);
  await page.getByRole("button", { name: /안전하게 로그인/ }).click();
  const loginResponse = await loginResponsePromise;
  expect(loginResponse.status(), "login API stage").toBe(200);
  await expect(page).toHaveURL("/");
  expect((await page.request.get(`${apiBase}/api/v1/auth/me`)).status(), "protected page auth stage").toBe(200);

  await setFixture(true, scenario !== "circuit");
  const service = await api<{ id: string }>(page, "/api/v1/services", "POST", {
    id: "phase6-fixture", name: `Phase 6 ${scenario} fixture`, service_type: "APPLICATION",
    adapter_type: "HTTP", target_url: `http://127.0.0.1:${fixturePort}/health`,
    check_interval_seconds: 5, timeout_seconds: 1, failure_threshold: 1, recovery_threshold: 1, enabled: true,
  });
  const rules = await api<Array<{ id: string }>>(page, "/api/v1/alert-rules");
  const rule = rules.find((item) => item.id && item);
  expect(rule, "service registration creates actual health rule").toBeTruthy();
  await api(page, `/api/v1/alert-rules/${rule!.id}`, "PUT", {
    name: `Phase 6 ${scenario} health`, rule_type: "SERVICE_HEALTH", target_type: "SERVICE",
    target_id: service.id, enabled: true, consecutive_failures: 1, recovery_successes: 1,
    cooldown_seconds: 0, channel_ids: [],
  });
  await api(page, "/api/v1/auth/reauth", "POST", { password });
  await api(page, `/api/v1/recovery/policies/${service.id}`, "PUT", {
    enabled: true, allowed_actions: ["RESTART"], allowed_incident_types: ["SERVICE_HEALTH"],
    minimum_consecutive_failures: 1, minimum_incident_seconds: 0,
    maximum_attempts: scenario === "circuit" ? 2 : 1,
    cooldown_seconds: 60, execution_timeout_seconds: 2, verification_timeout_seconds: 5,
    hourly_limit: 10, daily_limit: 20, approval_required: scenario === "manual",
    automatic_dependencies_verified: true,
  });

  await setFixture(false, scenario !== "circuit");
  const incidentList = await waitFor(page, () => api<{ items: Array<{ id: string; status: string }> }>(page, "/api/v1/incidents?limit=20"), (value) => value.items.some((item) => item.status === "OPEN"), "incident creation");
  const incident = incidentList.items.find((item) => item.status === "OPEN")!;
  await page.goto("/recovery");
  await expect(page.locator(".page-title h1")).toBeVisible();

  if (scenario === "manual") {
    await api(page, "/api/v1/recovery/dry-run", "POST", { service_id: service.id, action: "RESTART", mode: "DRY_RUN", incident_id: incident.id });
    await api(page, "/api/v1/auth/reauth", "POST", { password });
    const action = await api<{ id: string }>(page, "/api/v1/recovery/actions", "POST", {
      service_id: service.id, action: "RESTART", mode: "MANUAL_APPROVAL", incident_id: incident.id,
    }, { "Idempotency-Key": `phase6e-manual-${crypto.randomUUID()}` });
    await api(page, `/api/v1/recovery/actions/${action.id}/approve`, "POST");
    await api(page, "/api/v1/auth/reauth", "POST", { password });
    await api(page, `/api/v1/recovery/actions/${action.id}/execute`, "POST");
    const final = await waitFor(page, () => api<{ status: string; verification_state: string | null }>(page, `/api/v1/recovery/actions/${action.id}`), (value) => value.status === "SUCCEEDED", "manual Worker verification");
    expect(final.verification_state).toBe("SUCCEEDED");
    await waitFor(page, () => api<{ items: Array<{ id: string; status: string }> }>(page, "/api/v1/incidents?limit=20"), (value) => value.items.some((item) => item.id === incident.id && item.status === "RESOLVED"), "manual incident recovery");
    await setFixture(true, true, "IDLE");
    const recoveredCharacter = await waitFor(
      page,
      () => api<Array<{ service_id: string; state: string; recovery_status: string | null }>>(page, "/api/v1/characters/states"),
      (items) => items.some((item) => item.service_id === service.id && item.state === "IDLE" && item.recovery_status === "SUCCEEDED"),
      "idle service with successful recovery projection",
    );
    expect(recoveredCharacter.find((item) => item.service_id === service.id)?.recovery_status).toBe("SUCCEEDED");
    await page.goto("/office");
    const officeCanvas = page.getByTestId("office-canvas");
    await expect(officeCanvas).toHaveAttribute("data-ready", "true", { timeout: 15_000 });
    await expect(officeCanvas).toHaveAttribute("data-recovery-visual-count", "1");
    await expect(page.locator(".office-facts")).toContainText("복구 검증 성공");
    await page.waitForTimeout(3_200);
    await expect(officeCanvas).toHaveAttribute("data-meeting-visitors", "0");
    await expect(officeCanvas).toHaveAttribute("data-lounge-visitors", "0");
    await page.reload();
    await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15_000 });
    await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-recovery-visual-count", "1");
  } else if (scenario === "automatic") {
    await waitFor(page, () => api<{ items: Array<{ id: string; status: string; verification_state: string | null; execution_mode: string }> }>(page, "/api/v1/recovery/actions?limit=20"), (value) => value.items.some((item) => item.execution_mode === "AUTOMATIC" && item.status === "SUCCEEDED" && item.verification_state === "SUCCEEDED"), "automatic Worker recovery");
    await page.reload();
  } else {
    await waitFor(page, () => api<{ items: Array<{ id: string; status: string }> }>(page, "/api/v1/recovery/actions?limit=20"), (value) => value.items.some((item) => item.status === "FAILED"), "first expected fixture failure");
    await waitFor(page, () => api<{ items: Array<{ circuit_open: boolean }> }>(page, "/api/v1/recovery/policies"), (value) => value.items.some((item) => item.circuit_open), "circuit breaker opening", 150_000);
    const policy = (await api<{ items: Array<{ service_id: string; circuit_open: boolean }> }>(page, "/api/v1/recovery/policies")).items.find((item) => item.service_id === service.id)!;
    expect(policy.circuit_open).toBeTruthy();
    await page.reload();
    await expect(page.getByRole("button", { name: /Breaker 수동 해제/ })).toBeVisible();
    let promptNumber = 0;
    page.on("dialog", async (dialog) => {
      promptNumber += 1;
      await dialog.accept(promptNumber === 1 ? "격리 테스트에서 반복 실행 실패 후 수동 해제 검증" : password);
    });
    const resetResponsePromise = page.waitForResponse((response) =>
      response.url().endsWith(`/api/v1/recovery/policies/${policy.service_id}/circuit-breaker/reset`) && response.request().method() === "POST",
    );
    await page.getByRole("button", { name: /Breaker 수동 해제/ }).click();
    const resetResponse = await resetResponsePromise;
    expect(resetResponse.status(), "circuit reset API from UI").toBe(200);
    const resetPolicy = await resetResponse.json() as { circuit_open: boolean; maximum_attempts: number };
    expect(resetPolicy.circuit_open, "reset response closes breaker").toBe(false);
    expect(resetPolicy.maximum_attempts, "reset preserves attempt limit").toBe(2);
    const audit = await api<{ items: Array<{ action_type: string }> }>(page, "/api/v1/recovery/audit?limit=50");
    expect(audit.items.some((row) => row.action_type === "RECOVERY_CIRCUIT_RESET"), "circuit reset audit").toBeTruthy();
  }

  await page.setViewportSize({ width: 1440, height: 900 });
  await mkdir(evidence, { recursive: true });
  await page.screenshot({ path: join(evidence, `phase6e-${scenario}-desktop.png`), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await page.setViewportSize({ width: 390, height: 844 });
  if (await page.locator(".sidebar").evaluate((element) => element.classList.contains("open"))) {
    await page.getByRole("button", { name: "메뉴 닫기" }).click();
  }
  await expect.poll(() => page.locator(".sidebar").evaluate((element) => element.getBoundingClientRect().right)).toBeLessThanOrEqual(0);
  const mobileLayout = await page.evaluate(() => ({
    viewport: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
    mainMarginLeft: getComputedStyle(document.querySelector(".main-wrap")!).marginLeft,
    sidebarRight: document.querySelector(".sidebar")!.getBoundingClientRect().right,
  }));
  expect(mobileLayout.viewport, "mobile viewport applied").toBe(390);
  expect(mobileLayout.mainMarginLeft, "mobile content must use full width").toBe("0px");
  expect(mobileLayout.sidebarRight, "closed mobile sidebar must leave the viewport").toBeLessThanOrEqual(0);
  expect(mobileLayout.documentWidth, "mobile page must not overflow horizontally").toBeLessThanOrEqual(390);
  await page.screenshot({ path: join(evidence, `phase6e-${scenario}-mobile.png`), style: ".user-chip { visibility: hidden !important; }" });
});

test("실제 수집기·SQLite·CharacterState API가 가상 사무실 이동에 반영된다", async ({ page }) => {
  test.skip(scenario !== "office", "runs only in the isolated office integration scenario");
  test.setTimeout(150_000);
  const loginResponsePromise = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/auth/login") && response.request().method() === "POST",
  );
  await page.goto("/login");
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(password);
  await page.locator(".login-card form button").click();
  const loginResponse = await loginResponsePromise;
  expect(loginResponse.status(), "isolated admin login").toBe(200);
  await expect(page).toHaveURL("/");
  expect((await page.request.get(`${apiBase}/api/v1/auth/me`)).status(), "protected route session").toBe(200);

  await setFixture(true, true, "IDLE");
  const service = await api<{ id: string }>(page, "/api/v1/services", "POST", {
    id: "phase8-office-fixture", name: "격리 Office 상태 fixture", service_type: "APPLICATION",
    adapter_type: "HTTP", target_url: `http://127.0.0.1:${fixturePort}/health`,
    check_interval_seconds: 5, timeout_seconds: 1, failure_threshold: 1, recovery_threshold: 1, enabled: true,
  });
  const idleService = await api<{ id: string }>(page, "/api/v1/services", "POST", {
    id: "phase8-office-idle-fixture", name: "격리 Office 대기 fixture", service_type: "APPLICATION",
    adapter_type: "HTTP", target_url: `http://127.0.0.1:${fixturePort}/health`,
    check_interval_seconds: 5, timeout_seconds: 1, failure_threshold: 1, recovery_threshold: 1, enabled: true,
  });
  const characterStates = () => api<Array<{ service_id: string; state: string }>>(page, "/api/v1/characters/states");
  const stateFor = (items: Array<{ service_id: string; state: string }>, id: string) => items.find((item) => item.service_id === id)?.state;
  const initial = await waitFor(page, characterStates, (items) => stateFor(items, service.id) === "IDLE" && stateFor(items, idleService.id) === "IDLE", "SQLite-backed independent idle observations");
  await page.goto("/office");
  await expect(page.getByTestId("office-canvas")).toBeVisible();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15_000 });
  const originalOfficeOrder = await waitFor(
    page,
    () => page.evaluate(() => {
      const order = JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state?.order;
      return Array.isArray(order) ? order as string[] : [];
    }),
    (ids) => ids.includes(service.id) && ids.includes(idleService.id),
    "persisted order for initially observed services",
  );
  expect(originalOfficeOrder).toHaveLength(2);
  await page.getByRole("button", { name: /격리 Office 상태 fixture/ }).click();

  await setFixture(true, true, "RUNNING");
  const running = await waitFor(page, characterStates, (items) => stateFor(items, service.id) === "WORKING" && stateFor(items, idleService.id) === "IDLE", "collector persisted independent running/idle observations");
  await expect(page.getByTestId("office-character-state")).toContainText("작업 중", { timeout: 20_000 });
  await page.getByTestId("office-canvas").scrollIntoViewIfNeeded();
  await expect.poll(async () => Number(await page.getByTestId("office-canvas").getAttribute("data-working-main-frame-count") ?? 0), {
    message: "SQLite-backed WORKING observation must render a working character frame",
    timeout: 10_000,
  }).toBeGreaterThan(0);
  await page.getByRole("button", { name: /격리 Office 대기 fixture/ }).click();
  await expect(page.getByTestId("office-character-state")).toContainText("휴식 중");
  await page.getByRole("button", { name: /격리 Office 상태 fixture/ }).click();
  await expect(page.getByTestId("office-character-state")).toContainText("작업 중");
  await mkdir(evidence, { recursive: true });
  await page.screenshot({ path: join(evidence, "phase8-live-office-working.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });

  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await expect(page.getByTestId("office-character-state")).toContainText("작업 중");
  await setFixture(true, true, "SUCCESS");
  const success = await waitFor(page, characterStates, (items) => stateFor(items, service.id) === "SUCCESS" && stateFor(items, idleService.id) === "IDLE", "collector persisted independent success/idle observations");
  await expect(page.getByTestId("office-character-state")).toContainText("작업 완료", { timeout: 20_000 });
  await page.screenshot({ path: join(evidence, "phase8-live-office-success-mobile.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });

  const periodEnd = new Date();
  const periodStart = new Date(periodEnd.getTime() - 60 * 60 * 1000);
  const queuedAnalysis = await api<{ job: { id: string; provider: string; status: string } }>(page, "/api/v1/ai/jobs", "POST", {
    analysis_type: "ANOMALY_ANALYSIS",
    target_key: service.id,
    period_start: periodStart.toISOString(),
    period_end: periodEnd.toISOString(),
    provider: "MOCK",
  });
  expect(queuedAnalysis.job.provider).toBe("MOCK");
  const completedAnalysis = await waitFor(page, () => api<{ id: string; provider: string; status: string; result: { summary: string } | null }>(page, `/api/v1/ai/jobs/${queuedAnalysis.job.id}`), (job) => job.status === "SUCCEEDED" && job.result !== null, "isolated Mock AI analysis", 30_000);
  expect(completedAnalysis.provider).toBe("MOCK");
  await page.goto("/analysis");
  await expect(page.getByRole("heading", { name: "종합 분석 관제" })).toBeVisible();
  await expect(page.locator(".ai-job-list").first()).toContainText("MOCK");
  await expect(page.locator(".ai-job-list").first()).toContainText("SUCCEEDED");

  await page.goto("/services");
  await page.getByRole("button", { name: "서비스 등록" }).click();
  const serviceDialog = page.getByRole("dialog", { name: "서비스 등록" });
  await serviceDialog.getByLabel("표시 이름").fill("추가 관측 fixture");
  await serviceDialog.getByLabel("고유 ID").fill("phase8-office-added-fixture");
  await serviceDialog.getByLabel("Health URL").fill(`http://127.0.0.1:${fixturePort}/health`);
  const serviceCreateResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/services") && response.request().method() === "POST",
  );
  await serviceDialog.getByRole("button", { name: "등록" }).click();
  const serviceCreateResult = await serviceCreateResponse;
  expect(serviceCreateResult.status(), "service creation through the real admin form").toBe(201);
  const addedService = await serviceCreateResult.json() as { id: string };
  expect(addedService.id).toBe("phase8-office-added-fixture");
  await expect(serviceDialog).toBeHidden();
  await waitFor(page, () => api<{ items: Array<{ id: string }> }>(page, "/api/v1/services"), (result) => result.items.some((item) => item.id === addedService.id), "second service registry persistence");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/office");
  await expect(page.getByLabel("가상 사무실 요약")).toContainText("3 등록 서비스");
  const canvas = page.getByTestId("office-canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true", { timeout: 15_000 });
  const expandedOfficeOrder = await waitFor(
    page,
    () => page.evaluate(() => {
      const order = JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state?.order;
      return Array.isArray(order) ? order as string[] : [];
    }),
    (ids) => ids.length === originalOfficeOrder.length + 1 && ids.at(-1) === addedService.id,
    "newly registered service appended to stable office order",
  );
  expect(expandedOfficeOrder.slice(0, originalOfficeOrder.length)).toEqual(originalOfficeOrder);
  await expect(canvas).toHaveAttribute("aria-label", /등록된 서비스 3개/);
  await expect(canvas).toHaveAttribute("data-appearance-count", "3");
  await page.getByRole("button", { name: /격리 Office 상태 fixture/ }).click();
  await expect(page.getByTestId("office-character-state")).toContainText("작업 완료");
  await expect(page.getByRole("button", { name: /격리 Office 상태 fixture/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /격리 Office 대기 fixture/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /추가 관측 fixture/ })).toBeVisible();

  await page.goto(`/services/${encodeURIComponent(addedService.id)}`);
  const dependencyPanel = page.locator(".service-dependency-panel");
  await expect(dependencyPanel).toBeVisible();
  const requiredServiceOption = dependencyPanel
    .locator(".service-dependency-options label")
    .filter({ hasText: service.id });
  await requiredServiceOption.locator("input").check();
  const dependencySave = page.waitForResponse((response) =>
    response.url().endsWith(`/api/v1/services/${addedService.id}/dependencies`)
      && response.request().method() === "PUT",
  );
  await dependencyPanel.locator("button").click();
  const dependencySaveResponse = await dependencySave;
  expect(dependencySaveResponse.status(), "service dependency editor saves through the real API").toBe(200);
  const savedDependencyGraph = await dependencySaveResponse.json() as {
    requires: Array<{ id: string; quality: string }>;
    dependencies_ready: boolean;
    blockers: Array<{ id: string; reason: string }>;
  };
  expect(savedDependencyGraph.requires.map((item) => item.id)).toContain(service.id);
  expect(savedDependencyGraph.requires.find((item) => item.id === service.id)?.quality).toBe("TEST_FIXTURE");
  expect(savedDependencyGraph.dependencies_ready).toBe(false);
  expect(savedDependencyGraph.blockers).toContainEqual({ id: service.id, reason: "untrusted_quality" });
  await page.reload();
  await expect(dependencyPanel.locator(".dependency-node")).toContainText("격리 Office 상태 fixture");
  const persistedDependencies = await api<{ requires: Array<{ id: string; quality: string }> }>(
    page,
    `/api/v1/services/${addedService.id}/dependencies`,
  );
  expect(persistedDependencies.requires.map((item) => item.id)).toContain(service.id);

  await page.goto("/office");
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true");
  await setFixture(true, true, undefined, {
    [service.id]: "SUCCESS",
    [idleService.id]: "RUNNING",
  });
  const simultaneousStates = await waitFor(
    page,
    characterStates,
    (items) => stateFor(items, service.id) === "SUCCESS"
      && stateFor(items, idleService.id) === "WORKING"
      && stateFor(items, addedService.id) === "UNKNOWN",
    "independent API-backed multi-service character states",
  );
  await page.reload();
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-ready", "true", { timeout: 15_000 });
  const reloadedOfficeOrder = await page.evaluate(() => {
    const order = JSON.parse(localStorage.getItem("homepilot.office.preferences.v1") ?? "{}").state?.order;
    return Array.isArray(order) ? order as string[] : [];
  });
  expect(reloadedOfficeOrder, "registered service order survives a browser reload").toEqual(expandedOfficeOrder);
  await expect(page.getByRole("button", { name: /격리 Office 상태 fixture/ })).toContainText("최근 작업 완료");
  await expect(page.getByRole("button", { name: /격리 Office 대기 fixture/ })).toContainText("확인된 작업 중");
  await expect(page.getByRole("button", { name: /추가 관측 fixture/ })).toContainText("상태 확인 중");
  await page.screenshot({ path: join(evidence, "phase8-live-office-multi-service-states-desktop.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await page.screenshot({ path: join(evidence, "phase8-live-office-three-services-desktop.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await expect(page.getByRole("button", { name: /격리 Office 상태 fixture/ })).toContainText("최근 작업 완료");
  await expect(page.getByRole("button", { name: /격리 Office 대기 fixture/ })).toContainText("확인된 작업 중");
  await expect(page.getByRole("button", { name: /추가 관측 fixture/ })).toContainText("상태 확인 중");
  await page.screenshot({ path: join(evidence, "phase8-live-office-multi-service-states-mobile.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await page.screenshot({ path: join(evidence, "phase8-live-office-three-services-mobile.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await setFixture(true, true, undefined, undefined, [service.id]);
  const staleService = await waitFor(
    page,
    () => api<{ health_state: string }>(page, `/api/v1/services/${service.id}`),
    (item) => item.health_state === "STALE",
    "actual service observation freshness projection to STALE",
    80_000,
  );
  const staleEvents = await waitFor(
    page,
    () => api<{ items: Array<{ event_type: string; new_state: string }> }>(page, `/api/v1/events?service_id=${service.id}&limit=50`),
    (result) => result.items.some((event) => event.event_type === "DATA_STALE" && event.new_state === "STALE"),
    "service monitor DATA_STALE event",
    15_000,
  );
  expect(staleEvents.items.some((event) => event.event_type === "SERVICE_RECOVERED" && event.new_state === "HEALTHY"), "STALE data must not count as recovery").toBe(false);
  const staleCharacter = await api<Array<{ service_id: string; state: string; reason: string }>>(page, "/api/v1/characters/states");
  expect(stateFor(staleCharacter, service.id), "character activity stays unknown while health observation is stale").toBe("UNKNOWN");
  expect(stateFor(staleCharacter, addedService.id), "service with no persisted observation stays UNKNOWN").toBe("UNKNOWN");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/office");
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-stale-count", "1", { timeout: 15_000 });
  await page.getByTestId("office-service-phase8-office-fixture").click();
  await expect(page.locator("[data-health-state=STALE]")).toHaveAttribute("data-health-state", "STALE");
  await expect(page.locator(".office-facts")).toContainText("STALE");
  await expect(page.locator(".office-recent").first()).toContainText("관측 데이터 오래됨");
  await page.screenshot({ path: join(evidence, "phase8-live-office-stale-desktop.png"), fullPage: true, style: ".user-chip { visibility: hidden !important; }" });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await expect.poll(() => page.locator(".sidebar").evaluate((sidebar) => sidebar.getBoundingClientRect().right)).toBeLessThanOrEqual(0);
  await expect(page.getByTestId("office-canvas")).toHaveAttribute("data-stale-count", "1");
  await expect(page.locator(".office-facts")).toContainText("STALE");
  await page.locator(".office-facts").scrollIntoViewIfNeeded();
  await page.locator(".office-facts").screenshot({ path: join(evidence, "phase8-live-office-stale-mobile.png"), style: ".user-chip { visibility: hidden !important; }" });
  await page.locator(".office-facts").scrollIntoViewIfNeeded();
  await writeFile(join(evidence, "phase8-office-stale-flow.json"), `${JSON.stringify({ scenario: "office", source: "LOOPBACK_TEST_FIXTURE", backend: "FastAPI + isolated SQLite service monitor", service_id: service.id, service_health_state: staleService.health_state, character_activity_state: stateFor(staleCharacter, service.id), unknown_service_activity_state: stateFor(staleCharacter, addedService.id), data_stale_event: staleEvents.items.some((event) => event.event_type === "DATA_STALE" && event.new_state === "STALE"), healthy_recovery_event: staleEvents.items.some((event) => event.event_type === "SERVICE_RECOVERED" && event.new_state === "HEALTHY"), fixture_collection_paused: true, browser_screenshots: ["phase8-live-office-stale-desktop.png", "phase8-live-office-stale-mobile.png"], external_services: false }, null, 2)}\n`, "utf8");
  await writeFile(join(evidence, "phase8-office-state-flow.json"), `${JSON.stringify({ scenario: "office", source: "LOOPBACK_TEST_FIXTURE", backend: "FastAPI + isolated SQLite service monitor", service_states: [initial, running, success].map((items) => ({ primary: stateFor(items, service.id), independent_idle: stateFor(items, idleService.id) })), simultaneous_service_states: { primary: stateFor(simultaneousStates, service.id), secondary: stateFor(simultaneousStates, idleService.id), added: stateFor(simultaneousStates, addedService.id), source: "SQLite-backed live API observations" }, browser_ui: [{ state: "WORKING", viewport: "desktop" }, { state: "IDLE", service_id: idleService.id, viewport: "desktop" }, { state: "SUCCESS", viewport: "390x844" }, { state: "MOCK_AI_SUCCEEDED", provider: completedAnalysis.provider, viewport: "desktop" }, { state: "SERVICE_ADDED_AND_AUTO_PLACED", service_id: addedService.id, service_count: 3, distinct_appearances: 3, viewport: "desktop" }, { state: "SIMULTANEOUS_SUCCESS_WORKING_UNKNOWN", viewport: "desktop+mobile" }, { state: "STALE_SEPARATE_FROM_UNKNOWN", viewport: "desktop+mobile" }], mobile_document_width: 390, external_services: false, ai_external_call: false }, null, 2)}\n`, "utf8");
});
