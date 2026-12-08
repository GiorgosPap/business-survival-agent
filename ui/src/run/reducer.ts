import type { Answer } from "../contracts/answer";
import type { RunEvent } from "../contracts/event";
import { PHASE_LABELS, toolLabel } from "./stepLabels";

export type StepStatus = "running" | "done" | "error";
export interface Step {
  /** The tool call's id (`tr_NN`) or the phase name. */
  key: string;
  label: string;
  status: StepStatus;
}

export type Card =
  | { kind: "prediction"; headline: string; percent: number; likelyRange: [number, number] }
  | { kind: Exclude<Answer["kind"], "prediction">; headline: string };

export interface RunView {
  status: "idle" | "running" | "answered" | "failed";
  question: string | null;
  steps: Step[];
  /** Appears whole on the answer: the answer is never streamed. */
  card: Card | null;
  /** Why the API could not start or follow the Run (not a `run_failed` from the Harness). */
  problem: string | null;
}

export type RunAction =
  | { type: "asked"; question: string }
  | { type: "event"; event: RunEvent }
  | { type: "unreachable"; message: string };

export const initialRun: RunView = { status: "idle", question: null, steps: [], card: null, problem: null };

const percent = (p: number) => Math.round(p * 100);

function toCard(answer: Answer): Card {
  const headline = answer.explanation.headline.text;
  // Comparison, area search, history and refusal cards come with #70 and #71.
  if (answer.kind !== "prediction") return { kind: answer.kind, headline };
  // The Harness's validate never lets a prediction answer through without its prediction.
  const { p, interval } = answer.prediction!;
  return { kind: "prediction", headline, percent: percent(p), likelyRange: [percent(interval[0]), percent(interval[1])] };
}

const settle = (steps: Step[], status: StepStatus, only: (s: Step) => boolean = () => true) =>
  steps.map((s) => (s.status === "running" && only(s) ? { ...s, status } : s));

// A phase has no end event: its line ticks when the next line starts or the Run ends.
const startLine = (steps: Step[], line: Omit<Step, "status">): Step[] => [
  ...settle(steps, "done", (s) => s.key in PHASE_LABELS),
  { ...line, status: "running" },
];

export function runReducer(view: RunView, action: RunAction): RunView {
  if (action.type === "asked") return { ...initialRun, status: "running", question: action.question };
  if (action.type === "unreachable") {
    return { ...view, status: "failed", steps: settle(view.steps, "error"), problem: action.message };
  }
  const event = action.event;
  switch (event.type) {
    case "run_started":
      return { ...view, question: event.question };
    case "phase":
      return {
        ...view,
        steps: startLine(view.steps, { key: event.phase, label: PHASE_LABELS[event.phase] }),
      };
    case "tool_call":
      return {
        ...view,
        steps: startLine(view.steps, { key: event.id, label: toolLabel(event.tool, event.args) }),
      };
    case "tool_result":
      return {
        ...view,
        steps: view.steps.map((s) => (s.key === event.id ? { ...s, status: event.error ? "error" : "done" } : s)),
      };
    case "answer":
      // The contract types the Answer loosely (contracts/ cannot import the Harness); answer.schema.json has its shape.
      return { ...view, status: "answered", steps: settle(view.steps, "done"), card: toCard(event.answer as unknown as Answer) };
    case "run_failed":
      // Plain-language reasons per line come with #63.
      return { ...view, status: "failed", steps: settle(view.steps, "error") };
  }
}
