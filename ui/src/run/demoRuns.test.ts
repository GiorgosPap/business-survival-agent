import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RunEvent } from "../contracts/event";
import { demoRuns, loadDemoIndex } from "./demoRuns";
import { PREDICTION_RUN, QUESTION } from "./fixtures";

const INDEX = { runs: [{ id: "cafe-milwaukee", question: QUESTION }] };
const FILES: Record<string, typeof INDEX | RunEvent[]> = {
  "/data/runs/index.json": INDEX,
  "/data/runs/cafe-milwaukee.json": PREDICTION_RUN,
};

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      url in FILES ? new Response(JSON.stringify(FILES[url])) : new Response("Not Found", { status: 404 }),
    ),
  );
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the demo's recorded Runs", () => {
  it("lists the questions for the chips from index.json", async () => {
    expect(await loadDemoIndex()).toEqual(INDEX.runs);
  });

  it("replays the Run recorded for a chip's question", async () => {
    const seen: RunEvent[] = [];
    demoRuns(QUESTION, null, { onEvent: (e) => seen.push(e), onError: () => {} });
    await vi.runAllTimersAsync();
    expect(seen).toEqual(PREDICTION_RUN);
  });

  it("can skip to the answer before the Run file has even loaded", async () => {
    const seen: RunEvent[] = [];
    const run = demoRuns(QUESTION, null, { onEvent: (e) => seen.push(e), onError: () => {} });
    run.skip?.();
    await vi.advanceTimersByTimeAsync(0);
    expect(seen).toEqual(PREDICTION_RUN);
  });

  it("says so when there is no recording for the question", async () => {
    const errors: string[] = [];
    demoRuns("Something nobody recorded?", null, { onEvent: () => {}, onError: (m) => errors.push(m) });
    await vi.runAllTimersAsync();
    expect(errors).toEqual(["This demo has no recording of that question."]);
  });
});
