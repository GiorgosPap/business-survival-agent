import { MantineProvider } from "@mantine/core";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { RunEvent } from "../contracts/event";
import { EVIDENCE_RUN, HISTORY_RUN, PREDICTION_RUN, QUESTION, RETRY_RUN } from "../run/fixtures";
import type { RunHandlers, RunSource } from "../run/runSource";
import { AskPage } from "./AskPage";

// jsdom has no WebGL. e2e/map.spec.ts draws the real map.
vi.mock("react-map-gl/maplibre", () => ({ default: () => null, Layer: () => null, Marker: () => null, Popup: () => null, Source: () => null }));

const fakeRuns = () => {
  const started: { question: string; threadId: string | null; handlers: RunHandlers }[] = [];
  const source: RunSource = (question, threadId, handlers) => {
    started.push({ question, threadId, handlers });
    return { stop: () => {} };
  };
  const play = (events: RunEvent[]) => act(() => events.forEach((e) => started.at(-1)!.handlers.onEvent(e)));
  return { source, started, play };
};

const renderAsk = (source: RunSource, url = "/") => {
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={[url]}>
        <AskPage runs={source} />
      </MemoryRouter>
    </MantineProvider>,
  );
};

const askAndAnswer = async (url?: string, events: RunEvent[] = PREDICTION_RUN) => {
  const runs = fakeRuns();
  renderAsk(runs.source, url);
  await userEvent.type(screen.getByRole("textbox", { name: "Your question" }), QUESTION);
  await userEvent.click(screen.getByRole("button", { name: "Ask" }));
  runs.play(events);
  return runs;
};

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("the prediction card", () => {
  it("shows the verdict, the average band, the drivers, the Lookalike Vote and the caveats", async () => {
    await askAndAnswer();
    const card = screen.getByRole("article", { name: "Answer" });

    expect(within(card).getByText("61%")).toBeTruthy();
    expect(within(card).getByText(/openings like this one: 55–67%/)).toBeTruthy();
    expect(within(card).getByText(/category average 52–64%/)).toBeTruthy();
    expect(within(card).getByText("Low confidence: this is close to the average for the category.")).toBeTruthy();
    expect(within(within(card).getByRole("list", { name: "Helps" })).getByText("Same-category businesses within 150 m: 2")).toBeTruthy();
    expect(within(within(card).getByRole("list", { name: "Hurts" })).getByText("Businesses that closed within 400 m in the last year: 7")).toBeTruthy();
    expect(within(card).getByText(/3 of 5 lasted/)).toBeTruthy();
    expect(within(card).getByText("The model shows what goes with lasting, not what causes it.")).toBeTruthy();
  });

  it("marks the point estimate on the number line, inside its interval and over the average band", async () => {
    await askAndAnswer();
    const line = screen.getByRole("img", { name: "61%; openings like this one: 55–67%; category average 52–64%" });
    expect((line.querySelector("[data-mark=point]") as HTMLElement).style.left).toBe("61%");
  });

  it("opens and closes the Lookalike table on \"see them\"", async () => {
    await askAndAnswer();
    const toggle = screen.getByRole("button", { name: "see them" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("table", { name: "Similar past openings" })).toBeNull();

    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "hide them" }).getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("table", { name: "Similar past openings" })).toBeTruthy();
  });

  it("opens the claims with tool, value and path chips on \"See the evidence\"", async () => {
    await askAndAnswer();
    const toggle = screen.getByRole("button", { name: "See the evidence" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");

    const claim = screen.getByText("7 similar businesses closed within 400 m in the last year.").closest("li")!;
    expect(within(claim).getByText("score_openings")).toBeTruthy();
    expect(within(claim).getByText("7")).toBeTruthy();
    expect(within(claim).getByText("/openings/0/drivers/1/value")).toBeTruthy();
  });

  it("links to the Run's trace in Langfuse locally", async () => {
    await askAndAnswer();
    expect(screen.getByRole("link", { name: "trace" }).getAttribute("href")).toBe(
      "http://localhost:3000/project/p1/traces/abc",
    );
  });

  it("hides the trace link in the demo", async () => {
    vi.stubEnv("VITE_DEMO", "1");
    await askAndAnswer();
    expect(screen.queryByRole("link", { name: "trace" })).toBeNull();
  });
});

