import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { instructorRoutes, mockApi, renderApp, studentRoutes } from "./helpers";

// Findings of the browser acceptance test of 2026-12-07 on the student's pages and the end of term
// (M-7, m-10, m-14).
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe("diagnostic options in a random order (M-7)", () => {
  it("letters the options as shown and sends the stored letter", async () => {
    const path = "/courses/1/onboarding";
    const calls = mockApi(studentRoutes({
      [`GET ${path}`]: { module_id: null, consent_text: "The tutor keeps a learning profile.", consent_given: true,
        preference_questions: [], diagnostic: [
          { id: "C.1-q1", kc_id: "C.1", stem: "What is the unit of voltage?", options: { A: "Volt", B: "Watt", C: "Ohm" } },
        ] },
      [`POST ${path}`]: { personalized: true, kcs: [], modules: [] },
    }));
    renderApp("/courses/1/start");
    const user = userEvent.setup();
    const radios = await screen.findAllByRole("radio", { name: /Volt|Watt|Ohm/ });
    // the order is random (shuffleOptions is tested in CheckCard.test.tsx); the letters follow the shown order
    expect(radios.map((r) => r.closest("label")!.textContent!.slice(0, 2))).toEqual(["A.", "B.", "C."]);
    await user.click(screen.getByRole("radio", { name: /Volt/ }));
    await user.click(screen.getByRole("button", { name: "Save and start" }));
    await waitFor(() => expect(calls.some((c) => c.path === path && c.method === "POST")).toBe(true));
    expect(calls.find((c) => c.path === path && c.method === "POST")?.body).toMatchObject({
      answers: [{ item_id: "C.1-q1", choice: "A" }] });
  });
});

describe("topics with no evidence (m-10)", () => {
  it("says not assessed and offers no other explanation for them", async () => {
    const circuits = { module_id: 10, code: "circuits", title: "Circuits", misconceptions: [], kcs: [
      { kc_id: "C.1", name: "Ohm's law", band: "basic" }, { kc_id: "C.2", name: "Power", band: "not_assessed" }] };
    mockApi(studentRoutes({
      "GET /courses/1/me/profile": { personalized: true, modules: [circuits],
        visibility: { mode: "A", acknowledged: false, opted_out: false, visible_to_instructor: false } },
      "GET /me/answer-instruction": { text: "" },
    }));
    renderApp("/courses/1/progress");
    const module = await screen.findByRole("region", { name: "Circuits" });
    const power = within(module).getByText("Power").closest("li")!;
    expect(within(power).getByText("not assessed")).toBeInTheDocument();
    expect(within(power).queryByRole("link")).toBeNull();
    expect(within(module).getByRole("link", { name: /Ohm's law/ })).toBeInTheDocument();
  });
});

describe("the end of term names the final export (m-14)", () => {
  it("shows the final export's own download time, not the preview's", async () => {
    mockApi(instructorRoutes({
      "POST /courses/1/exports": { export_id: "exp-0", expires_at: "2026-12-10T04:58:00Z", students_exported: 2 },
      "POST /courses/1/end-term": { export_id: "exp-1", expires_at: "2026-12-11T09:30:00Z", students_removed: 3, students_exported: 3, deleted: {} },
    }));
    renderApp("/courses/1/endterm");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Create an export" }));
    expect(await screen.findByText(/^This preview export can be downloaded until/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "End the term…" }));
    await user.type(screen.getByLabelText("Type ECE 1000 to confirm"), "ECE 1000");
    await user.click(screen.getByRole("button", { name: "Export and delete" }));
    const final = await screen.findByText(/^The final export, taken when the term ended, can be downloaded until/);
    expect(final.textContent).toContain(new Date("2026-12-11T09:30:00Z").toLocaleString("en-CA", { dateStyle: "short", timeStyle: "short" }));
    expect(screen.queryByText(/preview export/)).toBeNull();
  });
});
