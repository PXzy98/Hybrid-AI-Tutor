import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { instructorRoutes, mockApi, renderApp, reply } from "./helpers";

/** Presses the action of the confirmation dialog that opened last (ACC m-12). */
async function confirmAction(user: ReturnType<typeof userEvent.setup>, name: string) {
  const dialogs = await screen.findAllByRole("dialog");
  await user.click(within(dialogs[dialogs.length - 1]).getByRole("button", { name }));
}


afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

// Acceptance B-1, M-4, M-5: imported drafts are reviewed, published (one or many) and tagged on Course content.
const MODULES = [{ id: 10, code: "M1", title: "Circuits", position: 0, guideline: "" }, { id: 11, code: "M2", title: "Signals", position: 1, guideline: "" }];
const KCS = [
  { id: 5, module_id: 10, code: "K1", name: "Resistance", definition: "", difficulty: "basic", status: "active", prerequisite_ids: [] },
  { id: 6, module_id: 11, code: "K2", name: "Sampling", definition: "", difficulty: "basic", status: "active", prerequisite_ids: [] },
];
const opts = (a: string, b: string, c: string, d: string) => ({
  A: { text: a, misconception: null }, B: { text: b, misconception: null }, C: { text: c, misconception: null }, D: { text: d, misconception: null } });
const ITEMS = [
  { id: 1, kc_id: 5, code: "K1-q1", level: "basic", stem: "What is resistance measured in?", answer: "B", explanation: "The unit is the ohm.", status: "draft",
    options: opts("Volts", "Ohms", "Amperes", "Watts") },
  { id: 2, kc_id: 6, code: "K2-q1", level: "intermediate", stem: "What is the Nyquist rate?", answer: "C", explanation: "", status: "draft",
    options: opts("The signal's bandwidth", "Half the bandwidth", "Twice the highest frequency", "The clock rate") },
  { id: 3, kc_id: 5, code: "K1-q2", level: "basic", stem: "Which law links voltage and current?", answer: "A", explanation: "", status: "active",
    options: opts("Ohm's law", "Snell's law", "Hooke's law", "Boyle's law") },
];
const MISCONCEPTIONS = [{ id: 1, kc_id: 5, code: "MC-volt", statement: "Resistance is measured in volts.", correction: "It is measured in ohms.", status: "active" }];

const routes = (extra: Record<string, unknown> = {}) => instructorRoutes({
  "GET /courses/1/modules": MODULES,
  "GET /courses/1/kcs": KCS,
  "GET /courses/1/check-items": ITEMS,
  "GET /courses/1/misconceptions": MISCONCEPTIONS,
  ...extra,
});

