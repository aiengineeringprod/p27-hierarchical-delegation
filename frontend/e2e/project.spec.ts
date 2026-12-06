import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const KEY = process.env.P27_OPERATOR_KEY ?? "";
const screenshots = process.env.P27_SCREENSHOT_DIR ||
  fileURLToPath(new URL("../../docs/screenshots", import.meta.url));

test.describe("P27 delegation UI", () => {
  test("connects, delegates a run, shows the tree, and walks the Knowledge Base", async ({ page }) => {
    if (!KEY) throw new Error("P27_OPERATOR_KEY is required for end-to-end testing");
    const shot = (name: string) => page.screenshot({ path: join(screenshots, `${name}.png`), fullPage: true });
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Delegate a goal. Watch every hop." })).toBeVisible();
    await page.getByLabel("API key").fill(KEY);
    await page.getByRole("button", { name: "Connect" }).click();
    await expect(page.getByText("Connected workspace")).toBeVisible();
    await shot("delegation-lab");
    for (const [scenario, filename, reason] of [
      ["balanced-tree", "delegation-tree", ""],
      ["depth-limit", "depth-limit-denials", "Depth limit"],
      ["budget-inheritance", "budget-inheritance", "Budget above parent"],
    ]) {
      await page.getByLabel("Scenario").selectOption(scenario);
      const posted = page.waitForResponse((response) =>
        response.request().method() === "POST" && new URL(response.url()).pathname === "/api/v1/runs");
      await page.getByRole("button", { name: "Start run" }).click();
      expect((await posted).status()).toBe(202);
      await expect(page.locator(".card-heading .eyebrow").filter({ hasText: scenario })).toBeVisible();
      await expect(page.locator(".outcome-line").first()).toContainText("Completed", { timeout: 20000 });
      await expect(page.getByRole("tree", { name: "Delegation tree" })).toBeVisible();
      if (reason) await expect(page.locator(".hop-table .row-denied")).toContainText([reason]);
      await shot(filename);
    }
    await page.getByRole("button", { name: "Operations", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Scenario catalogue" })).toBeVisible();
    await shot("operations");
    for (const [label, filename] of [
      ["About this Project", "knowledge-base"], ["Code Explained", "code-explained"],
      ["API Explorer", "api-explorer"],
    ]) {
      await page.getByRole("button", { name: label, exact: true }).click();
      if (label === "Code Explained") await expect(page.locator(".source-code")).toContainText("def ");
      if (label === "API Explorer") await expect(page.locator(".api-list")).toContainText("/api/v1/runs");
      await shot(filename);
    }
    await page.getByRole("button", { name: "Check My Understanding" }).click();
    await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
    await expect(page.locator("article.question").nth(6)).toBeVisible();
    const questionCount = await page.locator("article.question").count();
    expect(questionCount).toBeGreaterThanOrEqual(7);
    for (let index = 0; index < questionCount; index += 1) {
      await page.locator("article.question").nth(index).getByRole("button").first().click();
    }
    await page.getByRole("button", { name: `Check all ${questionCount} answers` }).click();
    await expect(page.locator(".quiz-score[role='status']")).toContainText(`/ ${questionCount} correct`);
    await shot("understanding");
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Delegation Lab", exact: true }).click();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(1);
    await shot("mobile");
  });
});
