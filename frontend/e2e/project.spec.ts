import { expect, test } from "@playwright/test";

const KEY = process.env.P27_OPERATOR_KEY ?? "";

test.describe("P27 delegation UI", () => {
  test.skip(!KEY, "Set P27_OPERATOR_KEY to run the connected smoke test");

  test("connects, delegates a run, shows the tree, and walks the Knowledge Base", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Delegate a goal. Watch every hop." })).toBeVisible();
    await page.getByLabel("API key").fill(KEY);
    await page.getByRole("button", { name: "Connect" }).click();
    await expect(page.getByText("Connected workspace")).toBeVisible();
    await page.getByLabel("Scenario").selectOption("depth-limit");
    await page.getByRole("button", { name: "Start run" }).click();
    await expect(page.getByRole("tree", { name: "Delegation tree" })).toBeVisible();
    await expect(page.getByText("denied").first()).toBeVisible({ timeout: 20000 });
    await page.getByRole("button", { name: "Check My Understanding" }).click();
    await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
  });
});
