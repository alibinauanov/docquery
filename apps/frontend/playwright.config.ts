import { defineConfig } from "@playwright/test";

export default defineConfig({
  timeout: 60 * 1000,
  use: {
    baseURL: process.env.BASE_URL || "http://localhost:3000",
    headless: true
  },
  testDir: "./tests/e2e"
});
