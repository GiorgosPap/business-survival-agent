import type { Answer, Claim, Comparison, History, Lookalike, ScoredPlannedOpening } from "../contracts/answer";
import { CAVEATS, LOW_CONFIDENCE } from "./caveats";
import { describeFeature, type FeatureReading, type FeatureValue, formatFeatureValue } from "./features";
import { REFUSAL_MESSAGES } from "./messages";

export type Json = string | number | boolean | null | Json[] | JsonObject;
export interface JsonObject {
  [key: string]: Json;
}

export type ToolCallRecords = Record<string, { tool: string; result?: JsonObject }>;

/** The address of each H3 location that a tool has named. */
export type Addresses = Record<string, string>;

export interface PredictionView {
  survivalPercent: number;
  interval: [number, number];
  categoryAverage: { percent: number; range: [number, number] };
  confidenceNotes: string[];
  helps: FeatureReading[];
  hurts: FeatureReading[];
  lookalikes: {
    vote: { survived: number; of: number } | null;
    rows: LookalikeRow[];
  };
}

export interface ComparedOpening {
  /** 1 is the highest Survival Probability; the map's pins carry the same number. */
  rank: number;
  location: string;
  address: string | null;
  category: string;
  prediction: PredictionView;
}

export interface ComparisonView {
  openings: ComparedOpening[];
  /** Pairs of ranks, lowest first. */
  tooClose: [number, number][];
}

export interface LookalikeRow {
  rank: number;
  outcome: string;
  opened: string;
  distance: string;
  matched: (FeatureReading & { here: string })[];
}

export interface EvidenceClaim {
  text: string;
  chips: { tool: string; value: string; path: string }[];
}

export interface HistoryView {
  asOf: string;
  active: number;
  years: { year: number; openings: number; exits: number; lapses: number }[];
}

export interface AnswerView {
  kind: Answer["kind"];
  /** The LLM's words, except on a refusal, which has a fixed message. Null on a history, which shows only counts. */
  headline: string | null;
  /** Only on a prediction; the area search card comes with #71. */
  prediction: PredictionView | null;
  comparison: ComparisonView | null;
  history: HistoryView | null;
  caveats: string[];
  followUps: string[];
  evidence: EvidenceClaim[];
  traceUrl: string | null;
}

const toPercent = (p: number) => Math.round(p * 100);

const toRange = ([lo, hi]: [number, number]): [number, number] => [toPercent(lo), toPercent(hi)];

const OUTCOMES: Record<Lookalike["outcome"], string> = { survival: "Lasted", closure: "Closed", lapse: "Lapsed" };

const toLookalikeRow = (l: Lookalike): LookalikeRow => ({
  rank: l.rank,
  outcome: OUTCOMES[l.outcome],
  opened: l.opening_month,
  distance: `${Math.round(l.distance_m)} m away`,
  // The contract leaves Matched values untyped; the model emits feature values only.
  matched: l.matched.map((m) => ({
    ...describeFeature(m.feature, m.value as FeatureValue),
    here: formatFeatureValue(m.feature, m.query_value as FeatureValue),
  })),
});

const child = (node: Json | undefined, key: string): Json | undefined => {
  if (Array.isArray(node)) return node[Number(key)];
  return node !== null && typeof node === "object" ? node[key] : undefined;
};

const atPointer = (value: Json | undefined, pointer: string): Json | undefined =>
  pointer
    .split("/")
    .slice(1)
    .map((token) => token.replaceAll("~1", "/").replaceAll("~0", "~"))
    .reduce(child, value);

const chipValue = (value: Json | undefined) =>
  value === undefined ? "not found" : typeof value === "string" ? value : JSON.stringify(value);

const toEvidence = (claim: Claim, tools: ToolCallRecords): EvidenceClaim => ({
  text: claim.text,
  chips: (claim.refs ?? []).map((ref) => {
    const source = tools[ref.tool_result];
    return {
      tool: source?.tool ?? ref.tool_result,
      value: chipValue(atPointer(source?.result, ref.path)),
      path: ref.path,
    };
  }),
});

const toPredictionView = (scored: ScoredPlannedOpening): PredictionView => {
  const drivers = (direction: "up" | "down") =>
    scored.drivers.filter((d) => d.direction === direction).map((d) => describeFeature(d.feature, d.value));
  return {
    survivalPercent: toPercent(scored.p),
    interval: toRange(scored.interval),
    categoryAverage: {
      percent: toPercent(scored.category_average.value),
      range: toRange(scored.category_average.range),
    },
    confidenceNotes: scored.low_confidence.map((code) => LOW_CONFIDENCE[code]),
    helps: drivers("up"),
    hurts: drivers("down"),
    lookalikes: {
      vote: scored.lookalikes.vote
        ? { survived: scored.lookalikes.vote.survived, of: scored.lookalikes.vote.of }
        : null,
      rows: (scored.lookalikes.results ?? []).map(toLookalikeRow),
    },
  };
};

// `resolve_location` names the address it matched; `find_business` gives the address of the Business it found.
export const addressesIn = (result: JsonObject | undefined): Addresses => {
  const location = result?.location;
  const address = result?.matched_address ?? result?.address;
  return typeof location === "string" && typeof address === "string" ? { [location]: address } : {};
};

const toComparisonView = (comparison: Comparison, addresses: Addresses): ComparisonView => {
  const ranked = comparison.openings
    .map((opening, index) => ({ opening, index }))
    .sort((a, b) => b.opening.p - a.opening.p);
  const rankOf = (index: number) => ranked.findIndex((r) => r.index === index) + 1;
  return {
    openings: ranked.map(({ opening }, i) => ({
      rank: i + 1,
      location: opening.location,
      address: addresses[opening.location] ?? null,
      category: opening.category.replaceAll("_", " "),
      prediction: toPredictionView(opening),
    })),
    tooClose: comparison.too_close_to_call
      .map(([a, b]): [number, number] => [Math.min(rankOf(a), rankOf(b)), Math.max(rankOf(a), rankOf(b))])
      .sort(([a, b], [c, d]) => a - c || b - d),
  };
};

const toHistoryView = (history: History, asOf: string): HistoryView => ({
  asOf,
  active: history.active_on_as_of,
  years: history.by_year.map((y) => ({ year: y.year, openings: y.openings, exits: y.exits, lapses: y.lapses })),
});

export const toAnswerView = (
  answer: Answer,
  tools: ToolCallRecords,
  addresses: Addresses,
  traceUrl: string | null,
): AnswerView => {
  const { headline, claims = [], follow_ups = [] } = answer.explanation;
  const view: AnswerView = {
    kind: answer.kind,
    headline: answer.kind === "history" ? null : headline.text,
    // The Harness's validate never lets an answer through without the part its kind names.
    prediction: answer.kind === "prediction" ? toPredictionView(answer.prediction!) : null,
    comparison: answer.kind === "comparison" ? toComparisonView(answer.comparison!, addresses) : null,
    history: answer.kind === "history" ? toHistoryView(answer.history!, answer.as_of) : null,
    caveats: (answer.caveats ?? []).map((code) => CAVEATS[code]),
    followUps: follow_ups,
    evidence: [headline, ...claims].map((claim) => toEvidence(claim, tools)),
    traceUrl,
  };
  // A refusal cites nothing, and the UI owns all its words.
  if (answer.kind === "refusal")
    return { ...view, headline: REFUSAL_MESSAGES[answer.refusal!.reason], followUps: [], evidence: [] };
  return view;
};
