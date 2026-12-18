import type { Answer } from "../contracts/answer";
import type { RunEvent } from "../contracts/event";
import { FAILURE_REASONS, type Failure, TOOL_ERROR_REASONS } from "./messages";
import { PHASE_LABELS, toolLabel } from "./stepLabels";

export type StepStatus = "running" | "done" | "error";
export interface Step {
  kind: "phase" | "tool";
  key: string;
  label: string;
  status: StepStatus;
  /** Why the line is ✗, in plain words. */
  reason?: string;
  /** The events behind the line, shown as they came in debug mode. */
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
  /** Why the API could not start or follow the Run (not a `run_failed` from the Harness). */
  connectionError: string | null;
  /** Why the Harness could not finish the Run (a `run_failed`). */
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
        steps: startLine(view.steps, { kind: "phase", key: event.phase, label: PHASE_LABELS[event.phase], raw: [event] }),
      };
    case "tool_call":
      return {
        ...view,
        steps: startLine(view.steps, {
          kind: "tool",
          key: event.id,
          label: toolLabel(event.tool, event.args),
          raw: [event],
        }),
      };
    case "tool_result":
      return {
        ...view,
        steps: view.steps.map((s) =>
          s.kind === "tool" && s.key === event.id
            ? event.error
              ? { ...s, status: "error", reason: TOOL_ERROR_REASONS[event.error.code], raw: [...s.raw, event] }
              : { ...s, status: "done", raw: [...s.raw, event] }
            : s,
        ),
      };
    case "answer":
      return { ...view, status: "answered", steps: settle(view.steps, "done"), card: toAnswerView(event.answer) };
    case "run_failed":
      return {
        ...view,
        status: "failed",
        steps: settle(view.steps, "error"),
        card: null,
        failure: FAILURE_REASONS[event.reason],
      };
  }
}
