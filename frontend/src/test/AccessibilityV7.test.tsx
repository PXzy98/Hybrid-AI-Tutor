import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RoutingProgress as Progress } from "../api/askStream";
import RoutingProgress, { type RoutingTrace } from "../components/RoutingProgress";
import { I18nProvider } from "../i18n";
import { instructorRoutes, mockApi, reply, renderApp, studentRoutes } from "./helpers";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

// Q4 (v6 plan): axe on the parts added in v5 to v7 that Accessibility.test.tsx does not cover. Colour contrast needs
// a real layout engine and is checked by script (docs/ACCESSIBILITY.md). Fictional data only.
async function violations(container: HTMLElement) {
  const results = await axe(container, { rules: { "color-contrast": { enabled: false } } });
  return results.violations.filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(" ")).join(" | ")})`);
}

const at = (day: string) => `2026-11-${day}T15:00:00Z`;
const note = (id: number, title: string, day: string, pinned = false) =>
  ({ id, title, body: `Details of ${title.toLowerCase()}.`, pinned, created_at: at(day), updated_at: at(day) });
const NOTES = [note(3, "Final exam information", "10", true), note(2, "Midterm review session", "18")];

const answer = {
  session_id: "c-1", conversation_id: "c-1", answer: "Voltage is current times resistance.", model_used: "local-model",
  route_target: "local", sources: [{ title: "Lecture 1, slide 4", source: "lecture1.pdf", kc_ids: [] }], checks: [], warnings: [],
  timings_ms: {}, routing_progress: [], routing_details: null,
};
const sse = (...frames: [string, unknown][]) =>
  new Response(frames.map(([k, d]) => `event: ${k}\ndata: ${JSON.stringify(d)}\n\n`).join(""),
    { headers: { "Content-Type": "text/event-stream" } });

describe("axe on the v5 to v7 parts: no serious or critical violations", () => {
  it("announcements for students and for instructors (V20)", async () => {
    mockApi(studentRoutes({ "GET /courses/1/announcements": NOTES }));
    const student = renderApp("/courses/1/announcements");
    expect((await screen.findAllByText("Midterm review session")).length).toBeGreaterThan(0);
    expect(await violations(student.container)).toEqual([]);
    student.unmount();

    mockApi(instructorRoutes({ "GET /courses/1/announcements": NOTES }));
    const staff = renderApp("/courses/1/announcements");
    expect((await screen.findAllByText("Midterm review session")).length).toBeGreaterThan(0);
    expect(await violations(staff.container)).toEqual([]);
  });

  it("class overview with hidden small groups (V2, Y3)", async () => {
    mockApi(instructorRoutes({
      "GET /courses/1/statistics": {
        min_group: 5, students_enrolled: 8, active_students: 6, active_students_7d: 6, questions_total: 120,
        questions_7d: 42, local_share: 0.75, weeks: [{ week_start: "2026-11-16", questions: 42, students: 6 }],
        modules: [{ module_id: null, title: "", questions: null }, { module_id: 10, title: "Ohm's law", questions: 37 }],
        quizzes: [{ quiz_id: 4, title: "Week 1 check", attempts: 6, mean_score: 0.6 },
          { quiz_id: 5, title: "Week 2 check", attempts: null, mean_score: null }],
      },
      "GET /courses/1/insights": { min_group: 5, suppressed: true, kc_question_counts: [], misconception_counts: [] },
    }));
    const { container } = renderApp("/courses/1/overview");
    await screen.findByLabelText("Use of the tutor");
    expect(await violations(container)).toEqual([]);
  });

  it("AI assistant with the draft kinds as cards and a draft in the list (Y6)", async () => {
    mockApi(instructorRoutes({
      "GET /courses/1/ai/drafts": [{ id: 7, kind: "kcs", module_id: null, status: "draft", created_at: "", updated_at: "" }],
    }));
    const { container } = renderApp("/courses/1/ai");
    await screen.findByRole("button", { name: "Draft with AI" });
    expect(await violations(container)).toEqual([]);
  });

  it("join page with the brand panel (Y5)", async () => {
    mockApi({ "GET /auth/me": () => reply({ detail: "no", code: "forbidden" }, 401) });
    const { container } = renderApp("/join");
    await screen.findByLabelText("Invitation code");
    expect(await violations(container)).toEqual([]);
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it("the high-volume message after a wait for a model slot (X7)", async () => {
    mockApi(studentRoutes({
      "POST /courses/1/ask/stream": () => sse(["queued", { waiting: true }],
        ["error", { detail: "Many students ...", busy: true }], ["done", {}]),
    }));
    const { container } = renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Many students were asking at the same time");
    expect(await violations(container)).toEqual([]);
  });

  it("an answer with its sources and model badge (Y1)", async () => {
    mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["result", answer], ["done", {}]) }));
    const { container } = renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "What is Ohm's law?");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    expect(await violations(container)).toEqual([]);
  });

  it("routing steps with the privacy step that kept a question local (X3)", async () => {
    const step = (stage: string): Progress => ({ stage, status: "completed", detail: "", duration_ms: 3, elapsed_ms: 10 });
    const trace: RoutingTrace = { id: "t", method: "lr", visible: true, running: false, startedAt: 0, finishedAt: 20,
      events: [step("retrieval"), step("decision"), step("generation")], privacyKeptLocal: true, answeredBy: "local" };
    const { container } = render(<I18nProvider lang="en"><main><RoutingProgress trace={trace} /></main></I18nProvider>);
    const user = userEvent.setup();
    const toggle = screen.queryByRole("button", { name: /Routing steps/ });
    if (toggle) await user.click(toggle);
    expect(await violations(container)).toEqual([]);
  });
});

describe("keyboard only (Q4)", () => {
  it("asks a question with the keyboard: focus the box, type, Enter sends", async () => {
    const calls = mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["result", answer], ["done", {}]) }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    const box = await screen.findByLabelText("Your question");
    box.focus();
    await user.keyboard("What is Ohm's law?{Enter}");
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    expect(calls.some((c) => c.path === "/courses/1/ask/stream")).toBe(true);
  });

  it("answers a quiz with the keyboard: Space selects an option, Enter submits", async () => {
    const calls = mockApi(studentRoutes({
      "GET /courses/1/quizzes": [{ id: 3, title: "Week 1 check", module_id: null, kind: "practice", open: true,
        opens_at: null, closes_at: null, attempt: null,
        questions: [{ kind: "mcq", stem: "Unit of resistance?", options: ["Ohm", "Volt"] }] }],
      "POST /courses/1/quizzes/3/attempt": { score: 1, total: 1, submitted_at: "2026-11-10T00:00:00Z",
        results: [{ correct: true, chosen: 0, answer: 0, explanation: "Resistance is measured in ohms." }] },
    }));
    renderApp("/courses/1/quizzes");
    const user = userEvent.setup();
    const ohm = await screen.findByLabelText("Ohm");
    ohm.focus();
    await user.keyboard(" ");
    expect(ohm).toBeChecked();
    const submit = screen.getByRole("button", { name: "Submit answers" });
    expect(submit).toBeEnabled();
    submit.focus();
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("status")).toHaveTextContent("Score: 1 / 1");
    expect(calls.find((c) => c.path === "/courses/1/quizzes/3/attempt")!.body).toEqual({ answers: [0] });
  });
});
