import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { quizOption } from "../components/common";
import { Table, TableBody, TableCell, TableRow } from "../components/ui/table";
import { formatNumber } from "../lib/format";
import { afterLogin } from "../pages/Login";
import { COURSE, ME_INSTRUCTOR, ME_STUDENT, instructorRoutes, mockApi, renderApp, reply, studentRoutes } from "./helpers";

// Minor findings of the browser acceptance test of 2026-12-07 (m-13, m-17 to m-21, m-30).
afterEach(() => vi.unstubAllGlobals());

describe("titles and named tables (m-17, m-18)", () => {
  it("/admin sets its title also for a non-admin, who sees the refusal", async () => {
    mockApi(instructorRoutes());
    renderApp("/admin");
    expect(await screen.findByRole("alert")).toHaveTextContent("Only administrators can open this page.");
    await waitFor(() => expect(document.title).toBe("System administration · ScholarMind AI"));
  });

  it("a table given an aria-label names its focusable scroll box", () => {
    render(<Table aria-label="Use per course"><TableBody><TableRow><TableCell>1</TableCell></TableRow></TableBody></Table>);
    const region = screen.getByRole("region", { name: "Use per course" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(region.querySelector("table")).not.toHaveAttribute("aria-label");
  });
});

describe("French interface (m-19)", () => {
  it("translates the refused join", async () => {
    mockApi({
      "GET /auth/me": () => reply({ detail: "no", code: "unauthenticated" }, 401),
      "POST /auth/join": () => reply({ detail: "the invitation code is invalid or expired, or this e-mail is not on the course list", code: "invalid" }, 400),
    });
    renderApp("/join?code=ABC", "fr");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Adresse courriel"), "sam@example.org");
    await user.type(screen.getByLabelText("Votre nom"), "Sam");
    await user.type(screen.getByLabelText("Choisissez un mot de passe"), "a-long-password-1");
    await user.click(screen.getByRole("button", { name: "Rejoindre" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Le code d’invitation est invalide ou expiré");
  });

  it("shows true/false options and numbers in French", () => {
    const t = (k: string) => ({ "quiz.true": "Vrai", "quiz.false": "Faux" })[k] ?? k;
    const q = { kind: "true_false", options: ["True", "False"] };
    expect([quizOption(q, 0, t as never), quizOption(q, 1, t as never)]).toEqual(["Vrai", "Faux"]);
    expect(quizOption({ kind: "mcq", options: ["Ohm", "Watt"] }, 1, t as never)).toBe("Watt");
    expect(formatNumber(12.5, 1, "fr")).toBe("12,5");
    expect(formatNumber(0.412, 3, "en")).toBe("0.412");
  });

  it("a student answers a true/false quiz in French", async () => {
    mockApi(studentRoutes({
      "GET /courses/1/quizzes": [{ id: 3, title: "Quiz 1", module_id: 10, kind: "practice", open: true, opens_at: null, closes_at: null,
        questions: [{ kind: "true_false", stem: "Un courant est mesuré en ampères.", options: ["True", "False"] }], attempt: null }],
    }));
    renderApp("/courses/1/quizzes", "fr");
    expect(await screen.findByRole("radio", { name: "Vrai" }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Faux" })).toBeInTheDocument();
  });
});

describe("student quizzes (m-13)", () => {
  it("does not list a closed quiz the student did not answer; an answered one and one not open yet stay", async () => {
    const base = { module_id: 10, kind: "practice", open: false, opens_at: null, questions: [], attempt: null };
    mockApi(studentRoutes({
      "GET /courses/1/quizzes": [
        { ...base, id: 1, title: "Closed, not answered", closes_at: "2026-01-01T00:00:00Z" },
        { ...base, id: 2, title: "Closed, answered", closes_at: "2026-01-01T00:00:00Z", attempt: { score: 1, total: 1, results: [] } },
        { ...base, id: 3, title: "Not open yet", opens_at: "2099-01-01T00:00:00Z", closes_at: "2099-02-01T00:00:00Z" },
      ],
    }));
    renderApp("/courses/1/quizzes");
    expect(await screen.findByText("Closed, answered", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText("Not open yet")).toBeInTheDocument();
    expect(screen.queryByText("Closed, not answered")).not.toBeInTheDocument();
  });
});

describe("keyboard focus after saving course settings (m-20)", () => {
  it("goes back to the save button when the form is rebuilt with the new version", async () => {
    mockApi(instructorRoutes({
      "GET /courses/1/settings": { values: { visibility_mode: "B", local_only: false, routing_preference: "default", show_routing_progress: true }, version: 1 },
      "GET /courses/1/model-endpoints": [],
      "PUT /courses/1/settings": (c: { body: { values: unknown } }) => ({ values: c.body.values, version: 2 }),
    }));
    renderApp("/courses/1/settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Save settings" }, { timeout: 5000 }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole("button", { name: "Save settings" })));
  });
});

describe("an instructor with no course (m-21)", () => {
  it("is told to create a course, not to join one with a code", async () => {
    mockApi({ "GET /auth/me": ME_INSTRUCTOR, "GET /courses": [] });
    renderApp("/courses");
    const empty = await screen.findByText(/Create a course with New course/);
    expect(empty).toBeInTheDocument();
    expect(screen.queryByText(/invitation code your instructor gave you/)).not.toBeInTheDocument();
  });

  it("a student still gets the join hint", async () => {
    mockApi({ "GET /auth/me": ME_STUDENT, "GET /courses": [] });
    renderApp("/courses");
    expect(await screen.findByText(/invitation code your instructor gave you/)).toBeInTheDocument();
  });
});

describe("login from a deep link (m-30)", () => {
  it("returns to the page that was asked for", async () => {
    let me: unknown = null;
    mockApi({
      "GET /auth/me": () => (me ? reply(me) : reply({ detail: "no", code: "unauthenticated" }, 401)),
      "POST /auth/login": () => { me = { ...ME_STUDENT }; return reply(me); },
      "GET /courses": [COURSE],
      "GET /courses/1/modules": [],
      "GET /courses/1/conversations": [],
      "GET /courses/1/quizzes": [],
    });
    renderApp("/courses/1/quizzes");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username or e-mail"), "sam");
    await user.type(screen.getByLabelText("Password"), "a-long-password-1");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    await waitFor(() => expect(document.title).toBe("Quizzes · ECE 1000 · ScholarMind AI"), { timeout: 5000 });
  });

  it("only goes to pages of this app", () => {
    expect(afterLogin({ from: "/courses/1/chat?c=2" })).toBe("/courses/1/chat?c=2");
    expect(afterLogin({ from: "//evil.example/x" })).toBe("/courses");
    expect(afterLogin({ from: "https://evil.example" })).toBe("/courses");
    expect(afterLogin({ from: "/login" })).toBe("/courses");
    expect(afterLogin(null)).toBe("/courses");
  });
});
