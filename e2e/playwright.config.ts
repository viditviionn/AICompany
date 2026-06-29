import { defineConfig, devices } from "@playwright/test";

// Target the live prod deployment by default; override with BASE_URL.
const BASE_URL = process.env.BASE_URL || "https://aicompany.datallmai.com";

export default defineConfig({
  testDir: "./tests",
  timeout: 180_000, // real-LLM runs can take a couple of minutes
  expect: { timeout: 15_000 },
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: BASE_URL,
    headless: true,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
});
