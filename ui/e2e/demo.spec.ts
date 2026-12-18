import { expect, test } from "@playwright/test";

test("a visitor picks a recorded question and sees the survival %", async ({ page }) => {
  await page.goto("./");
  await expect(page.getByText("Demo: replays real recorded runs.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Run it locally" })).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);

  await page.getByRole("button", { name: "Would a café survive at 1200 N Milwaukee Ave?" }).click();

  const card = page.getByLabel("Answer");
  await expect(card).toBeVisible({ timeout: 15_000 });
  await expect(card.getByText("61%")).toBeVisible();
});
