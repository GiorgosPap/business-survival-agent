import { expect, it } from "vitest";
import { isDebug } from "./debug";

it("is on only with ?debug=1", () => {
  expect(isDebug(new URLSearchParams("debug=1"))).toBe(true);
  expect(isDebug(new URLSearchParams("q=x&debug=1"))).toBe(true);
  expect(isDebug(new URLSearchParams(""))).toBe(false);
  expect(isDebug(new URLSearchParams("debug=0"))).toBe(false);
  expect(isDebug(new URLSearchParams("debug=true"))).toBe(false);
});
