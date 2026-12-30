import { MantineProvider } from "@mantine/core";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FeedbackButton } from "./FeedbackButton";

const ISSUE_URL = "https://github.com/owner/repo/issues/7";
const fetchMock = vi.fn<typeof fetch>();

const openModal = async () => {
  render(
    <MantineProvider>
      <FeedbackButton />
    </MantineProvider>,
  );
  await userEvent.click(screen.getByRole("button", { name: "Send feedback" }));
  return within(await screen.findByRole("dialog", { name: "Send feedback" }));
};

const fillAndSend = async () => {
  const modal = await openModal();
  await userEvent.type(modal.getByRole("textbox", { name: /Title/ }), "Map is blank");
  await userEvent.type(modal.getByRole("textbox", { name: /What happened/ }), "No tiles.");
  await userEvent.click(modal.getByRole("button", { name: "Send feedback" }));
  return modal;
};

const expectFormKept = (modal: Awaited<ReturnType<typeof openModal>>) => {
  expect(modal.getByRole<HTMLInputElement>("textbox", { name: /Title/ }).value).toBe("Map is blank");
  expect(modal.getByRole<HTMLTextAreaElement>("textbox", { name: /What happened/ }).value).toBe("No tiles.");
  expect(modal.getByRole<HTMLButtonElement>("button", { name: "Send feedback" }).disabled).toBe(false);
};

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  window.history.replaceState(null, "", "/about?token=secret");
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

describe("the feedback modal", () => {
  it("sends the report with the page path only, then links the issue", async () => {
    fetchMock.mockResolvedValue(Response.json({ issueUrl: ISSUE_URL }, { status: 201 }));
    const modal = await fillAndSend();

    const link = await modal.findByRole("link", { name: "View the issue" });
    expect(link.getAttribute("href")).toBe(ISSUE_URL);
    expect(modal.getByRole("status").textContent).toBe("Thanks, feedback sent. View the issue");
    expect(modal.queryByRole("textbox")).toBeNull();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/feedback");
    expect(init).toMatchObject({ method: "POST", headers: { "Content-Type": "application/json" } });
    expect(JSON.parse(init!.body as string)).toEqual({
      title: "Map is blank",
      description: "No tiles.",
      page: "/about",
    });
  });

  it("turns the button off while it sends", async () => {
    fetchMock.mockReturnValue(new Promise(() => {}));
    const modal = await fillAndSend();
    expect(modal.getByRole<HTMLButtonElement>("button", { name: "Sending…" }).disabled).toBe(true);
  });

  it("shows the API's error, keeps the text, and clears the error on a retry", async () => {
    fetchMock.mockResolvedValueOnce(Response.json({ error: "Too many reports. Try again later." }, { status: 429 }));
    const modal = await fillAndSend();
    expect((await modal.findByRole("alert")).textContent).toBe("Too many reports. Try again later.");
    expectFormKept(modal);

    fetchMock.mockReturnValue(new Promise(() => {}));
    await userEvent.click(modal.getByRole("button", { name: "Send feedback" }));
    expect(modal.queryByRole("alert")).toBeNull();
  });

  it.each([
    ["the API is down", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["the proxy answers without JSON", () => Promise.resolve(new Response("", { status: 500 }))],
    ["the error has no message", () => Promise.resolve(Response.json({}, { status: 500 }))],
    ["a failure carries a link", () => Promise.resolve(Response.json({ issueUrl: ISSUE_URL }, { status: 502 }))],
  ])("says it could not send, and keeps the text, when %s", async (_, answer) => {
    fetchMock.mockImplementation(answer);
    const modal = await fillAndSend();
    expect((await modal.findByRole("alert")).textContent).toBe("Could not send feedback. Try again.");
    expectFormKept(modal);
  });

  it("does not reload the page on submit", async () => {
    fetchMock.mockReturnValue(new Promise(() => {}));
    const modal = await openModal();
    // fireEvent returns false when the handler prevented the browser's own submit.
    expect(fireEvent.submit(modal.getByRole("textbox", { name: /Title/ }).closest("form")!)).toBe(false);
  });

  it("closes with the close button", async () => {
    const modal = await openModal();
    await userEvent.click(modal.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("closes with Escape and starts fresh when opened again", async () => {
    const modal = await openModal();
    await userEvent.type(modal.getByRole("textbox", { name: /Title/ }), "Half a thought");
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());

    await userEvent.click(screen.getByRole("button", { name: "Send feedback" }));
    expect((await screen.findByRole<HTMLInputElement>("textbox", { name: /Title/ })).value).toBe("");
  });
});
