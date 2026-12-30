import { MantineProvider } from "@mantine/core";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

const demo = vi.hoisted(() => ({ on: false }));
vi.mock("./demo", async (original) => ({
  ...(await original<typeof import("./demo")>()),
  get DEMO() {
    return demo.on;
  },
}));

const renderHeader = () => {
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={["/about"]}>
        <App />
      </MemoryRouter>
    </MantineProvider>,
  );
  return within(screen.getByRole("banner"));
};

afterEach(() => {
  cleanup();
  demo.on = false;
});

describe("the header", () => {
  it("links every page and offers feedback", () => {
    const header = renderHeader();
    expect(header.getAllByRole("link").map((link) => link.textContent)).toEqual(["Ask", "Evals", "About"]);
    expect(header.getByRole("button", { name: "Send feedback" })).toBeTruthy();
  });

  it("offers no feedback in the demo, which has no API", () => {
    demo.on = true;
    expect(renderHeader().queryByRole("button", { name: "Send feedback" })).toBeNull();
  });
});
