import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { COURSE, ME_INSTRUCTOR, ME_STUDENT, instructorRoutes, mockApi, reply, renderApp } from "./helpers";

/** Presses the action of the confirmation dialog that opened last (ACC m-12). */
async function confirmAction(user: ReturnType<typeof userEvent.setup>, name: string) {
  const dialogs = await screen.findAllByRole("dialog");
  await user.click(within(dialogs[dialogs.length - 1]).getByRole("button", { name }));
}


afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const ME_ADMIN = { ...ME_INSTRUCTOR, account_id: 9, username: "ada", display_name: "Ada Admin", system_role: "admin" as const };
const staff = [
  { account_id: 9, username: "ada@example.test", email: "ada@example.test", display_name: "Ada Admin", role: "admin", active: true, must_change_password: false, last_login_at: null },
  { account_id: 2, username: "ida@example.test", email: "ida@example.test", display_name: "Ida Instructor", role: "instructor", active: true, must_change_password: false, last_login_at: null },
];
const settings = { values: { weak_evidence: true, level_basic_below: 0.4, level_advanced_above: 0.8, level_hysteresis: 0.05, default_routing_method: "lr",
  local_llm_url: "http://localhost:8001/v1", local_llm_model: "fictional-model", enabled_course_types: ["ece"], default_local_endpoint_id: null, default_cloud_endpoint_id: null },
  version: 3, apply_state: "applied" };
const endpoint = { id: 4, course_id: null, name: "Lab server", kind: "openai_compat", base_url: "https://models.example.test/v1", model: "fictional-large",
  trust: "external", api_key_last4: "4321", last_test_ok_at: null, reasoning: "default" };

const adminRoutes = (extra: Record<string, unknown> = {}) => ({
  "GET /auth/me": ME_ADMIN,
  "GET /courses": [],
  "GET /admin/instructors": staff,
  "GET /admin/settings": settings,
  "GET /admin/model-endpoints": [endpoint],
  ...extra,
});

describe("administration link", () => {
  it("is shown to administrators only", async () => {
    mockApi(adminRoutes());
    const admin = renderApp("/courses");
    expect(await screen.findByRole("link", { name: "Administration" })).toHaveAttribute("href", "/admin");
    admin.unmount();

    mockApi(instructorRoutes({ "GET /courses": [] }));
    const instructor = renderApp("/courses");
    await screen.findByRole("button", { name: "New course" });
    expect(screen.queryByRole("link", { name: "Administration" })).not.toBeInTheDocument();
    instructor.unmount();

    mockApi({ "GET /auth/me": ME_STUDENT, "GET /courses": [COURSE] });
    renderApp("/admin");
    expect(await screen.findByText("Only administrators can open this page.")).toBeInTheDocument();
  });
});

