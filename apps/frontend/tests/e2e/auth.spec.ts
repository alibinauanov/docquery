import { test, expect } from "@playwright/test";

test.describe("Auth flow", () => {
  test("shows login button on landing", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Log in")).toBeVisible();
  });
});
