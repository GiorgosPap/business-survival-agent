// @vitest-environment node
import { readFile } from "node:fs/promises";
import { expect, it } from "vitest";
import { FAILURE_REASONS, failureText, REFUSAL_MESSAGES, TOOL_ERROR_REASONS } from "./messages";

const schema = JSON.parse(
  await readFile(new URL("../../../contracts/schema/event.schema.json", import.meta.url), "utf8"),
);
const reasons: string[] = schema.$defs.RunFailed.properties.reason.enum;
const codes: string[] = schema.$defs.ToolError.properties.code.enum;
const harnessBudget = await readFile(new URL("../../../harness/_internal/budget.py", import.meta.url), "utf8");
const limit = (name: string) => Number(harnessBudget.match(new RegExp(`^\\s+${name}: \\w+ = ([\\d_.]+)$`, "m"))![1]);

it("has a plain sentence and a hint for every FailureReason in the contracts", () => {
  expect(reasons).toContain("harness_error");
  for (const reason of reasons) {
    const failure = FAILURE_REASONS[reason as keyof typeof FAILURE_REASONS];
    expect(failure?.why, reason).toMatch(/^[A-Z].*\.$/);
    expect(failure?.hint, reason).toBeTruthy();
  }
  expect(Object.keys(FAILURE_REASONS).sort()).toEqual([...reasons].sort());
});

it("has a message for every refusal reason in the contracts", () => {
  const refusals: string[] = schema.$defs.Refusal.properties.reason.enum;
  for (const reason of refusals)
    expect(REFUSAL_MESSAGES[reason as keyof typeof REFUSAL_MESSAGES], reason).toMatch(/^[A-Z].*\.$/);
  expect(Object.keys(REFUSAL_MESSAGES).sort()).toEqual([...refusals].sort());
});

it("has a plain reason for every tool error code in the contracts", () => {
  for (const code of codes) expect(TOOL_ERROR_REASONS[code as keyof typeof TOOL_ERROR_REASONS], code).toBeTruthy();
  expect(Object.keys(TOOL_ERROR_REASONS).sort()).toEqual([...codes].sort());
});

it("names the same limits as the Harness's Limits defaults", () => {
  expect(FAILURE_REASONS.tool_calls.why).toContain(`${limit("tool_calls")} data lookups`);
  expect(FAILURE_REASONS.time.why).toContain(`${limit("time_s") / 60} minutes`);
});

it("joins the sentence and the hint into one message", () => {
  expect(failureText(FAILURE_REASONS.tool_calls)).toBe("It needed more than 12 data lookups. Try a simpler question.");
});
