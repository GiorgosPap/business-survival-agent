// Records the demo: runs each question in scripts/demo-questions.json against the local API (`uv run uvicorn
// api.main:app --factory --port 8000`) and saves its events plus index.json to public/data/runs/.
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath, pathToFileURL } from "node:url";

const QUESTIONS = new URL("./demo-questions.json", import.meta.url);
const OUT_DIR = fileURLToPath(new URL("../public/data/runs/", import.meta.url));
const TIMEOUT_MS = 5 * 60_000;

const isLast = (event) => event?.type === "answer" || event?.type === "run_failed";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function call(url, init) {
  const response = await fetch(url, init);
  if (!response.ok) throw new Error(`${init?.method ?? "GET"} ${url} answered HTTP ${response.status}`);
  return response.json();
}

async function record(api, question, pollMs) {
  const { run_id } = await call(`${api}/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, thread_id: null }),
  });
  const deadline = Date.now() + TIMEOUT_MS;
  for (;;) {
    const events = await call(`${api}/runs/${encodeURIComponent(run_id)}`);
    if (isLast(events.at(-1))) return events;
    if (Date.now() > deadline) throw new Error(`Run ${run_id} did not end within ${TIMEOUT_MS / 1000} s`);
    await sleep(pollMs);
  }
}

/** One at a time, so each Run's timing is what a visitor alone would see. Writes only once every Run is recorded. */
export async function exportDemo({ api, questions, outDir = OUT_DIR, pollMs = 500 }) {
  const recorded = [];
  for (const { id, question } of questions) {
    const events = await record(api, question, pollMs);
    recorded.push({ id, events });
    console.log(`${id}: ${events.length} events, ended with ${events.at(-1).type}`);
  }
  await mkdir(outDir, { recursive: true });
  for (const { id, events } of recorded) {
    await writeFile(`${outDir}/${id}.json`, `${JSON.stringify(events, null, 2)}\n`);
  }
  const index = { runs: questions.map(({ id, question }) => ({ id, question })) };
  await writeFile(`${outDir}/index.json`, `${JSON.stringify(index, null, 2)}\n`);
}

export function apiFromArgs(args) {
  const flag = args.indexOf("--api");
  if (flag < 0) return "http://localhost:8000";
  const api = args[flag + 1];
  if (!api || api.startsWith("--")) throw new Error("--api needs a URL, e.g. --api http://localhost:8000");
  return api;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const api = apiFromArgs(process.argv.slice(2));
    const questions = JSON.parse(await readFile(QUESTIONS, "utf8"));
    await exportDemo({ api, questions });
  } catch (error) {
    console.error(`export-demo: ${error.message}`);
    process.exitCode = 1;
  }
}
