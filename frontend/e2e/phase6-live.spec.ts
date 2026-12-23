import { expect, request, test } from "@playwright/test";

test("실제 FastAPI 세션과 recovery 화면은 stale 관측을 차단한다", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("사용자 이름").fill(process.env.HOMEPILOT_PHASE6_E2E_USERNAME!);
  await page.getByLabel("비밀번호").fill(process.env.HOMEPILOT_PHASE6_E2E_PASSWORD!);
  await page.getByRole("button", { name: /안전하게 로그인/ }).click();
  await expect(page).toHaveURL("/");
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
