import { expect, test } from "@playwright/test";

test("a visitor picks a recorded question and sees the survival %", async ({ page }) => {
  await page.goto("./");
  await expect(page.getByText("Demo: replays real recorded runs.")).toBeVisible();
  await expect(page.getByRole("link", { name: "Run it locally" })).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Send feedback" })).toHaveCount(0);

  await page.getByRole("button", { name: "Would a café survive at 1200 N Milwaukee Ave?" }).click();

  const card = page.getByLabel("Answer");
  await expect(card).toBeVisible({ timeout: 15_000 });
  await expect(card.getByText("61%")).toBeVisible();
});

test("a visitor can skip a replay straight to its answer", async ({ page }) => {
  await page.goto("./");
  await page.getByRole("button", { name: "Would a nail salon survive at 2000 W Division St?" }).click();
  await page.getByRole("button", { name: "Skip to answer" }).click();

  await expect(page.getByLabel("Answer").getByText("47%")).toBeVisible({ timeout: 1_000 });
  await expect(page.getByRole("button", { name: "Skip to answer" })).toHaveCount(0);
});

test("a second recorded question stacks below the first, with its own skip", async ({ page }) => {
  await page.goto("./");
  await page.getByRole("button", { name: "Would a nail salon survive at 2000 W Division St?" }).click();
  await page.getByRole("button", { name: "Skip to answer" }).click();
  await page.getByRole("button", { name: "Would a café survive at 1200 N Milwaukee Ave?" }).click();
  await expect(page.getByRole("button", { name: "Skip to answer" })).toHaveCount(1);
  await page.getByRole("button", { name: "Skip to answer" }).click();

  await expect(page.getByLabel("Answer")).toHaveCount(2);
  await expect(page.getByLabel("Answer").last().getByText("61%")).toBeVisible();
});

test("says so when the list of recorded questions does not load", async ({ page }) => {
  await page.route("**/data/runs/index.json", (route) => route.fulfill({ status: 404 }));
  await page.goto("./");
  await expect(page.getByRole("alert").filter({ hasText: "Could not load the recorded questions." })).toBeVisible();
});
