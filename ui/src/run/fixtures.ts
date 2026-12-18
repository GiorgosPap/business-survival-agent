import type { Answer } from "../contracts/answer";
import type { RunEvent } from "../contracts/event";

export const QUESTION = "Would a café survive at 1200 N Milwaukee Ave?";
const CAFE_SITE = "8f2664c1a4d1a1a";

export const PREDICTION: Answer = {
  kind: "prediction",
  run_id: "run_01",
  question: QUESTION,
  as_of: "2026-10-31",
  explanation: {
    kind: "prediction",
    headline: {
      text: "A café here has a better-than-average chance of lasting its first licence term.",
      refs: [{ tool_result: "tr_02", path: "/openings/0/p" }],
    },
  },
  caveats: ["as_of_today"],
  prediction: {
    location: CAFE_SITE,
    category: "cafes",
    p: 0.612,
    interval: [0.55, 0.67],
    category_average: { value: 0.58, range: [0.52, 0.64] },
    low_confidence: [],
    drivers: [{ feature: "exits_400m", value: 7, direction: "down" }],
    seen_in_training: false,
    lookalikes: { results: [], vote: { survived: 3, of: 5, share: 0.6 } },
  },
};

/** A prediction Run as the API streams it (same order as tests/test_api.py). */
export const PREDICTION_RUN: RunEvent[] = [
  { t: 0, type: "run_started", run_id: "run_01", thread_id: "th_01", question: QUESTION, as_of: "2026-10-31" },
  { t: 5, type: "phase", phase: "planning" },
  {
    t: 2100,
    type: "tool_call",
    id: "tr_01",
    server: "chicago-data",
    tool: "resolve_location",
    args: { address: "1200 N Milwaukee Ave" },
  },
  {
    t: 2400,
    type: "tool_result",
    id: "tr_01",
    ms: 300,
    ok: { result: { location: CAFE_SITE }, ui: { lat: 41.9, lng: -87.67 } },
  },
  {
    t: 5200,
    type: "tool_call",
    id: "tr_02",
    server: "models",
    tool: "score_openings",
    args: { openings: [{ location: CAFE_SITE, category: "cafes" }] },
  },
  { t: 5900, type: "tool_result", id: "tr_02", ms: 700, ok: { result: { openings: [] } } },
  { t: 6000, type: "phase", phase: "writing" },
  { t: 14000, type: "phase", phase: "checking" },
  { t: 14100, type: "answer", answer: { ...PREDICTION } },
];

/** The model misspells the address, gets ADDRESS_NOT_FOUND, then tries again with a new call. */
export const RETRY_RUN: RunEvent[] = [
  PREDICTION_RUN[0],
  PREDICTION_RUN[1],
  {
    t: 2100,
    type: "tool_call",
    id: "tr_01",
    server: "chicago-data",
    tool: "resolve_location",
    args: { address: "1200 N Milwaukie Ave" },
  },
  {
    t: 2300,
    type: "tool_result",
    id: "tr_01",
    ms: 200,
    error: { code: "ADDRESS_NOT_FOUND", message: "no address matches '1200 N Milwaukie Ave'" },
  },
  {
    t: 3900,
    type: "tool_call",
    id: "tr_02",
    server: "chicago-data",
    tool: "resolve_location",
    args: { address: "1200 N Milwaukee Ave" },
  },
  { t: 4200, type: "tool_result", id: "tr_02", ms: 300, ok: { result: { location: CAFE_SITE } } },
];
