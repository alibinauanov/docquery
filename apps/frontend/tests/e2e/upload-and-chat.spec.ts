import { test, expect } from "@playwright/test";

const RUN_E2E = process.env.RUN_E2E === "true";

test.describe("Upload and chat", () => {
  test.skip(!RUN_E2E, "Requires running backend stack with auth + storage");

  test("opens chat panel", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("DocQuery")).toBeVisible();
  });
});
