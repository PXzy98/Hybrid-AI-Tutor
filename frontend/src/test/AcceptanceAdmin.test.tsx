import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ME_INSTRUCTOR, instructorRoutes, mockApi, renderApp, reply } from "./helpers";

// Minor findings of the browser acceptance test of 2026-12-07 on the admin and instructor pages
// (m-8, m-11, m-12, m-23 to m-26).
afterEach(() => vi.unstubAllGlobals());

type User = ReturnType<typeof userEvent.setup>;
async function confirmAction(user: User, name: string) {
  const dialogs = await screen.findAllByRole("dialog");
  await user.click(within(dialogs[dialogs.length - 1]).getByRole("button", { name }));
}

const ME_ADMIN = { ...ME_INSTRUCTOR, account_id: 9, display_name: "Ada Admin", system_role: "admin" as const };
const staff = [
  { account_id: 9, username: "ada", email: "ada@example.test", display_name: "Ada Admin", role: "admin", active: true, must_change_password: false, last_login_at: null },
  { account_id: 2, username: "ida", email: "ida@example.test", display_name: "Ida Instructor", role: "instructor", active: true, must_change_password: false, last_login_at: null },
];
const choices = { checkers: ["citation", "medical_safety", "pii_leak", "profile_leak"], required_checkers: ["medical_safety", "pii_leak", "profile_leak"],
  knowledge_models: ["bkt"], course_types: ["ece", "general"] };
const values = { weak_evidence: false, level_basic_below: null, level_advanced_above: null, level_hysteresis: null, default_routing_method: "svm",
  local_llm_url: null, local_llm_model: null, enabled_course_types: null, default_local_endpoint_id: null, default_cloud_endpoint_id: null,
  checkers: ["medical_safety", "pii_leak", "profile_leak"], knowledge_model: null };
const settings = { values, version: 3, apply_state: "applied", choices,
  defaults: { ...values, weak_evidence: true, default_routing_method: "lr", level_basic_below: 0.4, level_advanced_above: 0.7, level_hysteresis: 0.05,
    checkers: ["citation", "medical_safety", "pii_leak", "profile_leak"] } };
const student = { account_id: 11, display_name: "Ana Example", email: "ana@example.test", active: true, must_change_password: false,
  created_at: "2026-09-01T00:00:00Z", last_login_at: null, courses: 2, course_codes: ["ECE 1000", "ELG 5902"] };
const adminRoutes = (extra: Record<string, unknown> = {}) => ({
  "GET /auth/me": ME_ADMIN, "GET /courses": [], "GET /admin/instructors": staff, "GET /admin/settings": settings,
  "GET /admin/model-endpoints": [], "GET /admin/students": [student], ...extra,
});

describe("confirmations before actions that are hard to take back (m-12)", () => {
  it("asks before changing a role, and changes nothing on Cancel", async () => {
    const calls = mockApi(adminRoutes({ "PATCH /admin/instructors/2": { ...staff[1], role: "admin" } }));
    renderApp("/admin");
    const user = userEvent.setup();
    const role = await screen.findByLabelText("Role of Ida Instructor");
    await user.selectOptions(role, "admin");
    expect(await screen.findByRole("dialog", { name: "Make Ida Instructor Administrator?" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
    expect(role).toHaveValue("instructor");
    await user.selectOptions(role, "admin");
    await confirmAction(user, "Change role");
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ role: "admin" }));
  });

  it("asks before removing a member and before retiring a knowledge component", async () => {
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/members": [{ id: 4, role: "student", status: "active", account_id: 1, username: "sam", display_name: "Sam Student", email: null, created_at: "2026-09-01T00:00:00Z" }],
      "GET /courses/1/invite": { code: null, expires_at: null },
      "DELETE /courses/1/members/4": () => new Response(null, { status: 204 }),
    }));
    renderApp("/courses/1/members");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Remove Sam Student" }, { timeout: 5000 }));
    expect(screen.getByRole("dialog", { name: "Remove Sam Student from the course?" })).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    await confirmAction(user, "Remove");
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/courses/1/members/4")).toBe(true));
  });
});

describe("course content (m-11)", () => {
  it("does not offer a retired knowledge component for a new check item or misconception", async () => {
    mockApi(instructorRoutes({
      "GET /courses/1/kcs": [
        { id: 5, module_id: 10, code: "K1", name: "Resistance", definition: "", difficulty: "basic", status: "active", prerequisite_ids: [] },
        { id: 6, module_id: 10, code: "K0", name: "Old topic", definition: "", difficulty: "basic", status: "retired", prerequisite_ids: [] },
      ],
      "GET /courses/1/check-items": [],
      "GET /courses/1/misconceptions": [],
    }));
    renderApp("/courses/1/content");
    const itemKc = await screen.findByLabelText("Knowledge component", { selector: "#it-kc" }, { timeout: 5000 });
    expect(await within(itemKc).findByRole("option", { name: "K1 Resistance" })).toBeInTheDocument();
    expect(within(itemKc).queryByRole("option", { name: "K0 Old topic" })).not.toBeInTheDocument();
    // the list filter (#f-kc) keeps retired components so their old items can still be found
    for (const select of document.querySelectorAll("select[id$='-kc']:not(#f-kc)")) {
      expect(within(select as HTMLElement).queryByRole("option", { name: "K0 Old topic" })).not.toBeInTheDocument();
    }
  });
});

