import type { RunEvent } from "../contracts/event";

export interface RunHandlers {
  onEvent: (event: RunEvent) => void;
  /** The Run could not be started or followed: the API is down, or the Conversation is still busy. */
  onError: (message: string) => void;
}

/** Where a Run's events come from: the API over SSE here, recorded JSON files in the demo (#66). Returns a stop function. */
export type RunSource = (question: string, threadId: string | null, handlers: RunHandlers) => () => void;

const API = import.meta.env.VITE_API_URL ?? "/api";
const EVENT_TYPES: RunEvent["type"][] = ["run_started", "phase", "tool_call", "tool_result", "answer", "run_failed"];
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
      if (!response.ok) throw new StartRefused(`The agent could not start this question (HTTP ${response.status}).`);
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
      if (!stopped) onError(error instanceof StartRefused ? error.message : "Could not reach the agent. Is the API running?");
    });

  return stop;
};
