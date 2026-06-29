import { test, expect } from "@playwright/test";

// The login gate is a cookie set after Basic Auth at /__gate. For tests we
// inject the cookie directly (token supplied via env, never committed).
const GATE_TOKEN = process.env.GATE_TOKEN || "";
const HOST = (process.env.BASE_URL || "https://aicompany.datallmai.com")
  .replace(/^https?:\/\//, "")
  .replace(/\/$/, "");

test.beforeEach(async ({ context }) => {
  test.skip(!GATE_TOKEN, "GATE_TOKEN env var required to pass the login gate");
  await context.addCookies([
    {
      name: "aicompany_gate",
      value: GATE_TOKEN,
      domain: HOST,
      path: "/",
      secure: true,
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
});

test("Blitzy dashboard renders with sidebar, hero and dark theme", async ({
  page,
}) => {
  await page.goto("/");

  // Dark theme is the default (Blitzy look).
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

  // Left sidebar nav + brand.
  await expect(page.locator(".sidebar")).toBeVisible();
  await expect(
    page.locator(".sidebar").getByText("AI Company OS"),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Workspace" }),
  ).toBeVisible();

  // Hero band.
  await expect(page.locator(".hero")).toBeVisible();
  await expect(page.getByText("Autonomous Multi-Agent System")).toBeVisible();

  // Agent-swarm visual.
  await expect(page.locator(".swarm")).toBeVisible();
});

test("theme toggle switches dark <-> light", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

  await page.locator(".theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

  await page.locator(".theme-toggle").click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("live WebSocket feed connects (backend open)", async ({ page }) => {
  await page.goto("/");
  // Two .conn pills exist (top strip + activity feed); target the top strip.
  // The WS may retry with backoff, so allow time to reach the "open" state.
  await expect(page.locator(".topstrip .conn")).toContainText("backend open", {
    timeout: 60_000,
  });
});

test("create a project and watch it run end-to-end", async ({ page }) => {
  await page.goto("/");

  const requirement =
    "Build a Python function to_snake_case(s) that converts a camelCase or " +
    "PascalCase string to snake_case. Include unit tests.";

  await page
    .getByPlaceholder("Describe what you want the AI company to build…")
    .fill(requirement);

  await page.getByRole("button", { name: "Start Project" }).click();

  // The new project should appear in the detail pane (its requirement text).
  await expect(page.getByText("to_snake_case", { exact: false }).first()).toBeVisible({
    timeout: 30_000,
  });

  // Activity feed should show agents working: wait for a terminal-ish marker.
  // QA either passes or fails, but the run must reach a CEO review/report.
  await expect(
    page.locator(".feed").getByText(/PASSED|FAILED|Final executive report/i).first(),
  ).toBeVisible({ timeout: 150_000 });
});
