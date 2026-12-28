import { expect, request, test } from "@playwright/test";

test("실제 FastAPI 세션과 recovery 화면은 stale 관측을 차단한다", async ({ page }) => {
  const loginResponse = page.waitForResponse((response) =>
    response.url().endsWith("/api/v1/auth/login") && response.request().method() === "POST",
  );
  await page.goto("/login");
  await page.locator("#username").fill(process.env.HOMEPILOT_PHASE6_E2E_USERNAME!);
  await page.locator("#password").fill(process.env.HOMEPILOT_PHASE6_E2E_PASSWORD!);
  await page.getByRole("button", { name: /안전하게 로그인/ }).click();
  const login = await loginResponse;
  expect(login.ok(), `로그인 API 응답 실패: HTTP ${login.status()}`).toBeTruthy();
  await expect(page).toHaveURL("/");
  const protectedResponse = await page.request.get("http://127.0.0.1:8094/api/v1/auth/me");
  expect(protectedResponse.ok(), "로그인 후 보호된 /auth/me 접근 실패").toBeTruthy();
  await page.getByRole("link", { name: "복구 관리" }).click();
  await expect(page.getByRole("heading", { name: "복구 관리" })).toBeVisible();
  await expect(page.getByText("운영 실행기 비활성")).toBeVisible();

  await page.getByLabel("Dry Run 서비스").selectOption("phase6-fixture");
  await page.getByLabel("Dry Run 동작").selectOption("RESTART");
  await page.getByRole("button", { name: "Dry Run 평가" }).click();
  await expect(page.getByText("판정")).toBeVisible();
  await expect(page.getByText("BLOCKED")).toBeVisible();
  await expect(page.getByText("STALE").last()).toBeVisible();

  const anonymous = await request.newContext();
  const unauthenticated = await anonymous.get("http://127.0.0.1:8094/api/v1/recovery/policies");
  expect(unauthenticated.status()).toBe(401);
  await anonymous.dispose();
  await page.getByRole("button", { name: "로그아웃" }).click();
  await expect(page).toHaveURL("/login");
});
