// @vitest-environment node
import { mkdtemp, readdir, readFile, writeFile } from "node:fs/promises";
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { PREDICTION_RUN, QUESTION } from "../src/run/fixtures";
import { apiFromArgs, exportDemo } from "./export-demo.mjs";

const FAILED_QUESTION = "Where in all of Chicago should I open everything?";
const FAILED_RUN = [
  { t: 0, type: "run_started", run_id: "run_02", thread_id: "th_02", question: FAILED_QUESTION, as_of: "2026-10-31" },
  { t: 3, type: "phase", phase: "planning" },
  { t: 60000, type: "run_failed", reason: "time" },
];

// Like the real API: POST /runs answers {run_id}; GET /runs/{id} answers the events so far, the whole Run once ended.
const fakeApi = () => {
  const recorded: Record<string, typeof FAILED_RUN | typeof PREDICTION_RUN> = { run_01: PREDICTION_RUN, run_02: FAILED_RUN };
  const byQuestion: Record<string, string> = { [QUESTION]: "run_01", [FAILED_QUESTION]: "run_02" };
  const reads: Record<string, number> = {};
  const posted: { question: string; thread_id: string | null }[] = [];

  return {
    posted,
    server: createServer((req, res) => {
      if (req.method === "POST" && req.url === "/runs") {
        let body = "";
        req.on("data", (chunk) => (body += chunk));
        req.on("end", () => {
          const { question } = JSON.parse(body);
          posted.push(JSON.parse(body));
          if (!(question in byQuestion)) return res.writeHead(500).end();
          res.writeHead(201, { "Content-Type": "application/json" }).end(JSON.stringify({ run_id: byQuestion[question] }));
        });
        return;
      }
      const runId = req.url!.replace("/runs/", "");
      reads[runId] = (reads[runId] ?? 0) + 1;
      // The first read finds the Run still going.
      const events = reads[runId] === 1 ? recorded[runId].slice(0, 2) : recorded[runId];
      res.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify(events));
    }),
  };
};

let api: ReturnType<typeof fakeApi>;
let url: string;
let outDir: string;

beforeEach(async () => {
  api = fakeApi();
  await new Promise<void>((resolve) => api.server.listen(0, "127.0.0.1", resolve));
  url = `http://127.0.0.1:${(api.server.address() as AddressInfo).port}`;
  outDir = await mkdtemp(join(tmpdir(), "export-demo-"));
});
afterEach(() => new Promise<void>((resolve) => (api.server as Server).close(() => resolve())));

const readJson = async (file: string) => JSON.parse(await readFile(join(outDir, file), "utf8"));

describe("export-demo", () => {
  it("saves each chosen question's whole Run, and index.json listing them for the chips", async () => {
    await exportDemo({
      api: url,
      questions: [
        { id: "cafe-milwaukee", question: QUESTION },
        { id: "budget-stop", question: FAILED_QUESTION },
      ],
      outDir,
      pollMs: 1,
    });

    expect((await readdir(outDir)).sort()).toEqual(["budget-stop.json", "cafe-milwaukee.json", "index.json"]);
    expect(await readJson("cafe-milwaukee.json")).toEqual(PREDICTION_RUN);
    expect(await readJson("budget-stop.json")).toEqual(FAILED_RUN);
    expect(await readJson("index.json")).toEqual({
      runs: [
        { id: "cafe-milwaukee", question: QUESTION },
        { id: "budget-stop", question: FAILED_QUESTION },
      ],
    });
  });

  it("starts each question in a new Conversation", async () => {
    await exportDemo({ api: url, questions: [{ id: "cafe-milwaukee", question: QUESTION }], outDir, pollMs: 1 });
    expect(api.posted).toEqual([{ question: QUESTION, thread_id: null }]);
  });

  it("writes nothing when any question fails, so index.json never lists a Run it lacks", async () => {
    const oldIndex = { runs: [{ id: "old", question: "An old question?" }] };
    await writeFile(join(outDir, "index.json"), JSON.stringify(oldIndex));

    await expect(
      exportDemo({
        api: url,
        questions: [
          { id: "cafe-milwaukee", question: QUESTION },
          { id: "broken", question: "A question the API cannot start?" },
        ],
        outDir,
        pollMs: 1,
      }),
    ).rejects.toThrow("HTTP 500");

    expect(await readdir(outDir)).toEqual(["index.json"]);
    expect(await readJson("index.json")).toEqual(oldIndex);
  });
});

describe("export-demo's --api flag", () => {
  it("defaults to the local API", () => {
    expect(apiFromArgs([])).toBe("http://localhost:8000");
  });

  it("takes the URL after it", () => {
    expect(apiFromArgs(["--api", "http://example.test:9000"])).toBe("http://example.test:9000");
  });

  it("says what is missing when no URL follows it", () => {
    expect(() => apiFromArgs(["--api"])).toThrow("--api needs a URL, e.g. --api http://localhost:8000");
  });
});
