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
    claims: [
      {
        text: "7 similar businesses closed within 400 m in the last year.",
        refs: [{ tool_result: "tr_02", path: "/openings/0/drivers/1/value" }],
      },
    ],
    follow_ups: ["What about a bakery instead?", "What happened on this street?"],
  },
  caveats: ["as_of_today", "that_not_why"],
  prediction: {
    location: CAFE_SITE,
    category: "cafes",
    p: 0.612,
    interval: [0.55, 0.67],
    category_average: { value: 0.58, range: [0.52, 0.64] },
    low_confidence: ["near_category_average"],
    drivers: [
      { feature: "same_category_150m", value: 2, direction: "up" },
      { feature: "exits_400m", value: 7, direction: "down" },
      { feature: "cta_distance_m", value: 220, direction: "up" },
    ],
    seen_in_training: false,
    lookalikes: {
      results: [
        {
          business_id: "b_17",
          rank: 1,
          distance_m: 640,
          opening_month: "2021-05",
          community_area: 24,
          outcome: "survival",
          matched: [{ feature: "exits_400m", value: 6, query_value: 7 }],
        },
      ],
      vote: { survived: 3, of: 5, share: 0.6 },
    },
  },
};

const SCORED = { openings: [PREDICTION.prediction], too_close_to_call: [] };

/** A prediction Run as the API streams it (same order as tests/test_api.py). */
export const PREDICTION_RUN: RunEvent[] = [
  { t: 0, type: "run_started", run_id: "run_01", thread_id: "th_01", question: QUESTION, as_of: "2026-10-31" },
  { t: 5, type: "phase", phase: "planning" },
  {
    t: 2100,
    type: "tool_call",
    id: "tr_01",
    server: "chicago-data-mcp",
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
    server: "models-mcp",
    tool: "score_openings",
    args: { openings: [{ location: CAFE_SITE, category: "cafes" }] },
  },
  { t: 5900, type: "tool_result", id: "tr_02", ms: 700, ok: { result: SCORED } },
  { t: 6000, type: "phase", phase: "writing" },
  { t: 14000, type: "phase", phase: "checking" },
  { t: 14100, type: "answer", answer: { ...PREDICTION }, trace_url: "http://localhost:3000/project/p1/traces/abc" },
];

