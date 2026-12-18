import { describe, expect, it } from "vitest";
import type { RunEvent, RunFailed } from "../contracts/event";
import { PREDICTION_RUN, QUESTION, RETRY_RUN } from "./fixtures";
import { initialRun, runReducer, type RunView } from "./reducer";

function play(events: RunEvent[], from: RunView = runReducer(initialRun, { type: "asked", question: QUESTION })) {
  return events.reduce((view, event) => runReducer(view, { type: "event", event }), from);
}

const lines = (view: RunView) => view.steps.map((s) => [s.label, s.status]);

describe("the step list", () => {
  it("has one line per phase and per tool call, all ticked once the answer is in", () => {
    expect(lines(play(PREDICTION_RUN))).toEqual([
      ["Understanding your question", "done"],
      ["Finding 1200 N Milwaukee Ave", "done"],
      ["Scoring the site with the model", "done"],
      ["Writing the answer", "done"],
      ["Checking the answer", "done"],
    ]);
  });

  it("shows the current line as running, and earlier lines as done", () => {
    const untilFirstCall = PREDICTION_RUN.slice(0, 3);
    expect(lines(play(untilFirstCall))).toEqual([
      ["Understanding your question", "done"],
      ["Finding 1200 N Milwaukee Ave", "running"],
    ]);

    const untilWriting = PREDICTION_RUN.slice(0, 7);
    expect(lines(play(untilWriting)).slice(-2)).toEqual([
      ["Scoring the site with the model", "done"],
      ["Writing the answer", "running"],
    ]);
  });

  it("keeps the raw call and result of each tool line, for debug mode", () => {
    const call = play(RETRY_RUN.slice(0, 4)).steps[1];
    expect(call.raw).toEqual([RETRY_RUN[2], RETRY_RUN[3]]);
  });

  it("starts empty when a new question is asked", () => {
    const asked = runReducer(play(PREDICTION_RUN), { type: "asked", question: "Another?" });
    expect(asked.steps).toEqual([]);
    expect(asked.question).toBe("Another?");
  });
});

describe("a tool error", () => {
  it("marks its line ✗ with a plain reason that says the agent is trying again", () => {
    const view = play(RETRY_RUN.slice(0, 4));
    expect(view.steps.at(-1)).toMatchObject({
      label: "Finding 1200 N Milwaukie Ave",
      status: "error",
      why: "Address not found, trying again",
    });
  });

  it("keeps only the plain reason once the Run has an answer", () => {
    const view = play([...RETRY_RUN, PREDICTION_RUN.at(-1)!]);
    expect(view.steps[1].why).toBe("Address not found");
  });

  it("keeps only the plain reason once the Run has failed", () => {
    const view = play([...RETRY_RUN.slice(0, 4), { t: 9000, type: "run_failed", reason: "harness_error" }]);
    expect(view.steps[1].why).toBe("Address not found");
  });

  it("keeps only the plain reason once the API loses the Run", () => {
    const view = runReducer(play(RETRY_RUN.slice(0, 4)), { type: "unreachable", message: "Lost" });
    expect(view.steps[1].why).toBe("Address not found");
  });

  it("keeps its ✗ line when the call is retried, and the retry gets a new line under it", () => {
    expect(lines(play(RETRY_RUN))).toEqual([
      ["Understanding your question", "done"],
      ["Finding 1200 N Milwaukie Ave", "error"],
      ["Finding 1200 N Milwaukee Ave", "done"],
    ]);
  });
});

describe("a Run the API could not start or follow", () => {
  it("stops running and says why, keeping the lines it had", () => {
    const view = runReducer(play(PREDICTION_RUN.slice(0, 3)), {
      type: "unreachable",
      message: "Could not reach the agent.",
    });
    expect(view.status).toBe("failed");
    expect(view.connectionError).toBe("Could not reach the agent.");
    expect(lines(view)).toEqual([
      ["Understanding your question", "done"],
      ["Finding 1200 N Milwaukee Ave", "error"],
    ]);
  });

  it("leaves no line spinning when the Harness reports it could not finish", () => {
    const view = play([...PREDICTION_RUN.slice(0, 7), { t: 60000, type: "run_failed", reason: "time" }]);
    expect(view.status).toBe("failed");
    expect(lines(view).slice(-1)).toEqual([["Writing the answer", "error"]]);
  });
});

describe("a Run the Harness could not finish", () => {
  const failed = (reason: RunFailed["reason"]) =>
    play([...PREDICTION_RUN.slice(0, 7), { t: 60000, type: "run_failed", reason, detail: "raw detail" }]);

  it("says why in one plain sentence, with a hint to simplify", () => {
    expect(failed("tool_calls").failure).toEqual({
      why: "It needed more than 12 data lookups.",
      hint: "Try a simpler question.",
    });
  });

  it("says why in one plain sentence, with a hint to ask again", () => {
    expect(failed("model_error").failure).toEqual({
      why: "The model stopped responding.",
      hint: "Try asking again.",
    });
  });

  it("shows no answer card, even if one had arrived", () => {
    const view = play([...PREDICTION_RUN, { t: 60000, type: "run_failed", reason: "harness_error" }]);
    expect(view.status).toBe("failed");
    expect(view.card).toBeNull();
  });

  it("is forgotten when a new question is asked", () => {
    expect(runReducer(failed("time"), { type: "asked", question: "Again?" }).failure).toBeNull();
  });
});

describe("the card", () => {
  it("is absent and the Run is running until the answer arrives", () => {
    const view = play(PREDICTION_RUN.slice(0, -1));
    expect(view.status).toBe("running");
    expect(view.card).toBeNull();
  });

  it("shows a prediction's headline, big % and likely range, whole, on the answer", () => {
    const view = play(PREDICTION_RUN);
    expect(view.status).toBe("answered");
    expect(view.card).toEqual({
      kind: "prediction",
      headline: "A café here has a better-than-average chance of lasting its first licence term.",
      survivalPercent: 61,
      interval: [55, 67],
    });
  });

  it("names the kind for answers this page cannot draw yet", () => {
    const refusal: RunEvent = {
      t: 900,
      type: "answer",
      answer: {
        kind: "refusal",
        run_id: "run_01",
        question: "Will my bank survive?",
        as_of: "2026-10-31",
        explanation: { kind: "refusal", headline: { text: "I only cover walk-in businesses." } },
        refusal: { reason: "unsupported_category" },
      },
    };
    expect(play([PREDICTION_RUN[0], refusal]).card).toEqual({
      kind: "refusal",
      headline: "I only cover walk-in businesses.",
    });
  });
});
