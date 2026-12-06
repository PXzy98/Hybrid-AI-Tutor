import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { mockApi, renderApp, studentRoutes } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

const circuits = { module_id: 10, code: "circuits", title: "Circuits", misconceptions: [],
  kcs: [{ kc_id: "C.1", name: "Ohm's law", band: "advanced" }] };
const signals = { module_id: 11, code: "signals", title: "Signals", misconceptions: [],
  kcs: [{ kc_id: "S.1", name: "Sampling", band: "basic" }] };

describe("course learning profile", () => {
  it("runs one course diagnostic and groups the results by module", async () => {
    const path = "/courses/1/onboarding";
    const calls = mockApi(studentRoutes({
      [`GET ${path}`]: { module_id: null, consent_text: "The tutor keeps a learning profile.", consent_given: null,
        preference_questions: [], diagnostic: [
          { id: "C.1-q1", kc_id: "C.1", stem: "What is the unit of voltage?", options: { A: "Volt", B: "Watt" } },
          { id: "S.1-q1", kc_id: "S.1", stem: "Which interval has a higher sampling rate?", options: { A: "Longer", B: "Shorter" } },
        ] },
      [`POST ${path}`]: { personalized: true, kcs: [...circuits.kcs, ...signals.kcs], modules: [circuits, signals] },
    }));
    const user = userEvent.setup();
    renderApp("/courses/1/start");

    await user.click(await screen.findByRole("checkbox", { name: /I agree/ }));
    expect(screen.queryByRole("combobox", { name: /module/i })).toBeNull();
    await user.click(screen.getByRole("radio", { name: /Volt/ }));
    await user.click(screen.getByRole("radio", { name: /Shorter/ }));
    await user.click(screen.getByRole("button", { name: "Save and start" }));

    const circuitsResult = await screen.findByRole("region", { name: "Circuits" });
    const signalsResult = screen.getByRole("region", { name: "Signals" });
    expect(within(circuitsResult).getByText("Ohm's law")).toBeInTheDocument();
    expect(within(signalsResult).getByText("Sampling")).toBeInTheDocument();
    expect(calls.filter((c) => c.path === path && c.method === "GET").map((c) => c.query.has("module_id"))).toEqual([false]);
    expect(calls.find((c) => c.path === path && c.method === "POST")?.body).toEqual({
      consent: true, preferences: {}, answers: [{ item_id: "C.1-q1", choice: "A" }, { item_id: "S.1-q1", choice: "B" }],
    });
  });

  it("shows the course summary above the module details", async () => {
    mockApi(studentRoutes({
      "GET /courses/1/me/profile": { personalized: true,
        course_summary: { overall_band: "intermediate", strongest: circuits.kcs, weakest: signals.kcs,
          open_misconceptions: 1, assessed_kcs: 2, total_kcs: 3 },
        modules: [circuits, signals], visibility: { mode: "A", acknowledged: false, opted_out: false, visible_to_instructor: false } },
      "GET /me/answer-instruction": { text: "" },
    }));
    renderApp("/courses/1/progress");

    const summary = await screen.findByRole("region", { name: "Course summary" });
    expect(within(summary).getByRole("heading", { level: 3 })).toHaveTextContent("Course summary");
    expect(within(summary).getByText("Overall level")).toBeInTheDocument();
    expect(within(summary).getByText("intermediate")).toBeInTheDocument();
    expect(within(summary).getByText("Open misconceptions")).toBeInTheDocument();
    expect(within(summary).getByText("1", { selector: "dd" })).toBeInTheDocument();
    expect(within(summary).getByText("2 of 3 topics assessed")).toBeInTheDocument();
    expect(within(summary).getByRole("heading", { name: "Strongest topics" })).toBeInTheDocument();
    expect(within(summary).getByRole("heading", { name: "Weakest topics" })).toBeInTheDocument();
    const [strongest, weakest] = within(summary).getAllByRole("listitem");
    expect(strongest).toHaveTextContent("Ohm's law");
    expect(within(strongest).getByText("advanced")).toBeInTheDocument();
    expect(weakest).toHaveTextContent("Sampling");
    expect(within(weakest).getByText("basic")).toBeInTheDocument();
    const module = screen.getByRole("region", { name: "Signals" });
    expect(summary.compareDocumentPosition(module) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(module).getByRole("link", { name: /explain.*sampling/i })).toBeInTheDocument();
  });
});