/** A Run that also gathers evidence: each result adds its own layer to the map. */
export const EVIDENCE_RUN: RunEvent[] = [
  ...PREDICTION_RUN.slice(0, 4),
  {
    t: 2500,
    type: "tool_call",
    id: "tr_02",
    server: "chicago-data-mcp",
    tool: "get_neighbourhood",
    args: { location: CAFE_SITE, category: "cafes" },
  },
  {
    t: 2900,
    type: "tool_result",
    id: "tr_02",
    ms: 400,
    ok: {
      result: { same_category_neighbours: [{ business_id: "2741995", distance_m: 85 }] },
      ui: {
        same_category_neighbours: [
          { business_id: "2741995", lat: 41.9005, lng: -87.6705, name: "Corner Coffee", status_on_as_of: "active" },
          { business_id: "2800113", lat: 41.9012, lng: -87.6712, name: "Old Roastery", status_on_as_of: "ended" },
        ],
        recent_exits: [{ lat: 41.901, lng: -87.668, name: "Gone Shoes" }],
      },
    },
  },
  {
    t: 3000,
    type: "tool_call",
    id: "tr_03",
    server: "places-mcp",
    tool: "get_busyness",
    args: { location: CAFE_SITE },
  },
  {
    t: 3300,
    type: "tool_result",
    id: "tr_03",
    ms: 300,
    ok: {
      result: { cta: { stations: 1 }, divvy: { docks: 1 } },
      ui: {
        cta_stations: [{ lat: 41.9035, lng: -87.6664, name: "Division" }],
        divvy_docks: [{ lat: 41.8985, lng: -87.6715, name: "Milwaukee & Division" }],
      },
    },
  },
  { t: 3400, type: "phase", phase: "writing" },
  PREDICTION_RUN.at(-1)!,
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

export const HISTORY_RUN: RunEvent[] = [
  PREDICTION_RUN[0],
  PREDICTION_RUN[1],
  {
    t: 900,
    type: "answer",
    answer: {
      kind: "history",
      run_id: "run_01",
      question: "How many cafés opened here?",
      as_of: "2026-10-31",
      explanation: { kind: "history", headline: { text: "6 cafés opened and 4 closed." } },
      history: {
        by_year: [
          { year: 2025, openings: 4, exits: 1, lapses: 0 },
          { year: 2026, openings: 2, exits: 3, lapses: 1 },
        ],
        active_on_as_of: 17,
      },
    },
  },
];

/** Scored in the order asked, which is not the order of their Survival Probabilities. */
const COMPARED = [
  {
    location: "8f2664c1a4d1a1b",
    address: "1601 N MILWAUKEE AVE",
    lat: 41.9107,
    lng: -87.6776,
    p: 0.48,
    interval: [0.42, 0.54],
  },
  { location: CAFE_SITE, address: "1200 N MILWAUKEE AVE", lat: 41.9036, lng: -87.6672, p: 0.66, interval: [0.6, 0.72] },
  {
    location: "8f2664c1a4d1a1c",
    address: "2000 W DIVISION ST",
    lat: 41.9032,
    lng: -87.6771,
    p: 0.63,
    interval: [0.57, 0.69],
  },
] satisfies { location: string; address: string; lat: number; lng: number; p: number; interval: [number, number] }[];

const COMPARISON = {
  openings: COMPARED.map(({ location, p, interval }) => ({ ...PREDICTION.prediction!, location, p, interval })),
  too_close_to_call: [[2, 1]] as [number, number][],
};

export const COMPARISON_RUN: RunEvent[] = [
  PREDICTION_RUN[0],
  PREDICTION_RUN[1],
  ...COMPARED.flatMap(({ location, address, lat, lng }, i): RunEvent[] => [
    {
      t: 1000 + i,
      type: "tool_call",
      id: `tr_0${i + 1}`,
      server: "chicago-data-mcp",
      tool: "resolve_location",
      args: { address },
    },
    {
      t: 1100 + i,
      type: "tool_result",
      id: `tr_0${i + 1}`,
      ms: 100,
      ok: { result: { location, matched_address: address }, ui: { lat, lng } },
    },
  ]),
  {
    t: 2000,
    type: "tool_call",
    id: "tr_04",
    server: "models-mcp",
    tool: "score_openings",
    args: { openings: COMPARED },
  },
  {
    t: 2500,
    type: "tool_result",
    id: "tr_04",
    ms: 500,
    ok: { result: COMPARISON, ui: { sites: COMPARED.map(({ lat, lng }) => ({ lat, lng })) } },
  },
  {
    t: 3000,
    type: "answer",
    answer: {
      kind: "comparison",
      run_id: "run_01",
      question: QUESTION,
      as_of: "2026-10-31",
      explanation: {
        kind: "comparison",
        headline: {
          text: "1200 N Milwaukee Ave comes out ahead.",
          refs: [{ tool_result: "tr_04", path: "/openings/1/p" }],
        },
      },
      caveats: ["that_not_why"],
      comparison: COMPARISON,
    },
  },
];

export const REFUSAL_RUN: RunEvent[] = [
  PREDICTION_RUN[0],
  PREDICTION_RUN[1],
  {
    t: 900,
    type: "answer",
    answer: {
      kind: "refusal",
      run_id: "run_01",
      question: QUESTION,
      as_of: "2026-10-31",
      explanation: {
        kind: "refusal",
        headline: { text: "The model's own words." },
        follow_ups: ["The model's own follow-up?"],
      },
      refusal: { reason: "outside_chicago" },
    },
  },
];
