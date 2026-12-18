// @vitest-environment node
import { readFile } from "node:fs/promises";
import { describe, expect, it } from "vitest";
import type { RunEvent } from "../contracts/event";
import { initialRun, runReducer } from "./reducer";

const readJson = async (path: string) => JSON.parse(await readFile(new URL(path, import.meta.url), "utf8"));

const { runs } = (await readJson("../../public/data/runs/index.json")) as { runs: { id: string; question: string }[] };
const { tools } = await readJson("../../../contracts/schema/tools.schema.json");
// The harness fills each tool_call's `server` from this routing table.
const harnessConfig = await readFile(new URL("../../../harness/config.py", import.meta.url), "utf8");
const ROUTING = Object.fromEntries([...harnessConfig.matchAll(/"(\w+)": "([\w-]+-mcp)"/g)].map((m) => [m[1], m[2]]));

describe.each(runs)("the recorded Run $id", ({ id, question }) => {
  const load = async () => (await readJson(`../../public/data/runs/${id}.json`)) as RunEvent[];

  it("replays to its answer for the question its chip shows", async () => {
    const events = await load();
    const view = events.reduce(
      (v, event) => runReducer(v, { type: "event", event }),
      runReducer(initialRun, { type: "asked", question }),
    );
    expect(events[0]).toMatchObject({ type: "run_started", question });
    expect(view.status).toBe("answered");
    expect(view.card).not.toBeNull();
    expect(view.steps.every((s) => s.status === "done")).toBe(true);
  });

  it("calls only contract tools, on the server the harness routes each to", async () => {
    for (const event of await load()) {
      if (event.type !== "tool_call") continue;
      expect(Object.keys(tools), event.id).toContain(event.tool);
      expect(event.server, event.id).toBe(ROUTING[event.tool]);
    }
  });
});

it("export-demo records exactly the Runs the demo ships", async () => {
  expect(await readJson("../../scripts/demo-questions.json")).toEqual(runs);
});
