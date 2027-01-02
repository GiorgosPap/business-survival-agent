import { MantineProvider } from "@mantine/core";
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Comparison } from "../contracts/answer";
import type { RunEvent } from "../contracts/event";
import {
  COMPARISON_RUN,
  EVIDENCE_RUN,
  HISTORY_RUN,
  PREDICTION_RUN,
  QUESTION,
  REFUSAL_RUN,
  RETRY_RUN,
} from "../run/fixtures";
import { initialRun, runReducer } from "../run/reducer";
import type { RunHandlers, RunSource } from "../run/runSource";
import { AnswerCard } from "./AnswerCard";
import { AskPage } from "./AskPage";

// jsdom has no WebGL. e2e/map.spec.ts draws the real map.
vi.mock("react-map-gl/maplibre", () => ({
  default: ({ children }: { children: ReactNode }) => children,
  Layer: () => null,
  Marker: ({ latitude, children }: { latitude: number; children?: ReactNode }) => (
    <div data-testid="pin" data-lat={latitude} data-numbered={Boolean(children)}>
      {children}
    </div>
  ),
  Popup: () => null,
  Source: () => null,
}));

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
    expect(
      within(within(card).getByRole("list", { name: "Helps" })).getByText("Same-category businesses within 150 m: 2"),
    ).toBeTruthy();
    expect(
      within(within(card).getByRole("list", { name: "Hurts" })).getByText(
        "Businesses that closed within 400 m in the last year: 7",
      ),
    ).toBeTruthy();
    expect(within(card).getByText(/3 of 5 lasted/)).toBeTruthy();
    expect(within(card).getByText("The model shows what goes with lasting, not what causes it.")).toBeTruthy();
  });

  it("marks the point estimate on the number line, inside its interval and over the average band", async () => {
    await askAndAnswer();
    const line = screen.getByRole("img", { name: "61%; openings like this one: 55–67%; category average 52–64%" });
    expect((line.querySelector("[data-mark=point]") as HTMLElement).style.left).toBe("61%");
  });

  it('opens and closes the Lookalike table on "see them"', async () => {
    await askAndAnswer();
    const toggle = screen.getByRole("button", { name: "see them" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("table", { name: "Similar past openings" })).toBeNull();

    await userEvent.click(toggle);
    expect(screen.getByRole("button", { name: "hide them" }).getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("table", { name: "Similar past openings" })).toBeTruthy();
  });

  it('opens the claims with tool, value and path chips on "See the evidence"', async () => {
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

describe("the comparison card", () => {
  const withComparison = (change: (comparison: Comparison) => Comparison) =>
    COMPARISON_RUN.map((e) =>
      e.type === "answer" ? { ...e, answer: { ...e.answer, comparison: change(e.answer.comparison!) } } : e,
    );
  const columns = () => within(screen.getByRole("article", { name: "Answer" })).getAllByRole("region");
  const pins = async () => (await screen.findAllByTestId("pin")).map((pin) => [pin.dataset.lat, pin.textContent]);

  it("ranks the openings by Survival Probability, each with its address and its own figures", async () => {
    await askAndAnswer("/", COMPARISON_RUN);
    expect(screen.getByText("1200 N Milwaukee Ave comes out ahead.")).toBeTruthy();
    expect(
      columns().map((column) => [column.getAttribute("aria-label"), within(column).getByRole("heading").textContent]),
    ).toEqual([
      ["Opening 1", "66%"],
      ["Opening 2", "63%"],
      ["Opening 3", "48%"],
    ]);
    const addresses = ["1200 N MILWAUKEE AVE", "2000 W DIVISION ST", "1601 N MILWAUKEE AVE"];
    for (const [i, address] of addresses.entries()) expect(within(columns()[i]).getByText(address)).toBeTruthy();

    const last = within(columns()[2]);
    expect(last.getByText("3", { exact: true })).toBeTruthy();
    expect(last.getByText(/openings like this one: 42–54%/)).toBeTruthy();
    expect(last.getByText("Low confidence: this is close to the average for the category.")).toBeTruthy();
    expect(
      within(last.getByRole("list", { name: "Helps" })).getByText("Same-category businesses within 150 m: 2"),
    ).toBeTruthy();
    expect(
      within(last.getByRole("list", { name: "Hurts" })).getByText(
        "Businesses that closed within 400 m in the last year: 7",
      ),
    ).toBeTruthy();
    expect(last.getByText("3 of 5 lasted")).toBeTruthy();
  });

  it("numbers each pin as its column, once the answer ranks them", async () => {
    const runs = await askAndAnswer("/", COMPARISON_RUN.slice(0, -1));
    expect(await pins()).toEqual([
      ["41.9107", ""],
      ["41.9036", ""],
      ["41.9032", ""],
    ]);

    runs.play(COMPARISON_RUN.slice(-1));
    expect(await pins()).toEqual([
      ["41.9107", "3"],
      ["41.9036", "1"],
      ["41.9032", "2"],
    ]);
  });

  it("warns which ranked openings are too close to call", async () => {
    await askAndAnswer(
      "/",
      withComparison((c) => ({
        ...c,
        too_close_to_call: [
          [0, 2],
          [0, 1],
          [2, 1],
        ],
      })),
    );
    const warning = screen.getByRole("alert", { name: "Too close to call" });
    expect(
      within(warning)
        .getAllByText(/cannot separate/)
        .map((line) => line.textContent),
    ).toEqual([
      "The model cannot separate openings 1 and 2.",
      "The model cannot separate openings 1 and 3.",
      "The model cannot separate openings 2 and 3.",
    ]);
  });

  it("has no warning when the answer separates the openings", async () => {
    await askAndAnswer(
      "/",
      withComparison((c) => ({ ...c, too_close_to_call: [] })),
    );
    expect(columns()).toHaveLength(3);
    expect(screen.queryByText("Too close to call")).toBeNull();
  });

  it("puts both numbers on one pin when two categories are compared at one site", async () => {
    const twice = withComparison((c) => ({
      openings: [c.openings[1], { ...c.openings[1], category: "personal_care", p: 0.7 }],
      too_close_to_call: [],
    }));
    await askAndAnswer("/", twice);
    expect(within(columns()[0]).getByText("personal care")).toBeTruthy();
    expect(within(columns()[1]).getByText("cafes")).toBeTruthy();
    expect(await pins()).toEqual([
      ["41.9107", ""],
      ["41.9036", "1, 2"],
      ["41.9032", ""],
    ]);
  });

  it("numbers the pins of a follow-up that scores earlier sites without resolving them again", async () => {
    await askAndAnswer("/", [COMPARISON_RUN[0], ...COMPARISON_RUN.slice(-3)]);
    expect(await pins()).toEqual([
      ["41.9107", "3"],
      ["41.9036", "1"],
      ["41.9032", "2"],
    ]);
    expect(within(columns()[0]).queryByText("1200 N MILWAUKEE AVE")).toBeNull();
  });

  it("names the addresses in a follow-up that were looked up earlier in the Conversation", async () => {
    const runs = await askAndAnswer("/", COMPARISON_RUN);
    await userEvent.type(screen.getByRole("textbox", { name: "Your question" }), "And for bakeries?{Enter}");
    runs.play([COMPARISON_RUN[0], ...COMPARISON_RUN.slice(-3)]);
    const followUp = within(screen.getAllByRole("article", { name: "Answer" })[1]).getAllByRole("region");
    const addresses = ["1200 N MILWAUKEE AVE", "2000 W DIVISION ST", "1601 N MILWAUKEE AVE"];
    for (const [i, address] of addresses.entries()) expect(within(followUp[i]).getByText(address)).toBeTruthy();
  });

  it("leaves a pin plain when its site was looked up but not compared", async () => {
    await askAndAnswer(
      "/",
      withComparison((c) => ({ openings: c.openings.slice(0, 2), too_close_to_call: [] })),
    );
    await pins();
    expect(screen.getAllByTestId("pin").map((pin) => pin.dataset.numbered)).toEqual(["true", "true", "false"]);
  });

  it("numbers the looked-up pins when a lookup failed first and the scores came without their places", async () => {
    const failed: RunEvent[] = [
      { t: 10, type: "tool_call", id: "tr_00", server: "chicago-data-mcp", tool: "resolve_location", args: {} },
      { t: 20, type: "tool_result", id: "tr_00", ms: 1, error: { code: "ADDRESS_NOT_FOUND", message: "no match" } },
    ];
    const unplaced = COMPARISON_RUN.map(
      (e): RunEvent => (e.type === "tool_result" && e.id === "tr_04" ? { ...e, ok: { result: e.ok!.result } } : e),
    );
    await askAndAnswer("/", [unplaced[0], ...failed, ...unplaced.slice(1)]);
    expect((await pins()).map(([, number]) => number)).toEqual(["3", "1", "2"]);
    expect(within(columns()[0]).getByText("1200 N MILWAUKEE AVE")).toBeTruthy();
  });

  it("names a site by the address of the Business that was looked up there", async () => {
    const found = COMPARISON_RUN.map((e): RunEvent => {
      if (e.type !== "tool_result" || e.id !== "tr_01") return e;
      return {
        ...e,
        ok: {
          result: { location: e.ok!.result.location, address: "1601 N Milwaukee Ave" },
          ui: { name: "Old Roastery" },
        },
      };
    });
    await askAndAnswer("/", found);
    expect(within(columns()[2]).getByText("1601 N Milwaukee Ave")).toBeTruthy();
  });
});

describe("the refusal card", () => {
  it("shows the UI's own message and none of the model's words", async () => {
    await askAndAnswer("/", REFUSAL_RUN);
    const card = within(screen.getByRole("article", { name: "Answer" }));
    expect(card.getByText("That place is outside Chicago, and only Chicago is covered.")).toBeTruthy();
    expect(card.queryByText(/The model's own/)).toBeNull();
    expect(card.queryByRole("button", { name: "See the evidence" })).toBeNull();
  });

  it("starts a new Run from an example chip", async () => {
    const runs = await askAndAnswer("/", REFUSAL_RUN);
    const examples = within(screen.getByRole("group", { name: "Example questions" }));
    const question = "What happened to restaurants between 1800 and 2100 W Division St?";
    await userEvent.click(examples.getByRole("button", { name: question }));

    expect(runs.started.map((run) => run.question)).toEqual([QUESTION, question]);
    expect((examples.getByRole("button", { name: question }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("does not offer the question it just refused", async () => {
    const runs = await askAndAnswer("/", REFUSAL_RUN);
    const examples = () => within(screen.getByRole("group", { name: "Example questions" })).getAllByRole("button");
    expect(examples()).toHaveLength(3);
    const refused = examples()[0].textContent!;
    runs.play([{ ...REFUSAL_RUN[0], question: refused } as RunEvent]);
    expect(examples().map((chip) => chip.textContent)).not.toContain(refused);
    expect(examples()).toHaveLength(2);
  });

  it("has no example group when there is no example to offer", () => {
    const card = REFUSAL_RUN.reduce((view, event) => runReducer(view, { type: "event", event }), initialRun).card!;
    render(
      <MantineProvider>
        <AnswerCard card={card} examples={[]} onFollowUp={vi.fn()} />
      </MantineProvider>,
    );
    expect(screen.queryByRole("group", { name: "Example questions" })).toBeNull();
  });

  it("offers examples only on a refusal", async () => {
    await askAndAnswer();
    expect(screen.queryByRole("group", { name: "Example questions" })).toBeNull();
  });
});

describe("the history card", () => {
  it("shows how many are open, then the counts per year", async () => {
    await askAndAnswer("/", HISTORY_RUN);
    const card = screen.getByRole("article", { name: "Answer" });

    expect(within(card).getByRole("heading", { name: "17" })).toBeTruthy();
    expect(within(card).getByText("open on 2026-10-31")).toBeTruthy();
    const rows = within(within(card).getByRole("table", { name: "Openings, Exits and Lapses per year" })).getAllByRole(
      "row",
    );
    expect(
      rows.slice(1).map((row) =>
        within(row)
          .getAllByRole("cell")
          .map((cell) => cell.textContent),
      ),
    ).toEqual([
      ["2025", "4", "1", "0"],
      ["2026", "2", "3", "1"],
    ]);
    expect(within(card).queryByText("6 cafés opened and 4 closed.")).toBeNull();
  });
});

describe("the map", () => {
  const legend = (map: HTMLElement) =>
    within(map)
      .getAllByRole("listitem")
      .map((item) => item.textContent);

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
    runs.play(
      PREDICTION_RUN.map((e) => (e.type === "run_started" ? { ...e, question: "What about a bakery instead?" } : e)),
    );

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
    expect(screen.getByRole("alert").textContent).toContain(
      "It needed more than 12 data lookups. Try a simpler question.",
    );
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
