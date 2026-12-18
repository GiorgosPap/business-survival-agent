import type { Answer } from "../contracts/answer";
import type { RunEvent, ToolError } from "../contracts/event";
import { FAILURE_REASONS, type Failure, toolErrorWhy } from "./messages";
import { PHASE_LABELS, toolLabel } from "./stepLabels";

export type StepStatus = "running" | "done" | "error";
export interface Step {
  kind: "phase" | "tool";
  key: string;
  label: string;
  status: StepStatus;
  error?: ToolError["code"];
  why?: string;
  raw: RunEvent[];
}

export type AnswerView =
  | { kind: "prediction"; headline: string; survivalPercent: number; interval: [number, number] }
  | { kind: Exclude<Answer["kind"], "prediction">; headline: string };

export interface RunView {
  status: "idle" | "running" | "answered" | "failed";
  question: string | null;
  steps: Step[];
  /** Appears whole on the answer: the answer is never streamed. */
  card: AnswerView | null;
  connectionError: string | null;
  failure: Failure | null;
}

export type RunAction =
  | { type: "asked"; question: string }
  | { type: "event"; event: RunEvent }
  | { type: "unreachable"; message: string };

export const initialRun: RunView = { status: "idle", question: null, steps: [], card: null, connectionError: null, failure: null };

const toPercent = (p: number) => Math.round(p * 100);

function toAnswerView(answer: Answer): AnswerView {
  const headline = answer.explanation.headline.text;
  // Comparison, area search, history and refusal cards come with #70 and #71.
  if (answer.kind !== "prediction") return { kind: answer.kind, headline };
  // The Harness's validate never lets a prediction answer through without its prediction.
  const { p, interval } = answer.prediction!;
  return {
    kind: "prediction",
    headline,
    survivalPercent: toPercent(p),
    interval: [toPercent(interval[0]), toPercent(interval[1])],
  };
}

const settle = (steps: Step[], status: StepStatus, where: (s: Step) => boolean = () => true) =>
  steps.map((s) => (s.status === "running" && where(s) ? { ...s, status } : s));

// A phase has no end event: its line ticks when the next line starts or the Run ends.
const startLine = (steps: Step[], event: RunEvent, line: Pick<Step, "kind" | "key" | "label">): Step[] => [
  ...settle(steps, "done", (s) => s.kind === "phase"),
  { ...line, status: "running", raw: [event] },
];

// Once the Run ends nothing is retried, so a ✗ line drops its "trying again".
const endLines = (steps: Step[], status: StepStatus) =>
  settle(steps, status).map((s) => (s.error ? { ...s, why: toolErrorWhy(s.error, true) } : s));

export function runReducer(view: RunView, action: RunAction): RunView {
  if (action.type === "asked") return { ...initialRun, status: "running", question: action.question };
  if (action.type === "unreachable") {
    return { ...view, status: "failed", steps: endLines(view.steps, "error"), connectionError: action.message };
  }
  const event = action.event;
  switch (event.type) {
    case "run_started":
      return { ...view, question: event.question };
    case "phase":
      return {
        ...view,
        steps: startLine(view.steps, event, { kind: "phase", key: event.phase, label: PHASE_LABELS[event.phase] }),
      };
    case "tool_call":
      return {
        ...view,
        steps: startLine(view.steps, event, { kind: "tool", key: event.id, label: toolLabel(event.tool, event.args) }),
      };
    case "tool_result":
      return {
        ...view,
        steps: view.steps.map((s) => {
          if (s.kind !== "tool" || s.key !== event.id) return s;
          const line: Step = { ...s, status: "done", raw: [...s.raw, event] };
          if (!event.error) return line;
          return { ...line, status: "error", error: event.error.code, why: toolErrorWhy(event.error.code, false) };
        }),
      };
    case "answer":
      return { ...view, status: "answered", steps: endLines(view.steps, "done"), card: toAnswerView(event.answer) };
    case "run_failed":
      return {
        ...view,
        status: "failed",
        steps: endLines(view.steps, "error"),
        card: null,
        failure: FAILURE_REASONS[event.reason],
      };
  }
}
