import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { RunEvent } from "../contracts/event";
import { PREDICTION_RUN } from "./fixtures";
import { replay } from "./replay";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

const record = () => {
  const seen: { at: number; type: RunEvent["type"] }[] = [];
  const start = Date.now();
  return { seen, onEvent: (event: RunEvent) => seen.push({ at: Date.now() - start, type: event.type }) };
};

describe("replaying a recorded Run", () => {
  // PREDICTION_RUN's t: 0, 5, 2100, 2400, 5200, 5900, 6000, 14000, 14100.
  it("keeps each real gap between events, capping any longer gap at 2 s", async () => {
    const { seen, onEvent } = record();
    replay(PREDICTION_RUN, { onEvent, onError: () => {} });
    await vi.runAllTimersAsync();
    expect(seen.map((s) => s.at)).toEqual([0, 5, 2005, 2305, 4305, 5005, 5105, 7105, 7205]);
  });

  it("plays the whole Run in order, ending on the answer", async () => {
    const { seen, onEvent } = record();
    replay(PREDICTION_RUN, { onEvent, onError: () => {} });
    await vi.runAllTimersAsync();
    expect(seen.map((s) => s.type)).toEqual(PREDICTION_RUN.map((e) => e.type));
  });

  it("jumps to the final state on skip: every event not yet played arrives at once", async () => {
    const { seen, onEvent } = record();
    const run = replay(PREDICTION_RUN, { onEvent, onError: () => {} });
    await vi.advanceTimersByTimeAsync(10);
    expect(seen).toHaveLength(2);

    run.skip?.();
    expect(seen.map((s) => s.at)).toEqual([0, 5, 10, 10, 10, 10, 10, 10, 10]);
    await vi.runAllTimersAsync();
    expect(seen).toHaveLength(PREDICTION_RUN.length);
  });

  it("plays nothing more once stopped", async () => {
    const { seen, onEvent } = record();
    const run = replay(PREDICTION_RUN, { onEvent, onError: () => {} });
    await vi.advanceTimersByTimeAsync(10);
    run.stop();
    await vi.runAllTimersAsync();
    expect(seen).toHaveLength(2);
  });

  it("plays nothing for a Run with no events", async () => {
    const { seen, onEvent } = record();
    replay([], { onEvent, onError: () => {} });
    await vi.runAllTimersAsync();
    expect(seen).toEqual([]);
  });
});
