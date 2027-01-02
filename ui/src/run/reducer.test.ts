import { describe, expect, it } from "vitest";
import type { RunEvent, RunFailed } from "../contracts/event";
import { EVIDENCE_RUN, PREDICTION_RUN, QUESTION, RETRY_RUN } from "./fixtures";
import {
  type ConversationView,
  conversationReducer,
  initialConversation,
  initialRun,
  runReducer,
  type RunView,
} from "./reducer";

const play = (events: RunEvent[], from: RunView = runReducer(initialRun, { type: "asked", question: QUESTION })) => {
  return events.reduce((view, event) => runReducer(view, { type: "event", event }), from);
};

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

describe("the map", () => {
  const layers = ({ map }: RunView) => ({
    pins: map.pins.length,
    businesses: map.sameCategory.map((b) => b.name),
    exits: map.recentExits.map((b) => b.name),
    stations: map.ctaStations.map((s) => s.name),
    docks: map.divvyDocks.map((d) => d.name),
  });
  const NOTHING = { pins: 0, businesses: [], exits: [], stations: [], docks: [] };
  const PIN = { ...NOTHING, pins: 1 };
  const NEIGHBOURHOOD = { ...PIN, businesses: ["Corner Coffee", "Old Roastery"], exits: ["Gone Shoes"] };
  const EVERYTHING = { ...NEIGHBOURHOOD, stations: ["Division"], docks: ["Milwaukee & Division"] };

  const scored = (...sites: { lat: number; lng: number }[]): RunEvent[] => [
    { t: 1, type: "tool_call", id: "tr_09", server: "models-mcp", tool: "score_openings", args: {} },
    { t: 2, type: "tool_result", id: "tr_09", ms: 1, ok: { result: {}, ui: { sites } } },
  ];

  it("gains each layer when its tool's result arrives, and keeps them all with the answer", () => {
    const afterEachEvent = EVIDENCE_RUN.map((_, i) => layers(play(EVIDENCE_RUN.slice(0, i + 1))));
    expect(afterEachEvent).toEqual([
      NOTHING, // run_started
      NOTHING, // planning
      NOTHING, // resolve_location called
      PIN,
      PIN, // get_neighbourhood called
      NEIGHBOURHOOD,
      NEIGHBOURHOOD, // get_busyness called
      EVERYTHING,
      EVERYTHING, // writing
      EVERYTHING, // answer
    ]);
  });

  it("puts the pin at the resolved location", () => {
    expect(play(EVIDENCE_RUN.slice(0, 4)).map.pins).toEqual([{ lat: 41.9, lng: -87.67 }]);
  });

  it("gains nothing from a tool error, or from a result without a ui part", () => {
    expect(layers(play(RETRY_RUN))).toEqual(NOTHING);
  });

  it("has one pin per site of a comparison, and no second pin for a site resolved again", () => {
    const resolved = (id: string, lat: number): RunEvent[] => [
      { t: 1, type: "tool_call", id, server: "chicago-data-mcp", tool: "resolve_location", args: { address: "x" } },
      { t: 2, type: "tool_result", id, ms: 1, ok: { result: {}, ui: { lat, lng: -87.67 } } },
    ];
    const view = play([...resolved("tr_01", 41.9), ...resolved("tr_02", 41.95), ...resolved("tr_03", 41.9)]);
    expect(view.map.pins.map((p) => p.lat)).toEqual([41.9, 41.95]);
  });

  it("takes the pin from the scored site when a follow-up does not resolve the address again", () => {
    expect(play(scored({ lat: 41.9, lng: -87.67 })).map.pins).toEqual([{ lat: 41.9, lng: -87.67 }]);
  });

  it("does not pin a resolved site twice when its scored pin is under a metre away", () => {
    const view = play([...EVIDENCE_RUN.slice(0, 4), ...scored({ lat: 41.900004, lng: -87.670003 })]);
    expect(view.map.pins).toEqual([{ lat: 41.9, lng: -87.67 }]);
  });

  it("keeps the evidence it had when the Run fails, and starts empty for a new question", () => {
    const failed = play([...EVIDENCE_RUN.slice(0, 6), { t: 9000, type: "run_failed", reason: "time" }]);
    expect(layers(failed)).toEqual(NEIGHBOURHOOD);
    expect(layers(runReducer(failed, { type: "asked", question: "Another?" }))).toEqual(NOTHING);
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

  it("shows a prediction's headline, big % and range for openings like this one, whole, on the answer", () => {
    const view = play(PREDICTION_RUN);
    expect(view.status).toBe("answered");
    expect(view.card).toMatchObject({
      kind: "prediction",
      headline: "A café here has a better-than-average chance of lasting its first licence term.",
      prediction: { survivalPercent: 61, interval: [55, 67] },
    });
  });

  it("sets the % against the category average band and says when confidence is low", () => {
    expect(play(PREDICTION_RUN).card?.prediction).toMatchObject({
      categoryAverage: { percent: 58, range: [52, 64] },
      confidenceNotes: ["Low confidence: this is close to the average for the category."],
    });
  });

  it("splits the drivers into what helps and what hurts, in plain words", () => {
    expect(play(PREDICTION_RUN).card?.prediction).toMatchObject({
      helps: [
        { label: "Same-category businesses within 150 m", value: "2" },
        { label: "Distance to the nearest train station", value: "220 m" },
      ],
      hurts: [{ label: "Businesses that closed within 400 m in the last year", value: "7" }],
    });
  });

  it("shows the Lookalike Vote and a table whose features read the same as the drivers", () => {
    expect(play(PREDICTION_RUN).card?.prediction?.lookalikes).toEqual({
      vote: { survived: 3, of: 5 },
      rows: [
        {
          rank: 1,
          outcome: "Lasted",
          opened: "2021-05",
          distance: "640 m away",
          matched: [{ label: "Businesses that closed within 400 m in the last year", value: "6", here: "7" }],
        },
      ],
    });
  });

  it("turns caveat codes into short sentences", () => {
    expect(play(PREDICTION_RUN).card?.caveats).toEqual([
      "Based on the latest data we have, not on today's date.",
      "The model shows what goes with lasting, not what causes it.",
    ]);
  });

  it("offers the answer's follow-up questions", () => {
    expect(play(PREDICTION_RUN).card?.followUps).toEqual([
      "What about a bakery instead?",
      "What happened on this street?",
    ]);
  });

  it("lists each claim with the tool, the cited value and its path as evidence", () => {
    expect(play(PREDICTION_RUN).card?.evidence).toEqual([
      {
        text: "A café here has a better-than-average chance of lasting its first licence term.",
        chips: [{ tool: "score_openings", value: "0.612", path: "/openings/0/p" }],
      },
      {
        text: "7 similar businesses closed within 400 m in the last year.",
        chips: [{ tool: "score_openings", value: "7", path: "/openings/0/drivers/1/value" }],
      },
    ]);
  });

  it("links to the Run's trace when the Harness sent one", () => {
    expect(play(PREDICTION_RUN).card?.traceUrl).toBe("http://localhost:3000/project/p1/traces/abc");
  });

  it("gives a refusal the UI's message for its reason, not the model's words", () => {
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
    expect(play([PREDICTION_RUN[0], refusal]).card).toMatchObject({
      kind: "refusal",
      headline: "Only walk-in businesses are covered, such as cafés, restaurants and clothing shops.",
      prediction: null,
      comparison: null,
      followUps: [],
      evidence: [],
    });
  });
});

describe("the addresses", () => {
  it.each([
    ["a matched address", { location: "8f1", matched_address: "1 N STATE ST" }, { "8f1": "1 N STATE ST" }],
    ["a Business's address", { location: "8f1", address: "1 N State St" }, { "8f1": "1 N State St" }],
    ["a location without an address", { location: "8f1" }, {}],
    ["an address without a location", { address: "1 N State St" }, {}],
  ])("keeps %s only when the result names both", (_, result, addresses) => {
    const view = play([
      { t: 1, type: "tool_call", id: "tr_01", server: "chicago-data-mcp", tool: "resolve_location", args: {} },
      { t: 2, type: "tool_result", id: "tr_01", ms: 1, ok: { result } },
    ]);
    expect(view.addresses).toStrictEqual(addresses);
  });
});

describe("a Conversation", () => {
  const ask = (view: ConversationView, question: string) => conversationReducer(view, { type: "asked", question });
  const feed = (view: ConversationView, events: RunEvent[]) =>
    events.reduce((v, event) => conversationReducer(v, { type: "event", event }), view);

  it("has no Conversation until the first Run starts, then keeps the Run's thread_id", () => {
    const asked = ask(initialConversation, QUESTION);
    expect(asked.threadId).toBeNull();
    expect(feed(asked, PREDICTION_RUN.slice(0, 1)).threadId).toBe("th_01");
  });

  it("stacks each Run below the previous one, top to bottom, in the same Conversation", () => {
    const first = feed(ask(initialConversation, QUESTION), PREDICTION_RUN);
    const followUp = ask(first, "What about a bakery instead?");
    const second = feed(followUp, [
      {
        t: 0,
        type: "run_started",
        run_id: "run_02",
        thread_id: "th_01",
        question: "What about a bakery instead?",
        as_of: "2026-10-31",
      },
      PREDICTION_RUN[1],
    ]);

    expect(second.threadId).toBe("th_01");
    expect(second.runs.map((run) => [run.question, run.status])).toEqual([
      [QUESTION, "answered"],
      ["What about a bakery instead?", "running"],
    ]);
    expect(second.runs[0].card?.prediction?.survivalPercent).toBe(61);
    expect(lines(second.runs[1])).toEqual([["Understanding your question", "running"]]);
  });
});
