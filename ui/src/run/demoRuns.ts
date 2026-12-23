import type { RunEvent } from "../contracts/event";
import { replay } from "./replay";
import type { RunHandle, RunSource } from "./runSource";

export interface DemoRun {
  id: string;
  question: string;
}

const RUNS = `${import.meta.env.BASE_URL}data/runs/`;

const getJson = async <T>(file: string): Promise<T> => {
  const response = await fetch(`${RUNS}${file}`);
  if (!response.ok) throw new Error(`${file} answered HTTP ${response.status}`);
  return (await response.json()) as T;
};

/** The recorded questions, from `index.json`, written by `npm run export-demo`. */
export const loadDemoIndex = async () => (await getJson<{ runs: DemoRun[] }>("index.json")).runs;

class NotRecorded extends Error {}

export const demoRuns: RunSource = (question, _threadId, handlers) => {
  let playing: RunHandle | null = null;
  let stopped = false;
  let skipped = false;

  loadDemoIndex()
    .then((runs) => {
      const run = runs.find((r) => r.question === question);
      if (!run) throw new NotRecorded();
      return getJson<RunEvent[]>(`${encodeURIComponent(run.id)}.json`);
    })
    .then((events) => {
      if (stopped) return;
      playing = replay(events, handlers);
      if (skipped) playing.skip?.();
    })
    .catch((error: unknown) => {
      if (stopped) return;
      if (!(error instanceof NotRecorded)) console.error(error);
      handlers.onError(
        error instanceof NotRecorded ? "This demo has no recording of that question." : "Could not load this recording.",
      );
    });

  return {
    stop: () => {
      stopped = true;
      playing?.stop();
    },
    skip: () => {
      skipped = true;
      playing?.skip?.();
    },
  };
};
