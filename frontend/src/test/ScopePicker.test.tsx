import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { MODULES, mockApi, renderApp, studentRoutes } from "./helpers";

const first = MODULES[0];
const second = { ...first, id: 20, code: "M2", title: "Networks", position: 2 };
const hint = "This question names a lecture. Ask within one module for answers from its material.";

function CurrentUrl() {
  const { pathname, search } = useLocation();
  return <output aria-label="Current URL">{pathname}{search}</output>;
}

function openChat(path: string, extra = {}) {
  const ask = vi.fn();
  mockApi(studentRoutes({
    "GET /courses/1/modules": [first, second],
    "POST /courses/1/ask": ask,
    "POST /courses/1/ask/stream": ask,
    ...extra,
  }));
  renderApp(path, "en", <CurrentUrl />);
  return { user: userEvent.setup(), ask };
}

describe("composer scope", () => {
  it("keeps the picker and sidebar in sync while keeping the open conversation", async () => {
    const { user } = openChat("/courses/1/chat?module=20&c=c-9", {
      "GET /courses/1/conversations/c-9": { conversation_id: "c-9", turns: [{ role: "student", text: "Earlier question" }] },
    });
    const picker = await screen.findByRole("combobox", { name: "Scope" });
    await screen.findByText("Earlier question");
    const sidebar = within((await screen.findAllByRole("navigation", { name: "Modules" }))[0]);
    const network = sidebar.getByRole("button", { name: second.title });
    expect(picker).toHaveDisplayValue(second.title);
    expect(network).toHaveAttribute("aria-current", "true");

    await user.selectOptions(picker, String(first.id));
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/courses/1/chat?module=10&c=c-9");
    expect(sidebar.getByRole("button", { name: first.title })).toHaveAttribute("aria-current", "true");
    expect(screen.getByText("Earlier question")).toBeInTheDocument();

    await user.selectOptions(picker, "");
    expect(picker).toHaveDisplayValue("Whole course");
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/courses/1/chat?c=c-9");
    expect(sidebar.getByRole("button", { name: "Whole course" })).toHaveAttribute("aria-current", "true");

    await user.click(network);
    expect(picker).toHaveDisplayValue(second.title);
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/courses/1/chat?c=c-9&module=20");
  });

  it("suggests a matching module and keeps the draft when it changes scope", async () => {
    const { user, ask } = openChat("/courses/1");
    const box = await screen.findByRole("textbox", { name: "Your question" });
    const picker = screen.getByRole("combobox", { name: "Scope" });
    expect(picker).toHaveDisplayValue("Whole course");
    await user.type(box, "What was lecture 1 about?");
    expect(screen.getByText(hint)).toBeInTheDocument();
    const main = within(screen.getByRole("main"));
    await user.click(await main.findByRole("button", { name: first.title }));

    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/courses/1/chat?module=10");
    expect(picker).toHaveDisplayValue(first.title);
    expect(box).toHaveValue("What was lecture 1 about?");
    expect(screen.queryByText(hint)).not.toBeInTheDocument();
    expect(ask).not.toHaveBeenCalled();
  });

  it.each([
    ["/courses/1/chat?module=10", "What was lecture 1 about?"],
    ["/courses/1/chat", "what is diagnosis?"],
  ])("omits the hint at %s for %s", async (path, question) => {
    const { user } = openChat(path);
    await user.type(await screen.findByRole("textbox", { name: "Your question" }), question);
    expect(screen.queryByText(hint)).not.toBeInTheDocument();
  });

  it("focuses the picker when no module matches the reference", async () => {
    const { user, ask } = openChat("/courses/1/chat");
    const box = await screen.findByRole("textbox", { name: "Your question" });
    await user.type(box, "What was lecture 99 about?");
    await user.click(screen.getByRole("button", { name: "Choose a module" }));
    expect(screen.getByRole("combobox", { name: "Scope" })).toHaveFocus();
    expect(box).toHaveValue("What was lecture 99 about?");
    expect(ask).not.toHaveBeenCalled();
  });
});
