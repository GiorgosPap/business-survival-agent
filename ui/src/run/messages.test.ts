// @vitest-environment node
import { readFile } from "node:fs/promises";
import { expect, it } from "vitest";
import { FAILURE_REASONS, TOOL_ERROR_REASONS } from "./messages";

const schema = JSON.parse(
  await readFile(new URL("../../../contracts/schema/event.schema.json", import.meta.url), "utf8"),
);
const reasons: string[] = schema.$defs.RunFailed.properties.reason.enum;
const codes: string[] = schema.$defs.ToolError.properties.code.enum;

it("has a plain sentence and a hint for every FailureReason in the contracts", () => {
  expect(reasons).toContain("harness_error");
  for (const reason of reasons) {
    const failure = FAILURE_REASONS[reason as keyof typeof FAILURE_REASONS];
    expect(failure?.reason, reason).toMatch(/^[A-Z].*\.$/);
    expect(failure?.hint, reason).toBeTruthy();
  }
  expect(Object.keys(FAILURE_REASONS).sort()).toEqual([...reasons].sort());
});

it("has a plain reason for every tool error code in the contracts", () => {
  for (const code of codes) expect(TOOL_ERROR_REASONS[code as keyof typeof TOOL_ERROR_REASONS], code).toBeTruthy();
  expect(Object.keys(TOOL_ERROR_REASONS).sort()).toEqual([...codes].sort());
});