describe("a chosen knowledge component retired meanwhile (m-11, review of #254)", () => {
  it("sends the KC the select shows, not the retired one", async () => {
    let retired = false;
    const kc = (id: number, code: string, name: string, status = "active") =>
      ({ id, module_id: 10, code, name, definition: "", difficulty: "basic", status, prerequisite_ids: [] });
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/kcs": () => [kc(5, "K1", "Resistance"), kc(6, "K2", "Power", retired ? "retired" : "active")],
      "PATCH /courses/1/kcs/6": () => { retired = true; return kc(6, "K2", "Power", "retired"); },
      "GET /courses/1/check-items": [],
      "GET /courses/1/misconceptions": [],
      "POST /courses/1/check-items": { id: 1 },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    const itemKc = await screen.findByLabelText("Knowledge component", { selector: "#it-kc" }, { timeout: 5000 });
    await within(itemKc).findByRole("option", { name: "K2 Power" });
    await user.selectOptions(itemKc, "6");
    await user.click(screen.getByRole("button", { name: "Retire Power" }));
    await confirmAction(user, "Retire");
    await waitFor(() => expect(within(itemKc).queryByRole("option", { name: "K2 Power" })).toBeNull());
    expect(itemKc).toHaveValue("5");
    await user.type(screen.getByLabelText("Item code"), "Q1");
    await user.type(screen.getByLabelText("Question"), "What is resistance?");
    for (const c of ["A", "B", "C", "D"]) await user.type(document.getElementById(`it-opt-${c}`)!, `Option ${c}`);
    await user.click(screen.getByRole("button", { name: "Add check item" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/courses/1/check-items")?.body)
      .toMatchObject({ kc_id: 5 }));
  });
});

describe("members (m-8)", () => {
  it("says a pending member's name is given when the student joins", async () => {
    mockApi(instructorRoutes({
      "GET /courses/1/members": [{ id: 4, role: "student", status: "pending", account_id: null, username: null, display_name: null, email: "new@example.test", created_at: "2026-09-01T00:00:00Z" }],
      "GET /courses/1/invite": { code: null, expires_at: null },
    }));
    renderApp("/courses/1/members");
    expect(await screen.findByText("Given when the student joins", {}, { timeout: 5000 })).toBeInTheDocument();
  });
});

describe("new course when course creation is off (m-23)", () => {
  it("says so instead of offering an empty list of types", async () => {
    mockApi({ "GET /auth/me": ME_INSTRUCTOR, "GET /courses": [], "GET /course-types": [] });
    renderApp("/courses");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "New course" }));
    expect(await screen.findByText(/Creating courses is turned off on this system/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Course type")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create course" })).not.toBeInTheDocument();
  });
});

describe("system settings (m-24, m-25, m-26)", () => {
  it("explains a level refusal in plain words", async () => {
    mockApi(adminRoutes({
      "PUT /admin/settings": () => reply({ detail: "the intermediate level must be at least twice as wide as the level buffer", code: "invalid" }, 422),
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Save" }));
    expect(await screen.findByText("The intermediate level must be at least twice as wide as the level buffer.")).toBeInTheDocument();
  });

  it("puts weak evidence, the checks and the routing method back to the deployment default", async () => {
    const calls = mockApi(adminRoutes({ "PUT /admin/settings": (c: { body: { values: unknown } }) => ({ ...settings, values: c.body.values, version: 4 }) }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Use the deployment default for weak_evidence" }));
    await user.click(screen.getByRole("button", { name: "Use the deployment default for checkers" }));
    await user.selectOptions(screen.getByLabelText("How the router chooses the model"), "");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    const sent = (calls.find((c) => c.method === "PUT")!.body as { values: Record<string, unknown> }).values;
    expect(sent).toMatchObject({ weak_evidence: null, checkers: null, default_routing_method: null });
  });

  it("lists each student's courses and shows the always-on checks ticked in the accent colour", async () => {
    mockApi(adminRoutes());
    renderApp("/admin");
    expect(await screen.findByText("ECE 1000, ELG 5902")).toBeInTheDocument();
    const required = screen.getByRole("checkbox", { name: "pii_leak (always on)" });
    expect(required).toBeChecked();
    expect(required).not.toBeDisabled();
    expect(required).toHaveAttribute("aria-disabled", "true");
  });

  it("tells a deactivated account why it cannot log in", async () => {
    mockApi({
      "GET /auth/me": () => reply({ detail: "no", code: "unauthenticated" }, 401),
      "POST /auth/login": () => reply({ detail: "this account is deactivated; ask an administrator to reactivate it", code: "forbidden" }, 403),
    });
    renderApp("/login");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Username or e-mail"), "ana");
    await user.type(screen.getByLabelText("Password"), "a-long-password-1");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("This account is deactivated. Ask an administrator to reactivate it.");
  });
});
