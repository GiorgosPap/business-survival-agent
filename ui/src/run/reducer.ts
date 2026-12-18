import type { RunEvent } from "../contracts/event";
import { type AnswerView, type JsonObject, type ToolCallRecords, toAnswerView } from "./answerView";
import { PHASE_LABELS, toolLabel } from "./stepLabels";

export type StepStatus = "running" | "done" | "error";
export interface Step {
  kind: "phase" | "tool";
  key: string;
  label: string;
  status: StepStatus;
}

export interface RunView {
  status: "idle" | "running" | "answered" | "failed";
  question: string | null;
  steps: Step[];
  tools: ToolCallRecords;
  /** Appears whole on the answer: the answer is never streamed. */
  card: AnswerView | null;
  /** Why the API could not start or follow the Run (not a `run_failed` from the Harness). */
  connectionError: string | null;
}

/** A chain of Runs on one `thread_id`; each follow-up's Run stacks below the last. */
export interface ConversationView {
  threadId: string | null;
  runs: RunView[];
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

const settle = (steps: Step[], status: StepStatus, where: (s: Step) => boolean = () => true) =>
  steps.map((s) => (s.status === "running" && where(s) ? { ...s, status } : s));

// A phase has no end event: its line ticks when the next line starts or the Run ends.
const startLine = (steps: Step[], line: Omit<Step, "status">): Step[] => [
  ...settle(steps, "done", (s) => s.kind === "phase"),
  { ...line, status: "running" },
];

export const runReducer = (view: RunView, action: RunAction): RunView => {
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
        // Tool results reach the UI as parsed JSON, so they fit the Json type.
        tools: { ...view.tools, [event.id]: { ...view.tools[event.id], result: event.ok?.result as JsonObject | undefined } },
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
};

export const initialConversation: ConversationView = { threadId: null, runs: [] };

export const conversationReducer = (view: ConversationView, action: RunAction): ConversationView => {
  if (action.type === "asked") return { ...view, runs: [...view.runs, runReducer(initialRun, action)] };
  const last = view.runs.at(-1);
  if (!last) return view;
  const threadId = action.type === "event" && action.event.type === "run_started" ? action.event.thread_id : view.threadId;
  return { threadId, runs: [...view.runs.slice(0, -1), runReducer(last, action)] };
};
