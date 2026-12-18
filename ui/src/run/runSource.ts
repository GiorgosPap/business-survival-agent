import type { RunEvent } from "../contracts/event";

export interface RunHandlers {
  onEvent: (event: RunEvent) => void;
  onError: (message: string) => void;
}

export interface RunHandle {
  stop: () => void;
  /** Only a replayed Run can jump to its answer. */
  skip?: () => void;
}

export type RunSource = (question: string, threadId: string | null, handlers: RunHandlers) => RunHandle;

const API = import.meta.env.VITE_API_URL ?? "/api";
// A Record, so a new event type in the contracts fails the typecheck until it gets a listener.
const LISTENED: Record<RunEvent["type"], true> = {
  run_started: true,
  phase: true,
  tool_call: true,
  tool_result: true,
  answer: true,
  run_failed: true,
};
const EVENT_TYPES = Object.keys(LISTENED) as RunEvent["type"][];
class StartRefused extends Error {}

const isLast = (event: RunEvent) => event.type === "answer" || event.type === "run_failed";

export const liveRuns: RunSource = (question, threadId, { onEvent, onError }) => {
  let stream: EventSource | null = null;
  let stopped = false;
  const stop = () => {
    stopped = true;
    stream?.close();
  };

  fetch(`${API}/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, thread_id: threadId }),
  })
    .then(async (response) => {
      if (response.status === 409) throw new StartRefused("Still answering your last question.");
      if (!response.ok) {
        console.error(`POST /runs answered HTTP ${response.status}`);
        throw new StartRefused("The agent could not start this question. Try again in a moment.");
      }
      const { run_id } = (await response.json()) as { run_id: string };
      if (stopped) return;
      stream = new EventSource(`${API}/runs/${encodeURIComponent(run_id)}/events`);
      for (const type of EVENT_TYPES) {
        stream.addEventListener(type, (message) => {
          const event = JSON.parse((message as MessageEvent<string>).data) as RunEvent;
          onEvent(event);
          if (isLast(event)) stop();
        });
      }
      // EventSource reconnects by itself and resumes after the last event it saw; give up only once it stops trying.
      stream.onerror = () => {
        if (stream?.readyState === EventSource.CLOSED && !stopped) onError("Lost the connection to the agent.");
      };
    })
    .catch((error: unknown) => {
      if (!stopped) onError(error instanceof StartRefused ? error.message : "Could not reach the agent. Try again in a moment.");
    });

  return { stop };
};
