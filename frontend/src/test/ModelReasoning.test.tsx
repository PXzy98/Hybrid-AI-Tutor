import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ME_INSTRUCTOR, instructorRoutes, mockApi, renderApp } from "./helpers";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

// Y15 and G1-110: the Responses API kind and the reasoning setting on model connections, for administrators
// (system connections) and instructors (their course's connections). Fictional names and addresses only.
const ME_ADMIN = { ...ME_INSTRUCTOR, account_id: 9, username: "ada", display_name: "Ada Admin", system_role: "admin" as const };
const settings = { values: { weak_evidence: true, level_basic_below: 0.4, level_advanced_above: 0.8, level_hysteresis: 0.05, default_routing_method: "lr",
  local_llm_url: null, local_llm_model: null, enabled_course_types: ["ece"], default_local_endpoint_id: null, default_cloud_endpoint_id: null },
  version: 3, apply_state: "applied" };
const hosted = { id: 4, course_id: null, name: "Hosted", kind: "openai_responses", base_url: "https://models.example.test/v1",
  model: "fictional-reasoner", trust: "external", api_key_last4: "4321", last_test_ok_at: null, reasoning: "medium" };
const adminRoutes = (extra: Record<string, unknown> = {}) => ({
  "GET /auth/me": ME_ADMIN, "GET /courses": [], "GET /admin/instructors": [], "GET /admin/settings": settings,
  "GET /admin/model-endpoints": [hosted], ...extra,
});

describe("model connection reasoning (Y15)", () => {
  it("shows the kind and the setting in the list", async () => {
    mockApi(adminRoutes());
    renderApp("/admin");
    const row = await screen.findByRole("row", { name: /Hosted/ });
    expect(within(row).getByText(/OpenAI Responses API/)).toBeInTheDocument();
    expect(within(row).getByText("reasoning: Medium")).toBeInTheDocument();
  });

  it("adds a Responses connection, which is always external, with a reasoning setting", async () => {
    const calls = mockApi(adminRoutes({
      "POST /admin/model-endpoints": (c: { body: unknown }) => ({ ...hosted, id: 5, ...(c.body as object) }),
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Add connection" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Trust level"), "trusted_local");
    expect(within(dialog).queryByLabelText("Reasoning")).not.toBeInTheDocument(); // local: thinking stays off
    expect(within(dialog).getByText(/Local models always answer with thinking off/)).toBeInTheDocument();
    await user.selectOptions(within(dialog).getByLabelText("Type"), "openai_responses");
    expect(within(dialog).getByLabelText("Trust level")).toBeDisabled();
    expect(within(dialog).getByLabelText("Trust level")).toHaveValue("external");
    expect(within(dialog).getByText(/always external/)).toBeInTheDocument();
    await user.type(within(dialog).getByLabelText("Name"), "Second hosted");
    await user.type(within(dialog).getByLabelText("Address (URL)"), "https://models.example.test/v1");
    await user.type(within(dialog).getByLabelText("Model"), "fictional-reasoner");
    await user.selectOptions(within(dialog).getByLabelText("Reasoning"), "high");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.path === "/admin/model-endpoints")).toBe(true));
    expect(calls.find((c) => c.method === "POST")!.body).toMatchObject({
      kind: "openai_responses", trust: "external", reasoning: "high", confirm_controlled: false,
    });
  });

  it("resets the setting when a connection becomes local", async () => {
    const calls = mockApi(adminRoutes({
      "PATCH /admin/model-endpoints/4": (c: { body: unknown }) => ({ ...hosted, ...(c.body as object) }),
    }));
    renderApp("/admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Edit Hosted" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByLabelText("Reasoning")).toHaveValue("medium");
    await user.selectOptions(within(dialog).getByLabelText("Type"), "openai_compat");
    await user.selectOptions(within(dialog).getByLabelText("Trust level"), "trusted_local");
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")!.body).toMatchObject({ trust: "trusted_local", reasoning: "default" });
  });

  it("lets an instructor set it on the course's own connection (G1-110)", async () => {
    const course = { ...hosted, id: 8, course_id: 1, name: "Course cloud", kind: "openai_compat", reasoning: "default" };
    const calls = mockApi(instructorRoutes({
      "GET /courses/1/settings": { values: { visibility_mode: "B", local_only: false, routing_preference: "default", show_routing_progress: true }, version: 1 },
      "GET /courses/1/model-endpoints": [course],
      "PATCH /courses/1/model-endpoints/8": (c: { body: unknown }) => ({ ...course, ...(c.body as object) }),
    }));
    renderApp("/courses/1/settings");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Edit Course cloud" }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByLabelText("Reasoning"), "off");
    await user.click(within(dialog).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
    expect(calls.find((c) => c.method === "PATCH")!.body).toMatchObject({ reasoning: "off" });
  });
});
