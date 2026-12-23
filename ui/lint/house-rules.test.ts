import { RuleTester } from "oxlint/plugins-dev";
import { describe, it } from "vitest";
import house from "./house-rules.js";

RuleTester.describe = describe;
RuleTester.it = it;

const tester = new RuleTester({ languageOptions: { parserOptions: { lang: "ts" } } });

tester.run("types-at-top", house.rules["types-at-top"], {
  valid: [
    'import a from "a"; interface A {} export type B = string; const c = 1;',
    'export { a } from "a"; type B = string;',
  ],
  invalid: [
    { code: "const c = 1; interface A {}", errors: 1 },
    { code: "const c = 1; export type B = string;", errors: 1 },
    { code: "const f = () => { type B = string; };", errors: 1 },
  ],
});

tester.run("no-function-expression", house.rules["no-function-expression"], {
  valid: ["const f = () => 1;", "class A { m() {} }", "const o = { m() {}, get x() { return 1; } };", "const g = function* () {};"],
  invalid: [
    { code: "const f = function () {};", errors: 1 },
    { code: "const o = { m: function () {} };", errors: 1 },
  ],
});

tester.run("no-unknown", house.rules["no-unknown"], {
  valid: [
    "p.catch((error: unknown) => {});",
    "p.then(() => {}, (error: unknown) => {});",
    "try {} catch (error: unknown) {}",
  ],
  invalid: [
    { code: "const a: unknown = 1;", errors: 1 },
    { code: "type A = Record<string, unknown>;", errors: 1 },
    { code: "const f = (a: unknown) => a;", errors: 1 },
  ],
});