describe("the history card", () => {
  it("shows how many are open, then the counts per year", async () => {
    await askAndAnswer("/", HISTORY_RUN);
    const card = screen.getByRole("article", { name: "Answer" });

    expect(within(card).getByRole("heading", { name: "17" })).toBeTruthy();
    expect(within(card).getByText("open on 2026-10-31")).toBeTruthy();
    const rows = within(within(card).getByRole("table", { name: "Openings, Exits and Lapses per year" })).getAllByRole("row");
    expect(rows.slice(1).map((row) => within(row).getAllByRole("cell").map((cell) => cell.textContent))).toEqual([
      ["2025", "4", "1", "0"],
      ["2026", "2", "3", "1"],
    ]);
  });
});

describe("the map", () => {
  const legend = (map: HTMLElement) => within(map).getAllByRole("listitem").map((item) => item.textContent);

  it("appears once the location is resolved, and its legend grows with the evidence", async () => {
    const runs = await askAndAnswer("/", EVIDENCE_RUN.slice(0, 3));
    expect(screen.queryByRole("region", { name: "Map" })).toBeNull();

    runs.play([EVIDENCE_RUN[3]]);
    const map = await screen.findByRole("region", { name: "Map" });
    expect(legend(map)).toEqual(["Rings at 150, 400 and 800 m"]);

    runs.play(EVIDENCE_RUN.slice(4));
    expect(legend(map)).toEqual([
      "Rings at 150, 400 and 800 m",
      "Same category, open (1)",
      "Same category, ended (1)",
      "Recently closed (1)",
      "Train stations (1)",
      "Bike docks (1)",
    ]);
  });

  it("shows evidence without rings when a follow-up reuses the earlier location", async () => {
    await askAndAnswer("/", [EVIDENCE_RUN[0], ...EVIDENCE_RUN.slice(6)]);
    const map = await screen.findByRole("region", { name: "Map" });
    expect(legend(map)).toEqual(["Train stations (1)", "Bike docks (1)"]);
  });

  it("is absent from a Run that resolved no location", async () => {
    await askAndAnswer("/", HISTORY_RUN);
    expect(screen.queryByRole("region", { name: "Map" })).toBeNull();
  });
});

describe("a Conversation", () => {
  it("asks a follow-up in the same Conversation and stacks its bubble and card below the first", async () => {
    const runs = await askAndAnswer();
    await userEvent.click(screen.getByRole("button", { name: "What about a bakery instead?" }));

    expect(runs.started.map(({ question, threadId }) => [question, threadId])).toEqual([
      [QUESTION, null],
      ["What about a bakery instead?", "th_01"],
    ]);
    runs.play(PREDICTION_RUN.map((e) => (e.type === "run_started" ? { ...e, question: "What about a bakery instead?" } : e)));

    expect(screen.getAllByLabelText("You asked").map((bubble) => bubble.textContent)).toEqual([
      QUESTION,
      "What about a bakery instead?",
    ]);
    expect(screen.getAllByRole("article", { name: "Answer" })).toHaveLength(2);
  });

  it("sends a typed follow-up in the same Conversation too", async () => {
    const runs = await askAndAnswer();
    await userEvent.type(screen.getByRole("textbox", { name: "Your question" }), "And a bakery?{Enter}");
    expect(runs.started.at(-1)).toMatchObject({ question: "And a bakery?", threadId: "th_01" });
  });

  it("says why a follow-up failed, and keeps the first Run's card", async () => {
    const runs = await askAndAnswer();
    await userEvent.type(screen.getByRole("textbox", { name: "Your question" }), "And a bakery?{Enter}");
    runs.play([...RETRY_RUN.slice(0, 4), { t: 9000, type: "run_failed", reason: "tool_calls" }]);

    expect(screen.getAllByRole("article", { name: "Answer" })).toHaveLength(1);
    expect(screen.getByRole("alert").textContent).toContain("It needed more than 12 data lookups. Try a simpler question.");
    expect(screen.getByText("Address not found")).toBeTruthy();
  });
});

describe("debug mode", () => {
  it("shows a tool step's raw call and result with ?debug=1", async () => {
    await askAndAnswer("/?debug=1");
    await userEvent.click(screen.getAllByRole("button", { name: "details" })[0]);
    expect(screen.getByText(/"type": "tool_call"/).textContent).toContain('"type": "tool_result"');
  });

  it("has no details toggle without it", async () => {
    await askAndAnswer();
    expect(screen.queryByRole("button", { name: "details" })).toBeNull();
  });
});
