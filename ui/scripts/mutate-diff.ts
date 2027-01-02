/**
 * Runs Stryker on the lines of `src/` that your branch changed, committed or not. A full run takes too long for each change.
 *
 *     npm run test:mutation
 *     npm run test:mutation -- --since abc1234           # only what changed after this commit
 *     npm run test:mutation -- src/run/geo.ts src/ask    # every line of these files and folders
 */
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, readdirSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { parseArgs } from "node:util";

/** `lines` holds ranges such as "70-73". Null means every line. */
interface Target {
  file: string;
  lines: string[] | null;
}

const UI = resolve(import.meta.dirname, "..");
const NOT_MUTATED = [
  /\.test\.tsx?$/,
  /\.d\.ts$/,
  /^src\/contracts\//,
  /^src\/(main\.tsx|test-setup\.ts|run\/fixtures\.ts)$/,
];

const git = (...args: string[]) =>
  execFileSync("git", ["-c", "core.quotePath=off", ...args], {
    cwd: UI,
    encoding: "utf8",
    maxBuffer: 256 * 1024 * 1024,
  })
    .split("\n")
    .filter(Boolean);

const isMutated = (file: string) =>
  /^src\/.*\.tsx?$/.test(file) && !NOT_MUTATED.some((pattern) => pattern.test(file)) && existsSync(resolve(UI, file));

const diffBase = () => {
  for (const ref of ["origin/main", "main"]) {
    const { status, stdout } = spawnSync("git", ["merge-base", "HEAD", ref], { cwd: UI, encoding: "utf8" });
    if (status === 0) return stdout.trim();
  }
  // Without a base, "nothing changed" would be a false pass.
  throw new Error("Found neither origin/main nor main to compare with. Fetch main, or name the files to mutate.");
};

const { values: options, positionals: named } = parseArgs({
  options: { since: { type: "string" } },
  allowPositionals: true,
});
if (options.since && named.length > 0) throw new Error("Give files or --since, not both.");

const changedTargets = (): Target[] => {
  const base = options.since ?? diffBase();
  console.log(`Changes since ${base.slice(0, 7)}:`);
  const ranges = new Map<string, string[]>();
  let file = "";
  for (const line of git("diff", "-U0", "--no-color", "--no-ext-diff", "--relative", base)) {
    if (line.startsWith("+++ ")) file = line.slice("+++ b/".length);
    const hunk = /^@@ -\S+ \+(\d+)(?:,(\d+))? @@/.exec(line);
    if (!hunk) continue;
    const start = Number(hunk[1]);
    const count = Number(hunk[2] ?? 1);
    // A count of 0 is a hunk that only deletes lines.
    if (count > 0) ranges.set(file, [...(ranges.get(file) ?? []), `${start}-${start + count - 1}`]);
  }
  const untracked = git("ls-files", "--others", "--exclude-standard");
  return [
    ...[...ranges].map(([name, lines]) => ({ file: name, lines })),
    ...untracked.map((name) => ({ file: name, lines: null })),
  ];
};

const filesIn = (path: string): string[] =>
  statSync(resolve(UI, path)).isDirectory()
    ? readdirSync(resolve(UI, path)).flatMap((name) => filesIn(join(path, name)))
    : [relative(UI, resolve(UI, path))];

const candidates = named.length > 0 ? named.flatMap(filesIn).map((file) => ({ file, lines: null })) : changedTargets();
const targets = candidates.filter(({ file }) => isMutated(file));

if (targets.length === 0) {
  console.log("Nothing to mutate: no changed or named code in ui/src.");
  process.exit(named.length > 0 ? 1 : 0);
}
for (const { file, lines } of targets) console.log(`  ${file}${lines ? `:${lines.join(", ")}` : ""}`);

const mutate = targets.flatMap(({ file, lines }) => lines?.map((range) => `${file}:${range}`) ?? [file]);
const { status } = spawnSync("npx", ["stryker", "run", "--mutate", mutate.join(",")], { cwd: UI, stdio: "inherit" });
process.exit(status ?? 1);
