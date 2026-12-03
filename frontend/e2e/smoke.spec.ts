import { expect, test } from "@playwright/test";

test.describe("public shell", () => {
  test("home and login render without authentication", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("every pedestrian");
    await expect(page.getByRole("link", { name: /report an issue/i }).first()).toBeVisible();

    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "Sign in", exact: true })).toBeVisible();
    await expect(page.getByLabel(/email/i)).toBeVisible();
    await expect(page.getByLabel(/password/i)).toBeVisible();
  });

  test("unknown route shows not-found state", async ({ page }) => {
    await page.goto("/definitely-not-a-page");
    await expect(page.getByText("404")).toBeVisible();
  });
});
