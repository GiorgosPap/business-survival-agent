import { expect, it } from "vitest";
import { toolLabel } from "./stepLabels";

it("counts the openings of a comparison, and not their sites", () => {
  const opening = { location: "8a2664c1a8effff", category: "cafes_bakeries_delis", opening_date: "2024-05-01" };
  expect(toolLabel("score_openings", { openings: [opening, opening] })).toBe("Scoring 2 openings with the model");
  expect(toolLabel("score_openings", { openings: [opening] })).toBe("Scoring the site with the model");
});
