import { expect, test } from "@playwright/test";

test("production PWA shows an offline notice without serving cached API state", async ({ page, context }) => {
  const navigationResponses: number[] = [];
  page.on("response", (response) => {
    if (response.request().isNavigationRequest()) navigationResponses.push(response.status());
  });

  await page.goto("/login");
  await page.evaluate(() => navigator.serviceWorker.ready);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  await expect(page.getByRole("heading", { name: "다시 오셨군요" })).toBeVisible();

  const cachedPaths = await page.evaluate(async () => {
    const cache = await caches.open("homepilot-static-v2");
    return await Promise.all((await cache.keys()).map(async (request) => ({
      path: new URL(request.url).pathname,
      status: (await cache.match(request))?.status,
    })));
  });
  expect(cachedPaths.map((item) => item.path)).toContain("/index.html");
  expect(cachedPaths.map((item) => item.path)).toContain("/offline.html");
  expect(cachedPaths.some((item) => item.path.startsWith("/assets/") && item.path.endsWith(".js"))).toBe(true);
  expect(cachedPaths.some((item) => item.path.startsWith("/api/"))).toBe(false);

  await context.setOffline(true);
  await page.goto("/login");
  expect(navigationResponses.at(-1)).toBe(200);
  await expect(page.getByRole("heading", { name: "연결이 끊겼습니다" })).toBeVisible();
  await expect(page.getByText("실시간 상태를 확인하지 못했습니다")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);

  const cachedApiResponse = await page.evaluate(async () => {
    try {
      const response = await fetch("/api/v1/system/status");
      return response.status;
    } catch {
      return null;
    }
  });
  expect(cachedApiResponse).toBeNull();
});
