// @vitest-environment node
import { readFile } from "node:fs/promises";
import { expect, it } from "vitest";
// @ts-expect-error: a plain Node script, without types.
import { generate } from "../../scripts/gen-types.mjs";

const repoPath = (url: string) => url.split("/").slice(-3).join("/");

it("the committed TS types match the contracts' JSON Schema (run `npm run gen:types`)", async () => {
  const generated: Record<string, string> = await generate();
  expect(Object.keys(generated).map(repoPath)).toEqual(
    expect.arrayContaining(["src/contracts/event.ts", "src/contracts/answer.ts", "contracts/ts/tools.ts"]),
  );
  for (const [url, source] of Object.entries(generated)) {
    expect(await readFile(new URL(url), "utf8").catch(() => ""), url).toBe(source);
  }
});

it("the tool types name every tool and the contract version", async () => {
  const generated: Record<string, string> = await generate();
  const source = Object.entries(generated).find(([url]) => repoPath(url) === "contracts/ts/tools.ts")?.[1];
  for (const name of ["get_busyness", "get_neighbourhood", "score_openings", "GetBusynessResult", "QueryContext", "ToolError"]) {
    expect(source).toContain(name);
  }
  expect(source).toMatch(/export const CONTRACT_VERSION = "\d+\.\d+\.\d+"/);
});
