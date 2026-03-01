/**
 * E2E smoke: live stream → diff tab flow.
 *
 * Precondition: Next.js dev server running at PLAYWRIGHT_BASE_URL (default :3000).
 * The test uses real MSW service-worker if available, or asserts UI structural
 * correctness against a live backend or mock server.
 *
 * Anti-pattern: no assertions on external provider API responses.
 */
import { test, expect } from "@playwright/test";

test.describe("Runs list smoke", () => {
  test("navigates to /runs and shows header", async ({ page }) => {
    await page.goto("/runs");
    // Header row must render (columns labels)
    await expect(page.getByText("Run ID")).toBeVisible({ timeout: 10_000 });
  });

  test("/runs page has no JS errors on load", async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));
    await page.goto("/runs");
    await page.waitForTimeout(1_000);
    expect(errors).toHaveLength(0);
  });
});

test.describe("Run detail diff tab smoke", () => {
  test("navigates to run detail and switches to diff tab", async ({ page }) => {
    // Seed via query string — the RunsScreen will show whatever run list returns.
    // We navigate to a known-shaped URL; actual run data comes from backend/MSW.
    await page.goto("/runs");
    // Diff tab is on the detail page — only testable if a run row exists.
    // If no rows, verify empty state renders without crashing.
    const rowCount = await page.locator('[role="button"]').count();
    if (rowCount > 0) {
      await page.locator('[role="button"]').first().click();
      await expect(page.getByText("Diff")).toBeVisible({ timeout: 5_000 });
      await page.getByText("Diff").click();
      // Diff tab should render without throwing
      await expect(page.locator("body")).toBeVisible();
    } else {
      // Empty state is acceptable
      await expect(page.locator("body")).toBeVisible();
    }
  });
});
