import type { Answer, Claim, Lookalike, ScoredPlannedOpening } from "../contracts/answer";
import type { RunEvent } from "../contracts/event";
import { CAVEATS, LOW_CONFIDENCE } from "./caveats";
import { describeFeature, featureLabel, formatFeatureValue } from "./features";
import { PHASE_LABELS, toolLabel } from "./stepLabels";

export type StepStatus = "running" | "done" | "error";
export interface Step {
  kind: "phase" | "tool";
  key: string;
  label: string;
  status: StepStatus;
}

export interface PredictionView {
  survivalPercent: number;
  interval: [number, number];
  categoryAverage: { percent: number; range: [number, number] };
  confidenceNotes: string[];
  helps: string[];
  hurts: string[];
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
  matched: { label: string; value: string; here: string }[];
}

export interface EvidenceClaim {
  text: string;
  chips: { tool: string; value: string; path: string }[];
}

export interface AnswerView {
  kind: Answer["kind"];
  headline: string;
  /** Only on a prediction; comparison, area search, history and refusal cards come with #70 and #71. */
  prediction: PredictionView | null;
  caveats: string[];
  followUps: string[];
  evidence: EvidenceClaim[];
  traceUrl: string | null;
}

/** What a claim's ref points into: the tool behind each `tr_NN` and its LLM-visible result. */
type ToolLedger = Record<string, { tool: string; result?: unknown }>;

export interface RunView {
  status: "idle" | "running" | "answered" | "failed";
  question: string | null;
  steps: Step[];
  tools: ToolLedger;
  /** Appears whole on the answer: the answer is never streamed. */
  card: AnswerView | null;
  /** Why the API could not start or follow the Run (not a `run_failed` from the Harness). */
  connectionError: string | null;
}

export type RunAction =
  | { type: "asked"; question: string }
  | { type: "event"; event: RunEvent }
  | { type: "unreachable"; message: string };

export const initialRun: RunView = {
  status: "idle",
  question: null,
  steps: [],
  tools: {},
  card: null,
  connectionError: null,
};

const toPercent = (p: number) => Math.round(p * 100);

const toRange = ([lo, hi]: [number, number]): [number, number] => [toPercent(lo), toPercent(hi)];

const OUTCOMES: Record<Lookalike["outcome"], string> = { survival: "Lasted", closure: "Closed", lapse: "Lapsed" };

const toLookalikeRow = (l: Lookalike): LookalikeRow => ({
  rank: l.rank,
  outcome: OUTCOMES[l.outcome],
  opened: l.opening_month,
  distance: `${Math.round(l.distance_m)} m away`,
  matched: l.matched.map((m) => ({
    label: featureLabel(m.feature),
    value: formatFeatureValue(m.feature, m.value),
    here: formatFeatureValue(m.feature, m.query_value),
  })),
});

function atPointer(value: unknown, pointer: string): unknown {
  return pointer
    .split("/")
    .slice(1)
    .map((token) => token.replaceAll("~1", "/").replaceAll("~0", "~"))
    .reduce<unknown>((node, key) => (node !== null && typeof node === "object" ? (node as Record<string, unknown>)[key] : undefined), value);
}

const showValue = (value: unknown) =>
  value === undefined ? "not found" : typeof value === "string" ? value : JSON.stringify(value);

const toEvidence = (claim: Claim, tools: ToolLedger): EvidenceClaim => ({
  text: claim.text,
  chips: (claim.refs ?? []).map((ref) => {
    const source = tools[ref.tool_result];
    return { tool: source?.tool ?? ref.tool_result, value: showValue(atPointer(source?.result, ref.path)), path: ref.path };
  }),
});

function toPredictionView(scored: ScoredPlannedOpening): PredictionView {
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
}

function toAnswerView(answer: Answer, tools: ToolLedger, traceUrl: string | null): AnswerView {
  const { headline, claims = [], follow_ups = [] } = answer.explanation;
  return {
    kind: answer.kind,
    headline: headline.text,
    // The Harness's validate never lets a prediction answer through without its prediction.
    prediction: answer.kind === "prediction" ? toPredictionView(answer.prediction!) : null,
    caveats: (answer.caveats ?? []).map((code) => CAVEATS[code]),
    followUps: follow_ups,
    evidence: [headline, ...claims].map((claim) => toEvidence(claim, tools)),
    traceUrl,
  };
}

const settle = (steps: Step[], status: StepStatus, where: (s: Step) => boolean = () => true) =>
  steps.map((s) => (s.status === "running" && where(s) ? { ...s, status } : s));

// A phase has no end event: its line ticks when the next line starts or the Run ends.
const startLine = (steps: Step[], line: Omit<Step, "status">): Step[] => [
  ...settle(steps, "done", (s) => s.kind === "phase"),
  { ...line, status: "running" },
];

export function runReducer(view: RunView, action: RunAction): RunView {
  if (action.type === "asked") return { ...initialRun, status: "running", question: action.question };
  if (action.type === "unreachable") {
    return { ...view, status: "failed", steps: settle(view.steps, "error"), connectionError: action.message };
  }
  const event = action.event;
  switch (event.type) {
    case "run_started":
      return { ...view, question: event.question };
    case "phase":
      return {
        ...view,
        steps: startLine(view.steps, { kind: "phase", key: event.phase, label: PHASE_LABELS[event.phase] }),
      };
    case "tool_call":
      return {
        ...view,
        tools: { ...view.tools, [event.id]: { tool: event.tool } },
        steps: startLine(view.steps, { kind: "tool", key: event.id, label: toolLabel(event.tool, event.args) }),
      };
    case "tool_result":
      return {
        ...view,
        tools: { ...view.tools, [event.id]: { ...view.tools[event.id], result: event.ok?.result } },
        steps: view.steps.map((s) =>
          s.kind === "tool" && s.key === event.id ? { ...s, status: event.error ? "error" : "done" } : s,
        ),
      };
    case "answer":
      return {
        ...view,
        status: "answered",
        steps: settle(view.steps, "done"),
        card: toAnswerView(event.answer, view.tools, event.trace_url ?? null),
      };
    case "run_failed":
      // Plain-language reasons per line come with #63.
      return { ...view, status: "failed", steps: settle(view.steps, "error") };
  }
}

/** A chain of Runs on one `thread_id`; each follow-up's Run stacks below the last. */
export interface ConversationView {
  threadId: string | null;
  turns: RunView[];
}

export const initialConversation: ConversationView = { threadId: null, turns: [] };

export function conversationReducer(view: ConversationView, action: RunAction): ConversationView {
  if (action.type === "asked") return { ...view, turns: [...view.turns, runReducer(initialRun, action)] };
  const last = view.turns.at(-1);
  if (!last) return view;
  const threadId = action.type === "event" && action.event.type === "run_started" ? action.event.thread_id : view.threadId;
  return { threadId, turns: [...view.turns.slice(0, -1), runReducer(last, action)] };
}