describe("reviewing and publishing check items", () => {
  it("lists the drafts first with their answer, level and KC, and publishes one", async () => {
    const calls = mockApi(routes({ "PATCH /courses/1/check-items/1": { ...ITEMS[0], status: "active" } }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    expect(await screen.findByText("2 drafts wait for your review. Students see published (active) items only.")).toBeInTheDocument();
    expect(screen.getByText("2 of 3 shown")).toBeInTheDocument();
    expect(screen.queryByText("Which law links voltage and current?")).not.toBeInTheDocument();
    expect(screen.getByText("Answer B")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Publish K1-q1: What is resistance measured in?" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ status: "active" }));
    expect(await screen.findByText("Published: 1. Students now see these items.")).toBeInTheDocument();
  }, 15000); // the first test also loads the lazy Content page chunk

  it("publishes the selected drafts in one go", async () => {
    const calls = mockApi(routes({
      "PATCH /courses/1/check-items/1": { ...ITEMS[0], status: "active" },
      "PATCH /courses/1/check-items/2": { ...ITEMS[1], status: "active" },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Select all shown"));
    await user.click(screen.getByRole("button", { name: "Publish selected drafts (2)" }));
    await waitFor(() => expect(calls.filter((c) => c.method === "PATCH").map((c) => c.path)).toEqual(
      ["/courses/1/check-items/1", "/courses/1/check-items/2"]));
    expect(await screen.findByText("Published: 2. Students now see these items.")).toBeInTheDocument();
  });

  it("filters by module, status and text", async () => {
    mockApi(routes());
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await screen.findByText("2 of 3 shown");
    const filters = within(screen.getByRole("group", { name: "Filter check items" }));
    await user.selectOptions(filters.getByLabelText("Status"), "all");
    expect(screen.getByText("3 of 3 shown")).toBeInTheDocument();
    await user.selectOptions(filters.getByLabelText("Module"), "11");
    expect(screen.getByText("1 of 3 shown")).toBeInTheDocument();
    expect(screen.getByText("What is the Nyquist rate?")).toBeInTheDocument();
    await user.selectOptions(filters.getByLabelText("Module"), "0");
    await user.type(filters.getByLabelText("Search code or question"), "law");
    expect(screen.getByText("1 of 3 shown")).toBeInTheDocument();
    expect(screen.getByText("Which law links voltage and current?")).toBeInTheDocument();
  });

  it("reviews the items one by one with every option and the correct one marked", async () => {
    mockApi(routes());
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Review K1-q1: What is resistance measured in?" }));
    let dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Item 1 of 2 in the filtered list.");
    expect(dialog).toHaveTextContent("Ohms(correct answer)");
    expect(dialog).toHaveTextContent("The unit is the ohm.");
    expect(within(dialog).getByRole("button", { name: /Previous/ })).toBeDisabled();
    await user.click(within(dialog).getByRole("button", { name: /Next/ }));
    dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Review check item K2-q1");
    expect(dialog).toHaveTextContent("Twice the highest frequency(correct answer)");
    expect(within(dialog).getByRole("button", { name: /Next/ })).toBeDisabled();
  });

  it("goes on from where a published item was, not back to the start (review of #247)", async () => {
    const third = { ...ITEMS[1], id: 4, code: "K2-q2", stem: "What is aliasing?" };
    const items = [ITEMS[0], ITEMS[1], third, ITEMS[2]];
    let published = false;  // the list the server returns after the PATCH has B active
    mockApi(routes({
      "GET /courses/1/check-items": () => items.map((it) => (published && it.id === 2 ? { ...it, status: "active" } : it)),
      "PATCH /courses/1/check-items/2": () => { published = true; return { ...ITEMS[1], status: "active" }; },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Review K1-q1: What is resistance measured in?" }));
    let dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /Next/ }));  // skip A, on to B
    dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("Review check item K2-q1");
    await user.click(within(dialog).getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(screen.getByRole("dialog")).toHaveTextContent("No longer in the filtered list."));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: /Next/ }));
    expect(screen.getByRole("dialog")).toHaveTextContent("Review check item K2-q2");  // C, not A again
  });

  it("keeps a published item active in the dialog when retiring it fails (review of #247)", async () => {
    let published = false;
    mockApi(routes({
      "GET /courses/1/check-items": () => ITEMS.map((it) => (published && it.id === 1 ? { ...it, status: "active" } : it)),
      "PATCH /courses/1/check-items/1": (call: { body: unknown }) => {
        if ((call.body as { status: string }).status === "retired") return reply({ detail: "The server is down." }, 500);
        published = true;
        return { ...ITEMS[0], status: "active" };
      },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Review K1-q1: What is resistance measured in?" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(screen.getByRole("dialog")).toHaveTextContent("No longer in the filtered list."));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Retire" }));
    await confirmAction(user, "Retire");
    await waitFor(() => expect(screen.getAllByRole("dialog")).toHaveLength(1));
    const dialog = screen.getByRole("dialog");
    expect(await within(dialog).findByText("The server is down.")).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Retire" })).toBeInTheDocument();  // still active
  });

  it("tags a wrong option with a misconception of the item's KC and changes the level", async () => {
    const calls = mockApi(routes({ "PATCH /courses/1/check-items/1": ITEMS[0] }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Edit K1-q1: What is resistance measured in?" }));
    const dialog = await screen.findByRole("dialog");
    // the correct option (B) reveals no misconception
    expect(within(dialog).queryByLabelText("Misconception revealed by option B")).not.toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Misconception revealed by option A"), "MC-volt");
    await user.selectOptions(within(dialog).getByLabelText("Level"), "intermediate");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.find((c) => c.method === "PATCH")!.body).toEqual({
      stem: "What is resistance measured in?", explanation: "The unit is the ohm.", level: "intermediate",
      options: { A: { text: "Volts", misconception: "MC-volt" }, B: { text: "Ohms", misconception: null },
        C: { text: "Amperes", misconception: null }, D: { text: "Watts", misconception: null } },
    });
  });
});
