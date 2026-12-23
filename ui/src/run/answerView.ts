import type { Answer, Claim, History, Lookalike, ScoredPlannedOpening } from "../contracts/answer";
import { CAVEATS, LOW_CONFIDENCE } from "./caveats";
import { describeFeature, type FeatureReading, type FeatureValue, formatFeatureValue } from "./features";

export type Json = string | number | boolean | null | Json[] | JsonObject;
export interface JsonObject {
  [key: string]: Json;
}

export type ToolCallRecords = Record<string, { tool: string; result?: JsonObject }>;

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
  headline: string;
  /** Only on a prediction; comparison, area search and refusal cards come with #70 and #71. */
  prediction: PredictionView | null;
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
    return { tool: source?.tool ?? ref.tool_result, value: chipValue(atPointer(source?.result, ref.path)), path: ref.path };
  }),
});

const toPredictionView = (scored: ScoredPlannedOpening): PredictionView => {
  const drivers = (direction: "up" | "down") =>
    scored.drivers.filter((d) => d.direction === direction).map((d) => describeFeature(d.feature, d.value));
  return {
    survivalPercent: toPercent(scored.p),
    interval: toRange(scored.interval),
    categoryAverage: { percent: toPercent(scored.category_average.value), range: toRange(scored.category_average.range) },
    confidenceNotes: scored.low_confidence.map((code) => LOW_CONFIDENCE[code]),
    helps: drivers("up"),
    hurts: drivers("down"),
    lookalikes: {
      vote: scored.lookalikes.vote ? { survived: scored.lookalikes.vote.survived, of: scored.lookalikes.vote.of } : null,
      rows: (scored.lookalikes.results ?? []).map(toLookalikeRow),
    },
  };
};

const toHistoryView = (history: History, asOf: string): HistoryView => ({
  asOf,
  active: history.active_on_as_of,
  years: history.by_year.map((y) => ({ year: y.year, openings: y.openings, exits: y.exits, lapses: y.lapses })),
});

export const toAnswerView = (answer: Answer, tools: ToolCallRecords, traceUrl: string | null): AnswerView => {
  const { headline, claims = [], follow_ups = [] } = answer.explanation;
  return {
    kind: answer.kind,
    headline: headline.text,
    // The Harness's validate never lets a prediction answer through without its prediction.
    prediction: answer.kind === "prediction" ? toPredictionView(answer.prediction!) : null,
    history: answer.kind === "history" ? toHistoryView(answer.history!, answer.as_of) : null,
    caveats: (answer.caveats ?? []).map((code) => CAVEATS[code]),
    followUps: follow_ups,
    evidence: [headline, ...claims].map((claim) => toEvidence(claim, tools)),
    traceUrl,
  };
};