describe("system administration", () => {
  it("creates an instructor account and shows the temporary password once", async () => {
    let list = staff;
    const calls = mockApi(adminRoutes({
      "GET /admin/instructors": () => list,
      "POST /admin/instructors": () => {
        list = [...staff, { ...staff[1], account_id: 5, email: "new@example.test", display_name: "New Person", must_change_password: true }];
        return reply({ ...list[2], temporary_password: "temp-pass-123" }, 201);
      },
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-mail"), "new@example.test");
    await user.type(screen.getByLabelText("Display name"), "New Person");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("temp-pass-123")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST")!;
    expect(post.body).toEqual({ email: "new@example.test", display_name: "New Person", role: "instructor" });
    expect(post.headers["X-CSRF-Token"]).toBe("test-token");
    expect(await screen.findByText("New Person")).toBeInTheDocument();
  });

  it("shows a duplicate e-mail as the server says it, not as a change by someone else (V17 W10)", async () => {
    mockApi(adminRoutes({
      "POST /admin/instructors": () => reply({ detail: "an account with this e-mail exists", code: "conflict" }, 409),
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("E-mail"), "ida@example.test");
    await user.type(screen.getByLabelText("Display name"), "Ida Again");
    await user.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("An account with this e-mail exists")).toBeInTheDocument();
    expect(screen.queryByText(/changed by someone else/)).toBeNull();
  });

  it("disables an account", async () => {
    const calls = mockApi(adminRoutes({ "PATCH /admin/instructors/2": (c: { body: unknown }) => ({ ...staff[1], ...(c.body as object) }) }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Deactivate Ida Instructor" }));
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);  // asked first
    await confirmAction(user, "Deactivate");
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ active: false }));
    expect(screen.getByRole("button", { name: "Deactivate Ada Admin" })).toBeDisabled(); // not your own account
  });

  it("saves the system settings with the version that was read and explains a 409", async () => {
    let attempts = 0;
    const calls = mockApi(adminRoutes({
      "PUT /admin/settings": () => {
        attempts += 1;
        return reply({ detail: "settings changed since they were read", code: "conflict" }, 409);
      },
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    const field = await screen.findByLabelText("Where the basic level ends");
    await user.clear(field);
    await user.type(field, "0.35");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Someone else changed the settings/)).toBeInTheDocument();
    const put = calls.find((c) => c.method === "PUT")!;
    expect(attempts).toBe(1);
    expect(put.body).toMatchObject({ version: 3, values: { level_basic_below: 0.35 } });
    // the latest values were loaded again
    expect(calls.filter((c) => c.method === "GET" && c.path === "/admin/settings").length).toBeGreaterThan(1);
  });

  it("lists model connections with their trust level and never shows a stored key", async () => {
    const calls = mockApi(adminRoutes({
      "PATCH /admin/model-endpoints/4": (c: { body: unknown }) => ({ ...endpoint, ...(c.body as object) }),
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    const row = await screen.findByRole("row", { name: /Lab server/ });
    expect(within(row).getByText("External")).toBeInTheDocument();
    expect(within(row).getByText("Set (ends in 4321)")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit Lab server" }));
    const dialog = await screen.findByRole("dialog");
    const key = within(dialog).getByLabelText("API key (optional)") as HTMLInputElement;
    expect(key.type).toBe("password");
    expect(key.value).toBe("");
    expect(dialog.textContent).not.toContain("4321");
    await user.clear(within(dialog).getByLabelText("Model"));
    await user.type(within(dialog).getByLabelText("Model"), "fictional-small");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    const patch = calls.find((c) => c.method === "PATCH")!;
    expect(patch.body).toMatchObject({ model: "fictional-small", trust: "external" });
    expect(patch.body).not.toHaveProperty("api_key"); // an empty field keeps the stored key
  });

  it("tests a stored connection again and shows a failure from the server", async () => {
    let tries = 0;
    const calls = mockApi(adminRoutes({
      "POST /admin/model-endpoints/4/test": () => {
        tries += 1;
        return tries === 1 ? { ...endpoint, last_test_ok_at: "2026-11-13T10:00:00Z" }
          : reply({ detail: "the connection test failed (LLMUnavailable)" }, 422);
      },
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Test Lab server" }));
    expect(await screen.findByText("Lab server answered.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Test Lab server" }));
    expect(await screen.findByText(/connection test failed/)).toBeInTheDocument();
    expect(calls.filter((c) => c.path === "/admin/model-endpoints/4/test")).toHaveLength(2);
  });

  it("asks to confirm control of a trusted local connection and shows the server's refusal", async () => {
    const calls = mockApi(adminRoutes({
      "POST /admin/model-endpoints": () => reply({ detail: "connection test failed: connection refused", code: "invalid" }, 422),
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Add connection" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).queryByLabelText(/I control this service/)).not.toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Name"), "Local box");
    await user.type(within(dialog).getByLabelText("Address (URL)"), "http://10.0.0.5:8000/v1");
    await user.type(within(dialog).getByLabelText("Model"), "fictional-small");
    await user.selectOptions(within(dialog).getByLabelText("Trust level"), "trusted_local");
    await user.click(within(dialog).getByLabelText(/I control this service/));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Connection test failed");
    expect(calls.find((c) => c.method === "POST")!.body).toMatchObject({ trust: "trusted_local", confirm_controlled: true, kind: "openai_compat" });
  });
});

describe("course content", () => {
  it("saves the course guideline for the tutor and says so after the course is reloaded", async () => {
    let guideline: string | null = null;
    const calls = mockApi(instructorRoutes({
      "GET /courses": () => [{ ...COURSE, my_role: "instructor", guideline }],
      "GET /courses/1/kcs": [], "GET /courses/1/check-items": [], "GET /courses/1/misconceptions": [],
      "PATCH /courses/1": () => { guideline = "Use SI units."; return { ...COURSE, my_role: "instructor", guideline }; },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Guideline for the tutor (whole course)"), "Use SI units.");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ guideline: "Use SI units." }));
    // V17 W8: the editor starts again from the stored text, and the confirmation stays
    expect(await screen.findByText("Guideline saved.")).toBeInTheDocument();
  });

  it("shows the imported course guideline after an import", async () => {
    let guideline = "Old rule.";
    mockApi(instructorRoutes({
      "GET /courses": () => [{ ...COURSE, my_role: "instructor", guideline }],
      "GET /courses/1/kcs": [], "GET /courses/1/check-items": [], "GET /courses/1/misconceptions": [],
      "POST /courses/1/content/import": () => { guideline = "Imported rule."; return { modules: 1, kcs: 0, items: 0, misconceptions: 0 }; },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    expect(await screen.findByLabelText("Guideline for the tutor (whole course)")).toHaveValue("Old rule.");
    await user.upload(screen.getByLabelText("ZIP file"), new File(["zip"], "content.zip", { type: "application/zip" }));
    await user.click(screen.getByRole("button", { name: "Import content" }));
    await waitFor(() => expect(screen.getByLabelText("Guideline for the tutor (whole course)")).toHaveValue("Imported rule."));
  });

  it("shows the server's message when a YAML import is refused", async () => {
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/kcs": [], "GET /courses/1/check-items": [], "GET /courses/1/misconceptions": [],
      "POST /courses/1/content/import": () => reply({ detail: "M1/kcs.yaml: line 3: unknown field 'difficulty_level'", code: "invalid" }, 422),
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText("ZIP file"), new File(["zip"], "content.zip", { type: "application/zip" }));
    await user.click(screen.getByRole("button", { name: "Import content" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("M1/kcs.yaml: line 3: unknown field 'difficulty_level'");
    expect((calls.find((c) => c.method === "POST")!.form!.get("file") as File).name).toBe("content.zip");
  });

  it("reports what a YAML import created", async () => {
    mockApi(instructorRoutes({
      "GET /courses/1/kcs": [], "GET /courses/1/check-items": [], "GET /courses/1/misconceptions": [],
      "POST /courses/1/content/import": { modules: 2, kcs: 5, items: 9, misconceptions: 3 },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText("ZIP file"), new File(["zip"], "content.zip", { type: "application/zip" }));
    await user.click(screen.getByRole("button", { name: "Import content" }));
    expect(await screen.findByText("Imported 2 modules, 5 knowledge components, 9 check items and 3 misconceptions.")).toBeInTheDocument();
  });

  it("exports the content from the API", async () => {
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => undefined }));
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/kcs": [], "GET /courses/1/check-items": [], "GET /courses/1/misconceptions": [],
      "GET /courses/1/content/export": () => new Response("zip", { status: 200, headers: { "Content-Disposition": 'attachment; filename="ECE_1000-content.zip"' } }),
    }));
    renderApp("/courses/1/content");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Export content" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/courses/1/content/export")).toBe(true));
  });

  it("creates a misconception", async () => {
    let list: unknown[] = [];
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/kcs": [{ id: 5, module_id: 10, code: "K1", name: "Resistance", definition: "", difficulty: "basic", status: "active", prerequisite_ids: [] }],
      "GET /courses/1/check-items": [],
      "GET /courses/1/misconceptions": () => list,
      "POST /courses/1/misconceptions": (c: { body: unknown }) => {
        const created = { id: 7, ...(c.body as object) };
        list = [created];
        return reply(created, 201);
      },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    expect(await screen.findByText("No misconceptions yet.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Add misconception" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Code"), "MC1");
    await user.type(within(dialog).getByLabelText("The wrong idea"), "Current is used up by a resistor.");
    await user.type(within(dialog).getByLabelText("Correction"), "Current is the same everywhere in a series loop.");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Current is used up by a resistor.")).toBeInTheDocument();
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ kc_id: 5, code: "MC1", statement: "Current is used up by a resistor.",
      correction: "Current is the same everywhere in a series loop.", status: "active" });
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("retires a misconception", async () => {
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/kcs": [{ id: 5, module_id: 10, code: "K1", name: "Resistance", definition: "", difficulty: "basic", status: "active", prerequisite_ids: [] }],
      "GET /courses/1/check-items": [],
      "GET /courses/1/misconceptions": [{ id: 7, kc_id: 5, code: "MC1", statement: "Wrong idea", correction: "Right idea", status: "active" }],
      "PATCH /courses/1/misconceptions/7": { id: 7, kc_id: 5, code: "MC1", statement: "Wrong idea", correction: "Right idea", status: "retired" },
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Retire MC1" }));
    await confirmAction(user, "Retire");
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ status: "retired" }));
  });

  const misconceptionRoutes = (extra = {}) => instructorRoutes({
    "GET /courses/1/kcs": [{ id: 5, module_id: 10, code: "K1", name: "Resistance", definition: "", difficulty: "basic", status: "active", prerequisite_ids: [] }],
    "GET /courses/1/check-items": [],
    "GET /courses/1/misconceptions": [{ id: 7, kc_id: 5, code: "MC1", statement: "Wrong idea", correction: "Right idea", status: "active" }],
    ...extra,
  });

  it("deletes a misconception nothing refers to after a confirmation", async () => {
    const calls = mockApi(misconceptionRoutes({ "DELETE /courses/1/misconceptions/7": () => reply(undefined, 204) }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete MC1" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete misconception" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path.endsWith("/misconceptions/7"))).toBe(true));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("says to retire a misconception that is in use when the server refuses to delete it", async () => {
    mockApi(misconceptionRoutes({
      "DELETE /courses/1/misconceptions/7": () => reply({ detail: "a check item option is tagged with this misconception; retire it instead", code: "conflict" }, 409),
    }));
    renderApp("/courses/1/content");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete MC1" }));
    const dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Delete misconception" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent("Retire it instead.");
    expect(within(dialog).getByRole("button", { name: "Delete misconception" })).toBeDisabled();
  });
});

describe("course settings", () => {
  const settingsRoutes = (extra = {}) => instructorRoutes({
    "GET /courses/1/settings": { values: { visibility_mode: "B", local_only: false, routing_preference: "default", show_routing_progress: true }, version: 1 },
    "GET /courses/1/model-endpoints": [],
    ...extra,
  });

  it("explains that a course with students cannot be archived", async () => {
    const calls = mockApi(settingsRoutes({
      "POST /courses/1/archive": () => reply({ detail: "The course still has students. End the term first.", code: "conflict" }, 409),
    }));
    renderApp("/courses/1/settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Archive course" }));
    await confirmAction(user, "Archive course");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The course was not archived. End the term first.");
    expect(alert).toHaveTextContent("The course still has students.");
    expect(calls.find((c) => c.path === "/courses/1/archive")!.headers["X-CSRF-Token"]).toBe("test-token");
  });

  it("lists the course's model connections", async () => {
    mockApi(settingsRoutes({ "GET /courses/1/model-endpoints": [{ ...endpoint, id: 8, course_id: 1, name: "Course server" }] }));
    renderApp("/courses/1/settings");
    expect(await screen.findByText("Course server")).toBeInTheDocument();
  });
});

describe("follow-up fixes", () => {
  it("selects the course's local and cloud connections in the course settings", async () => {
    const local = { ...endpoint, id: 8, course_id: 1, name: "Course local", trust: "trusted_local", kind: "ollama" };
    const cloud = { ...endpoint, id: 9, course_id: 1, name: "Course cloud" };
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/settings": { values: { visibility_mode: "B", local_only: false, routing_preference: "default", show_routing_progress: true, local_endpoint_id: null, cloud_endpoint_id: null }, version: 2 },
      "GET /courses/1/model-endpoints": [local, cloud],
      "PUT /courses/1/settings": (c: { body: { values: unknown } }) => ({ values: c.body.values, version: 3 }),
    }));
    renderApp("/courses/1/settings");
    const user = userEvent.setup();
    const localSelect = await screen.findByLabelText("Local model connection");
    expect(within(localSelect).queryByRole("option", { name: "Course cloud" })).not.toBeInTheDocument();
    await user.selectOptions(localSelect, "Course local");
    await user.selectOptions(screen.getByLabelText("Cloud model connection"), "Course cloud");
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toMatchObject({ version: 2, values: { local_endpoint_id: 8, cloud_endpoint_id: 9 } });
    // the form is rebuilt with the new version and still confirms the save
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.queryByText("Unsaved changes")).not.toBeInTheDocument();
  });

  it("offers the system's connections next to the course's own, grouped and without addresses", async () => {
    const own = { ...endpoint, id: 9, course_id: 1, name: "Course cloud" };
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/settings": { values: { visibility_mode: "B", local_only: false, routing_preference: "default", show_routing_progress: true, local_endpoint_id: null, cloud_endpoint_id: null }, version: 2 },
      "GET /courses/1/model-endpoints": [own],
      "GET /courses/1/model-endpoints/system": [
        { id: 4, name: "Lab server", kind: "openai_compat", model: "fictional-large", trust: "external" },
        { id: 5, name: "Lab vLLM", kind: "openai_compat", model: "fictional-small", trust: "trusted_local" },
      ],
      "PUT /courses/1/settings": (c: { body: { values: unknown } }) => ({ values: c.body.values, version: 3 }),
    }));
    renderApp("/courses/1/settings");
    const user = userEvent.setup();
    const cloudSelect = await screen.findByLabelText("Cloud model connection");
    const systemGroup = await within(cloudSelect).findByRole("group", { name: "System connections" });
    expect(within(systemGroup).getByRole("option", { name: "Lab server (fictional-large)" })).toBeInTheDocument();
    expect(within(within(cloudSelect).getByRole("group", { name: "This course's connections" })).getByRole("option", { name: "Course cloud" })).toBeInTheDocument();
    const localSelect = screen.getByLabelText("Local model connection");
    expect(within(localSelect).queryByRole("option", { name: /Lab server/ })).not.toBeInTheDocument();
    await user.selectOptions(localSelect, "Lab vLLM (fictional-small)");
    await user.selectOptions(cloudSelect, "Lab server (fictional-large)");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toMatchObject({ values: { local_endpoint_id: 5, cloud_endpoint_id: 4 } });
  });

  it("polls while a change is applying, keeps Save disabled, then shows the result", async () => {
    let polls = 0;
    mockApi(adminRoutes({
      "GET /admin/settings": () => {
        polls += 1;
        return polls < 3 ? { ...settings, apply_state: "applying" } : { ...settings, version: 4, apply_state: "failed" };
      },
      "GET /admin/settings/apply-status": { apply_state: "failed", version: 3, target_version: 4, started_at: null, error: "worker did not switch in time", processes: [] },
    }));
    renderApp("/admin");
    expect(await screen.findByText(/The change is being applied/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(await screen.findByText(/rolled back. worker did not switch in time/, undefined, { timeout: 6000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  }, 10000);

  it("lets the course types be typed with commas without losing separators", async () => {
    const calls = mockApi(adminRoutes({ "PUT /admin/settings": (c: { body: { values: unknown } }) => ({ ...settings, values: c.body.values, version: 4 }) }));
    renderApp("/admin");
    const user = userEvent.setup();
    const field = await screen.findByLabelText("Enabled course types");
    await user.clear(field);
    await user.type(field, "ece,");
    expect(field).toHaveValue("ece,");
    await user.type(field, " general");
    expect(field).toHaveValue("ece, general");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")!.body).toMatchObject({ values: { enabled_course_types: ["ece", "general"] } });
  });

  it("keeps every course type enabled when the field is empty", async () => {
    // not set (null) is shown as an empty field; saving it must not send [] (no type: course creation off)
    const unset = { ...settings, values: { ...settings.values, enabled_course_types: null } };
    const calls = mockApi(adminRoutes({ "GET /admin/settings": unset,
                                        "PUT /admin/settings": (c: { body: { values: unknown } }) => ({ ...unset, values: c.body.values, version: 4 }) }));
    renderApp("/admin");
    const user = userEvent.setup();
    expect(await screen.findByLabelText("Enabled course types")).toHaveValue("");
    await user.click(screen.getByLabelText(/Use weak evidence/));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect((calls.find((c) => c.method === "PUT")!.body as { values: { enabled_course_types: unknown } }).values.enabled_course_types).toBeNull();
  });

  it("shows the value in effect next to an empty field and says saved after the new version loads (V17 W8, W9)", async () => {
    const empty = { values: { weak_evidence: null, level_basic_below: null, level_advanced_above: null, level_hysteresis: null, default_routing_method: null,
      local_llm_url: null, local_llm_model: null, enabled_course_types: null, default_local_endpoint_id: null, default_cloud_endpoint_id: null },
      version: 3, apply_state: "applied",
      defaults: { weak_evidence: false, level_basic_below: 0.4, level_advanced_above: 0.8, level_hysteresis: 0.05, default_routing_method: "lr",
        local_llm_url: "http://localhost:8001/v1", local_llm_model: "fictional-model", enabled_course_types: ["ece", "general"],
        default_local_endpoint_id: null, default_cloud_endpoint_id: null } };
    let current: typeof empty = empty;
    mockApi(adminRoutes({ "GET /admin/settings": () => current,
                          "PUT /admin/settings": (c: { body: { values: typeof empty.values } }) => { current = { ...empty, values: c.body.values, version: 4 }; return current; } }));
    renderApp("/admin");
    const user = userEvent.setup();
    expect(await screen.findByLabelText("Enabled course types")).toHaveAttribute("placeholder", "Default: ece, general");
    expect(screen.getByLabelText("Local model name")).toHaveAttribute("placeholder", "Default: fictional-model");
    await user.click(screen.getByLabelText(/Use weak evidence/));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
  });

  it("keeps course creation off when no type is enabled and another setting is saved", async () => {
    // [] (no type) and null (every type) both show an empty field; an untouched field keeps what is stored
    const none = { ...settings, values: { ...settings.values, enabled_course_types: [] } };
    const calls = mockApi(adminRoutes({ "GET /admin/settings": none,
                                        "PUT /admin/settings": (c: { body: { values: unknown } }) => ({ ...none, values: c.body.values, version: 4 }) }));
    renderApp("/admin");
    const user = userEvent.setup();
    expect(await screen.findByText("Course creation is off: no course type is enabled. Type the types to enable.")).toBeInTheDocument();
    await user.click(screen.getByLabelText(/Use weak evidence/));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect((calls.find((c) => c.method === "PUT")!.body as { values: { enabled_course_types: unknown } }).values.enabled_course_types).toEqual([]);
  });
});

describe("system settings with the lists of the deployment", () => {
  const choices = { checkers: ["citation", "medical_safety", "pii_leak", "profile_leak"], required_checkers: ["medical_safety", "pii_leak", "profile_leak"],
    knowledge_models: ["bkt", "elo"], course_types: ["ece", "general", "medical_science"] };
  const withChoices = { ...settings, values: { ...settings.values, checkers: null, knowledge_model: null, enabled_course_types: null },
    defaults: { ...settings.values, checkers: ["citation", "medical_safety", "pii_leak", "profile_leak"], knowledge_model: "bkt", enabled_course_types: null }, choices };
  const routes = () => mockApi(adminRoutes({ "GET /admin/settings": withChoices,
    "PUT /admin/settings": (c: { body: { values: unknown } }) => ({ ...withChoices, values: c.body.values, version: 4 }) }));
  const sent = (calls: ReturnType<typeof mockApi>) => (calls.find((c) => c.method === "PUT")!.body as { values: Record<string, unknown> }).values;

  it("lists the course types as named check boxes and sends the ticked ones", async () => {
    const calls = routes();
    renderApp("/admin");
    const user = userEvent.setup();
    const group = await screen.findByRole("group", { name: "Enabled course types" });
    const boxes = within(group).getAllByRole("checkbox");
    expect(boxes).toHaveLength(3);
    expect(boxes.every((b) => (b as HTMLInputElement).checked)).toBe(true);
    await user.click(within(group).getByRole("checkbox", { name: /Medical science/ }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(sent(calls).enabled_course_types).toEqual(["ece", "general"]);
  });

  it("sends null when every type is ticked again, and warns when none is", async () => {
    const calls = routes();
    renderApp("/admin");
    const user = userEvent.setup();
    const group = await screen.findByRole("group", { name: "Enabled course types" });
    for (const box of within(group).getAllByRole("checkbox")) await user.click(box);
    expect(screen.getByText(/Tick the types to enable/)).toBeInTheDocument();
    await user.click(within(group).getAllByRole("checkbox")[0]);
    await user.click(within(group).getAllByRole("checkbox")[1]);
    await user.click(within(group).getAllByRole("checkbox")[2]);
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(sent(calls).enabled_course_types).toBeNull();
  });

  it("keeps the required answer checks on and lets the others and the learner model be chosen", async () => {
    const calls = routes();
    renderApp("/admin");
    const user = userEvent.setup();
    const group = await screen.findByRole("group", { name: "Answer checks" });
    const required = within(group).getByRole("checkbox", { name: "pii_leak (always on)" });
    expect(required).toBeChecked();
    expect(required).toHaveAttribute("aria-disabled", "true");
    await user.click(required);
    expect(required).toBeChecked();  // cannot be unticked
    await user.click(within(group).getByRole("checkbox", { name: "citation" }));
    await user.selectOptions(screen.getByLabelText("Learner model"), "elo");
    expect(screen.getByRole("option", { name: "Deployment default (bkt)" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(sent(calls)).toMatchObject({ checkers: ["medical_safety", "pii_leak", "profile_leak"], knowledge_model: "elo" });
  });

  it("is in French in the French interface", async () => {
    routes();
    renderApp("/admin", "fr");
    expect(await screen.findByRole("group", { name: "Vérifications des réponses" })).toBeInTheDocument();
    expect(screen.getByLabelText("Modèle de l’apprenant")).toBeInTheDocument();
  });
});
