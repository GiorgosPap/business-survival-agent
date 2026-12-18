import { MantineProvider } from "@mantine/core";
import { act } from "react";
import { createRoot } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, expect, it } from "vitest";
import type { RunEvent } from "../contracts/event";
import { PREDICTION_RUN, RETRY_RUN } from "../run/fixtures";
import type { RunSource } from "../run/runSource";
import { AskPage } from "./AskPage";

beforeAll(() => {
  // jsdom has no matchMedia, and Mantine reads it for the colour scheme.
  window.matchMedia ??= ((query: string) => ({
    matches: false,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  })) as unknown as typeof window.matchMedia;
  // jsdom has no document.fonts either, and Mantine's autosize Textarea listens on it.
  Object.defineProperty(document, "fonts", {
    configurable: true,
    value: { addEventListener: () => {}, removeEventListener: () => {} },
  });
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

let container: HTMLDivElement;
afterEach(() => container?.remove());

const replay =
  (events: RunEvent[]): RunSource =>
  (_question, _thread, { onEvent }) => {
    events.forEach(onEvent);
    return () => {};
  };

async function ask(events: RunEvent[], url = "/") {
  container = document.body.appendChild(document.createElement("div"));
  await act(async () =>
    createRoot(container).render(
      <MantineProvider>
        <MemoryRouter initialEntries={[url]}>
          <AskPage runs={replay(events)} />
        </MemoryRouter>
      </MantineProvider>,
    ),
  );
  const example = [...container.querySelectorAll("button")].find((b) => b.textContent?.startsWith("Would a café"))!;
  await act(async () => example.click());
  return container;
}

const detailsButtons = (page: HTMLElement) =>
  [...page.querySelectorAll("button")].filter((b) => b.textContent === "details");

it("shows a ✗ line's plain reason", async () => {
  const page = await ask(RETRY_RUN);
  expect(page.textContent).toContain("Address not found");
});

it("hides the details toggle without ?debug=1", async () => {
  const page = await ask(RETRY_RUN);
  expect(detailsButtons(page)).toHaveLength(0);
});

it("with ?debug=1, gives each line a details toggle that shows its raw call and result", async () => {
  const page = await ask(RETRY_RUN, "/?debug=1");
  const toggles = detailsButtons(page);
  expect(toggles).toHaveLength(3);
  expect(page.textContent).not.toContain("1200 N Milwaukie Ave\"");

  await act(async () => toggles[1].click());
  expect(page.textContent).toContain('"address": "1200 N Milwaukie Ave"');
  expect(page.textContent).toContain('"code": "ADDRESS_NOT_FOUND"');
});

it("says in one sentence why the Run could not finish, with a hint, and shows no card", async () => {
  const page = await ask([...PREDICTION_RUN, { t: 60000, type: "run_failed", reason: "tool_calls" }]);
  expect(page.textContent).toContain("It needed more than 12 data lookups. Try a simpler question.");
  expect(page.querySelector('[aria-label="Answer"]')).toBeNull();
});
