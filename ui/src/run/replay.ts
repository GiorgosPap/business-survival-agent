import type { RunEvent } from "../contracts/event";
import type { RunHandle, RunHandlers } from "./runSource";

export const MAX_GAP_MS = 2000;

/** Plays a saved Run with its real `t` gaps, each capped, so a 14 s Run replays in about 7 s. */
export const replay = (events: RunEvent[], { onEvent }: RunHandlers): RunHandle => {
  let next = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const play = () => {
    onEvent(events[next]);
    next += 1;
    if (next >= events.length) return;
    const gap = Math.min(events[next].t - events[next - 1].t, MAX_GAP_MS);
    timer = setTimeout(play, Math.max(gap, 0));
  };
  if (events.length > 0) timer = setTimeout(play, 0);

  return {
    stop: () => {
      clearTimeout(timer);
      next = events.length;
    },
    skip: () => {
      clearTimeout(timer);
      while (next < events.length) {
        onEvent(events[next]);
        next += 1;
      }
    },
  };
};
