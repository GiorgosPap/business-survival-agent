// @vitest-environment node
import { readFile } from "node:fs/promises";
import { expect, it } from "vitest";
// @ts-expect-error: a plain Node script, without types.
import { generate } from "../../scripts/gen-types.mjs";

it("the committed TS types match the contracts' JSON Schema (run `npm run gen:types`)", async () => {
  const generated: Record<string, string> = await generate();
  for (const [file, source] of Object.entries(generated)) {
    expect(await readFile(new URL(`./${file}`, import.meta.url), "utf8"), file).toBe(source);
  }
});
