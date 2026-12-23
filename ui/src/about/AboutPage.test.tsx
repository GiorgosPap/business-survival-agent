import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { App } from "../App";
import plan from "../../../PLAN.md?raw";

const renderAt = (path: string) => {
  const html = renderToStaticMarkup(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </MantineProvider>,
  );
  const doc = new DOMParser().parseFromString(html, "text/html");
  const main = doc.querySelector("main");
  expect(main).not.toBeNull();
  return main as Element;
};

const headings = (main: Element) => [...main.querySelectorAll("h1, h2")].map((h) => h.textContent);

describe("the About page", () => {
  it("renders the Markdown sections as headings", () => {
    expect(headings(renderAt("/about"))).toEqual([
      "About",
      "What is predicted",
      "Leakage controls",
      "Disclosed limitations",
      "Data sources",
      "Background: the 2020 study",
    ]);
  });

  it("quotes the 2020 result as PLAN.md words it, never as accuracy", () => {
    const match = plan.match(/Its 86% means: [^.]+\./);
    expect(match, "PLAN.md no longer words the 86% result as expected").not.toBeNull();
    const text = renderAt("/about").textContent ?? "";

    expect(text).toContain(match?.[0]);
    expect(text).not.toMatch(/86% accura/i);
  });

  it("lists every data source ID that PLAN.md names", () => {
    const tableRows = plan.split("\n").filter((line) => line.startsWith("|"));
    const ids = tableRows.flatMap((row) => [...row.matchAll(/`([a-z0-9]{4}-[a-z0-9]{4})`/g)].map((m) => m[1]));
    expect(ids).toContain("m6dm-c72p");
    const text = renderAt("/about").textContent ?? "";

    for (const id of new Set(ids)) expect(text).toContain(id);
  });

  it("names the leakage controls and label check as PLAN.md states them", () => {
    const text = renderAt("/about").textContent ?? "";

    expect(text).toMatch(/Area features/);
    expect(text).toMatch(/harness binds the As-of Date/i);
    expect(text).toMatch(/the agent checked 100 Openings/);
    expect(text).not.toMatch(/by hand/);
  });
});
