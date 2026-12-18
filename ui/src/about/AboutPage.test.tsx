import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { App } from "../App";
import plan from "../../../PLAN.md?raw";

function renderAt(path: string) {
  const html = renderToStaticMarkup(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </MantineProvider>,
  );
  const doc = new DOMParser().parseFromString(html, "text/html");
  return doc.querySelector("main")!;
}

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
    const quote = plan.match(/Its 86% means: [^.]+\./)![0];
    const text = renderAt("/about").textContent!;

    expect(text).toContain(quote);
    expect(text).not.toMatch(/86% accura/i);
  });
});
