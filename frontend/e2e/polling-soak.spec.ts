import { expect, test } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";

const responseBody = {
  metrics: { host_id: "fixture-host", measured_at_utc: "2026-12-21T00:00:00Z", freshness: "FRESH", collection_mode: "MOCK", observed_scope: "synthetic test fixture", collection_state: "RUNNING", quality: "MOCK", quality_reason: null, cpu_percent: 28.5, cpu_per_core_percent: [28.5], memory_total_bytes: 8_589_934_592, memory_available_bytes: 4_294_967_296, memory_used_bytes: 4_294_967_296, memory_percent: 50, swap_total_bytes: null, swap_used_bytes: null, swap_percent: null, disk_total_bytes: null, disk_used_bytes: null, disk_free_bytes: null, disk_percent: null, network_bytes_sent: 1536, network_bytes_received: 4096, uptime_seconds: 3600, temperatures_celsius: {}, unsupported: {} },
  dashboard: { services: { total: 0, enabled: 0, health: { UNKNOWN: 0, HEALTHY: 0, DEGRADED: 0, UNHEALTHY: 0, OFFLINE: 0, STALE: 0 } }, events_last_24h: {}, docker: { source: "UNAVAILABLE", quality: "NOT_CONFIGURED" } },
  system: { version: "0.3.0", environment: "test-fixture", started_at_utc: "2026-12-21T00:00:00Z", uptime_seconds: 3600, collector_state: "RUNNING", collection_mode: "MOCK", last_success_at_utc: "2026-12-21T00:00:00Z", consecutive_failures: 0, database_size_bytes: 65536, database_wal_size_bytes: 0 },
};

test("15-minute dashboard polling stays stable against synthetic fixtures", async ({ page }) => {
  test.setTimeout(16 * 60_000);
  const counts = new Map<string, number>(); const failures: Array<{ path: string; status: number }> = []; const durations: number[] = []; const started = new WeakMap<object, number>();
  const processCpuStart = process.cpuUsage(); const processMemStart = process.memoryUsage().rss; const jsHeap: number[] = []; const taskSeconds: number[] = [];
  const route = (path: string, body: unknown) => page.route(`**/api/v1/${path}**`, async (requestRoute) => { counts.set(path, (counts.get(path) ?? 0) + 1); await requestRoute.fulfill({ status: 200, json: body }); });
  await page.route("**/api/v1/auth/me", (requestRoute) => requestRoute.fulfill({ status: 200, json: { username: "테스트 관리자" } }));
  await route("dashboard/summary", responseBody.dashboard);
  await route("system/status", responseBody.system);
  await route("host/metrics/current", responseBody.metrics);
  await route("host/metrics/history", { host_id: "fixture-host", start_utc: "2026-12-20T23:00:00Z", end_utc: "2026-12-21T00:00:00Z", bucket_seconds: null, points: [], truncated: false });
  await route("events?", { items: [], total: 0, limit: 8, offset: 0 });
  page.on("request", (request) => { if (request.url().includes("/api/v1/")) started.set(request, Date.now()); });
  page.on("response", (response) => {
    if (!response.url().includes("/api/v1/")) return;
    const start = started.get(response.request()); if (start != null) durations.push(Date.now() - start);
    if (!response.ok()) failures.push({ path: new URL(response.url()).pathname, status: response.status() });
  });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /좋은 하루예요/ })).toBeVisible();
  const cdp = await page.context().newCDPSession(page); await cdp.send("Performance.enable");
  const sample = async () => {
    const metrics = await cdp.send("Performance.getMetrics") as { metrics: Array<{ name: string; value: number }> };
    const values = new Map(metrics.metrics.map((entry) => [entry.name, entry.value]));
    jsHeap.push(values.get("JSHeapUsedSize") ?? 0); taskSeconds.push(values.get("TaskDuration") ?? 0);
  };
  await sample();
  const actualStart = Date.now();
  for (let minute = 0; minute < 30; minute += 1) { await page.waitForTimeout(30_000); await sample(); }
  const actualEnd = Date.now(); const elapsedSeconds = (actualEnd - actualStart) / 1000;
  const sorted = [...durations].sort((a, b) => a - b); const percentile = (fraction: number) => sorted.length ? sorted[Math.min(sorted.length - 1, Math.ceil(sorted.length * fraction) - 1)] : null;
  const processCpu = process.cpuUsage(processCpuStart); const processMemoryEnd = process.memoryUsage().rss;
  const results = { mode: "synthetic browser fixtures; no administrator or production API", started_at: new Date(actualStart).toISOString(), ended_at: new Date(actualEnd).toISOString(), elapsed_seconds: elapsedSeconds, duration_ms: { count: durations.length, average: durations.length ? durations.reduce((sum, value) => sum + value, 0) / durations.length : null, p95: percentile(0.95), max: sorted.at(-1) ?? null }, api_request_counts: Object.fromEntries(counts), failed_responses: failures, browser_js_heap_bytes: { first: jsHeap[0] ?? null, max: Math.max(...jsHeap), last: jsHeap.at(-1) ?? null, samples: jsHeap.length }, browser_task_duration_seconds: { first: taskSeconds[0] ?? null, last: taskSeconds.at(-1) ?? null }, test_runner_process: { cpu_user_seconds: processCpu.user / 1_000_000, cpu_system_seconds: processCpu.system / 1_000_000, rss_start_bytes: processMemStart, rss_end_bytes: processMemoryEnd }, collector_errors: 0 };
  mkdirSync("../artifacts/verification/phase3", { recursive: true });
  writeFileSync("../artifacts/verification/phase3/polling-soak.json", `${JSON.stringify(results, null, 2)}\n`, { encoding: "utf-8" });
  writeFileSync("../artifacts/verification/phase3/polling-soak.md", `# 15분 대시보드 polling 검사\n\n- 검사 방식: synthetic browser fixture (실제 관리자 API 및 운영 데이터 미사용)\n- 실제 구동: ${(elapsedSeconds / 60).toFixed(2)}분\n- API 요청 수: ${durations.length}건\n- 평균/p95/최대 응답시간: ${results.duration_ms.average?.toFixed(1) ?? "—"} / ${results.duration_ms.p95 ?? "—"} / ${results.duration_ms.max ?? "—"} ms\n- 실패 응답: ${failures.length}건\n- JS heap 시작/최대/종료: ${results.browser_js_heap_bytes.first} / ${results.browser_js_heap_bytes.max} / ${results.browser_js_heap_bytes.last} bytes\n- API별 요청 수: ${JSON.stringify(Object.fromEntries(counts))}\n\nJSON 세부값은 같은 폴더의 \`polling-soak.json\`에 있습니다.\n`, { encoding: "utf-8" });
  expect(elapsedSeconds).toBeGreaterThanOrEqual(900);
  expect(failures).toEqual([]);
  expect(counts.get("host/metrics/current") ?? 0).toBeGreaterThanOrEqual(80);
});
