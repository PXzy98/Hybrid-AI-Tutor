import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { instructorRoutes, mockApi, renderApp } from "./helpers";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const INVITE = { expires_at: null, uses: 0, max_uses: null, created_at: "2026-12-01T00:00:00Z", expired: false, code: "JOIN-0001" };
const STUDENT = { id: 2, role: "student", status: "pending", account_id: null, username: null, display_name: null,
  email: "ana@example.test", created_at: "2026-12-01T00:00:00Z", student_id: null };
const INSTRUCTOR = { id: 1, role: "instructor", status: "active", account_id: 2, username: "ida", display_name: "Ida Instructor",
  email: "ida@example.test", created_at: "2026-12-01T00:00:00Z", student_id: null };
const SUMMARY = { "GET /courses/1/class-summary": { topic: "t", min_group: 5, suppressed: true } };

describe("Q2 a new course says what to set up", () => {
  it("lists the four steps, links each to its page and marks what is done", async () => {
    mockApi(instructorRoutes({
      ...SUMMARY,
      "GET /courses/1/modules": [],
      "GET /courses/1/materials": { index_version: 0, rebuild_job_id: null, materials: [] },
      "GET /courses/1/members": [INSTRUCTOR],
      "GET /courses/1/invite": INVITE,
    }));
    renderApp("/courses/1/overview");
    const card = (await screen.findByRole("heading", { name: "Set up this course" })).closest("[data-slot=card]") as HTMLElement;
    const steps = within(card).getAllByRole("listitem");
    expect(steps.map((s) => s.textContent)).toEqual([
      "1. Add a module(to do)", "2. Upload course material(to do)", "3. Import the class list(to do)",
      "4. Create an invitation code and send the join link(done)",
    ]);
    expect(within(card).getByRole("link", { name: "1. Add a module" })).toHaveAttribute("href", "/courses/1/content");
    expect(within(card).getByRole("link", { name: "2. Upload course material" })).toHaveAttribute("href", "/courses/1/materials");
    expect(within(card).getByRole("link", { name: "3. Import the class list" })).toHaveAttribute("href", "/courses/1/members");
  });

  it("disappears once every step is done", async () => {
    mockApi(instructorRoutes({
      ...SUMMARY,
      "GET /courses/1/materials": { index_version: 1, rebuild_job_id: null, materials: [{ id: 1, module_id: null, filename: "a.md", size_bytes: 9, scan_status: "clean", uploaded_at: "2026-12-01T00:00:00Z" }] },
      "GET /courses/1/members": [INSTRUCTOR, STUDENT],
      "GET /courses/1/invite": INVITE,
    }));
    renderApp("/courses/1/overview");
    expect(await screen.findByText(/Fewer than 5 students have a learning profile/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Set up this course" })).not.toBeInTheDocument();
  });

  it("is in French in the French interface", async () => {
    mockApi(instructorRoutes({
      ...SUMMARY,
      "GET /courses/1/modules": [],
      "GET /courses/1/materials": { index_version: 0, rebuild_job_id: null, materials: [] },
      "GET /courses/1/members": [INSTRUCTOR],
      "GET /courses/1/invite": null,
    }));
    renderApp("/courses/1/overview", "fr");
    expect(await screen.findByRole("heading", { name: "Préparer ce cours" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "3. Importer la liste de classe" })).toBeInTheDocument();
  });
});

describe("Q2 the new course dialog names the course types", () => {
  it("shows a name for each type, keeps the id of an unknown one and says the type is final", async () => {
    const calls = mockApi(instructorRoutes({
      "GET /course-types": ["general", "medical_science", "future_type"],
      "POST /courses": { id: 7, code: "C1", title: "T", term_label: "", course_type: "medical_science", visibility_mode: "A", status: "active", my_role: "instructor" },
    }));
    renderApp("/courses");
    const user = userEvent.setup();
    await user.click((await screen.findAllByRole("button", { name: "New course" }))[0]);
    const select = await screen.findByLabelText("Course type");
    await within(select).findByRole("option", { name: "Medical science (health rules)" });
    expect(within(select).getAllByRole("option").map((o) => o.textContent)).toEqual(["General", "Medical science (health rules)", "future_type"]);
    expect(select).toHaveAccessibleDescription(/cannot be changed after the course is created/);
    await user.type(screen.getByLabelText("Course code"), "C1");
    await user.type(screen.getByLabelText("Title"), "T");
    await user.selectOptions(select, "medical_science");
    await user.click(screen.getByRole("button", { name: "Create course" }));
    await vi.waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/courses")?.body).toMatchObject({ course_type: "medical_science" }));
  });
});

describe("Q2 the invitation card", () => {
  it("says the class list comes first and copies the join link with the code", async () => {
    mockApi(instructorRoutes({ "GET /courses/1/members": [INSTRUCTOR], "GET /courses/1/invite": INVITE }));
    renderApp("/courses/1/members");
    const user = userEvent.setup();  // installs its own clipboard: spy on it afterwards
    const writeText = vi.spyOn(navigator.clipboard, "writeText");
    expect(await screen.findByText(/Only e-mail addresses on the class list can join/)).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "Copy the join link" }));
    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/join?code=JOIN-0001`);
    expect(await screen.findByText(/Join link copied/)).toBeInTheDocument();
  });
});
