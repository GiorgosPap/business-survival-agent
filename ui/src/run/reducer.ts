import type { RunEvent, ToolError } from "../contracts/event";
import {
  type Addresses,
  addressesIn,
  type AnswerView,
  type JsonObject,
  type ToolCallRecords,
  toAnswerView,
} from "./answerView";
import { addToMap, emptyMap, type MapView } from "./mapView";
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

export interface RunView {
  status: "idle" | "running" | "answered" | "failed";
  question: string | null;
  steps: Step[];
  tools: ToolCallRecords;
  /** Kept for the whole Conversation: a follow-up can score an earlier location without looking it up again. */
  addresses: Addresses;
  map: MapView;
  /** Appears whole on the answer: the answer is never streamed. */
  card: AnswerView | null;
  connectionError: string | null;
  failure: Failure | null;
}

/** A chain of Runs on one `thread_id`; each follow-up's Run stacks below the last. */
export interface ConversationView {
  threadId: string | null;
  runs: RunView[];
}

export type RunAction =
  { type: "asked"; question: string } | { type: "event"; event: RunEvent } | { type: "unreachable"; message: string };

export const initialRun: RunView = {
  status: "idle",
  question: null,
  steps: [],
  tools: {},
  addresses: {},
  map: emptyMap,
  card: null,
  connectionError: null,
  failure: null,
};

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

export const runReducer = (view: RunView, action: RunAction): RunView => {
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
        tools: { ...view.tools, [event.id]: { tool: event.tool } },
        steps: startLine(view.steps, event, { kind: "tool", key: event.id, label: toolLabel(event.tool, event.args) }),
      };
    case "tool_result": {
      // Tool results reach the UI as parsed JSON, so they fit the Json type.
      const result = event.ok?.result as JsonObject | undefined;
      return {
        ...view,
        tools: {
          ...view.tools,
          [event.id]: { ...view.tools[event.id], result },
        },
        addresses: { ...view.addresses, ...addressesIn(result) },
        map: addToMap(view.map, view.tools[event.id]?.tool, event.ok),
        steps: view.steps.map((s) => {
          if (s.kind !== "tool" || s.key !== event.id) return s;
          const line: Step = { ...s, status: "done", raw: [...s.raw, event] };
          if (!event.error) return line;
          return { ...line, status: "error", error: event.error.code, why: toolErrorWhy(event.error.code, false) };
        }),
      };
    }
    case "answer":
      return {
        ...view,
        status: "answered",
        steps: endLines(view.steps, "done"),
        card: toAnswerView(event.answer, view.tools, view.addresses, event.trace_url ?? null),
      };
    case "run_failed":
      return {
        ...view,
        status: "failed",
        steps: endLines(view.steps, "error"),
        card: null,
        failure: FAILURE_REASONS[event.reason],
      };
  }
};

export const initialConversation: ConversationView = { threadId: null, runs: [] };

export const conversationReducer = (view: ConversationView, action: RunAction): ConversationView => {
  const last = view.runs.at(-1);
  if (action.type === "asked") {
    const asked = { ...runReducer(initialRun, action), addresses: last?.addresses ?? {} };
    return { ...view, runs: [...view.runs, asked] };
  }
  if (!last) return view;
  const threadId =
    action.type === "event" && action.event.type === "run_started" ? action.event.thread_id : view.threadId;
  return { threadId, runs: [...view.runs.slice(0, -1), runReducer(last, action)] };
};
