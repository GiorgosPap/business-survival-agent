import { expect, type Page, test } from "@playwright/test";
import type { RunEvent } from "../src/contracts/event";
import { COMPARISON_RUN, EVIDENCE_RUN, QUESTION } from "../src/run/fixtures";

// The recorded Runs carry no neighbourhood or busyness evidence yet, so this replays a fixture that does.
const showEvidenceRun = async (page: Page, events: RunEvent[] = EVIDENCE_RUN) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => message.type() === "error" && problems.push(message.text()));

  await page.route("**/data/runs/index.json", (route) =>
    route.fulfill({ json: { runs: [{ id: "evidence", question: QUESTION }] } }),
  );
  await page.route("**/data/runs/evidence.json", (route) => route.fulfill({ json: events }));
  // A blank style: the test needs no network.
  await page.route("https://tiles.openfreemap.org/**", (route) =>
    route.fulfill({ json: { version: 8, sources: {}, layers: [] } }),
  );
  await page.goto("./");
  await page.getByRole("button", { name: QUESTION }).click();
  await page.getByRole("button", { name: "Skip to answer" }).click();

  const card = page.getByLabel("Answer");
  const map = page.getByRole("region", { name: "Map", exact: true }).first();
  await expect(card).toBeVisible();
  await expect(map.locator("canvas")).toBeVisible();
  return { card: (await card.boundingBox())!, map, mapBox: (await map.boundingBox())!, problems };
};

test("the map sits beside the card and names a place when it is clicked", async ({ page }) => {
  const { card, map, mapBox, problems } = await showEvidenceRun(page);
  expect(mapBox.x).toBeGreaterThanOrEqual(card.x + card.width);
  await expect(map.getByText("Train stations (1)")).toBeVisible();

  // "Division" is 390 m north and 298 m east of the pin, and the map's height spans about 1,600 m plus padding.
  const canvas = map.locator("canvas");
  const { width, height } = (await canvas.boundingBox())!;
  const pixelsPerMetre = (Math.min(width, height) - 32) / 1600;
  const station = { x: width / 2 + 298 * pixelsPerMetre, y: height / 2 - 390 * pixelsPerMetre };
  await expect(async () => {
    await canvas.click({ position: station });
    await expect(map.getByText("Division", { exact: true })).toBeVisible({ timeout: 500 });
  }).toPass({ timeout: 10_000 });
  expect(problems).toEqual([]);
});

test("the map stacks under the card at phone width", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const { card, mapBox } = await showEvidenceRun(page);
  expect(mapBox.y).toBeGreaterThanOrEqual(card.y + card.height);
  expect(mapBox.width).toBeLessThanOrEqual(390);
});

test("the map widens to show every pin of a comparison", async ({ page }) => {
  const secondSite: RunEvent[] = [
    {
      t: 3350,
      type: "tool_call",
      id: "tr_04",
      server: "chicago-data-mcp",
      tool: "resolve_location",
      args: { address: "x" },
    },
    { t: 3360, type: "tool_result", id: "tr_04", ms: 10, ok: { result: {}, ui: { lat: 41.95, lng: -87.75 } } },
  ];
  const { map } = await showEvidenceRun(page, [...EVIDENCE_RUN.slice(0, -2), ...secondSite, ...EVIDENCE_RUN.slice(-2)]);
  const pins = map.locator(".maplibregl-marker");
  await expect(pins).toHaveCount(2);
  await expect(async () => {
    const canvas = (await map.locator("canvas").boundingBox())!;
    for (const pin of await pins.all()) {
      const box = (await pin.boundingBox())!;
      expect(box.x).toBeGreaterThan(canvas.x);
      expect(box.x + box.width).toBeLessThan(canvas.x + canvas.width);
      expect(box.y).toBeGreaterThan(canvas.y);
      expect(box.y + box.height).toBeLessThan(canvas.y + canvas.height);
    }
  }).toPass({ timeout: 5_000 });
});

test("a comparison's pins carry the numbers of its columns, on a map below the card", async ({ page }) => {
  const { card, map, mapBox, problems } = await showEvidenceRun(page, COMPARISON_RUN);
  await expect(map.locator(".maplibregl-marker")).toHaveText(["3", "1", "2"]);
  expect(mapBox.y).toBeGreaterThanOrEqual(card.y + card.height);
  expect(problems).toEqual([]);
});
