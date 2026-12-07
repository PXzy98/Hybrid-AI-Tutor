import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { askStream, type RoutingEvent } from "../api/askStream";
import { resetCsrf } from "../api/client";
import { COURSE, ME_STUDENT, mockApi, reply, renderApp, studentRoutes } from "./helpers";

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals(); });

const answer = {
  session_id: "c-1", conversation_id: "c-1", answer: "Voltage is **current times resistance**.", model_used: "local-model",
  route_target: "local", sources: [{ title: "Lecture 1, slide 4", source: "lecture1.pdf", kc_ids: [] }], checks: [], warnings: [],
  timings_ms: {}, routing_progress: [{ stage: "embedding", status: "completed", elapsed_ms: 4 }], routing_details: null,
};
const sse = (...frames: [string, unknown][]) =>
  new Response(frames.map(([k, d]) => `event: ${k}\ndata: ${JSON.stringify(d)}\n\n`).join(""), { headers: { "Content-Type": "text/event-stream" } });

describe("student course home", () => {
  it("opens the chat welcome from My progress and clears the selected conversation", async () => {
    mockApi(studentRoutes({
      "GET /courses/1/conversations/c-9": { conversation_id: "c-9", turns: [{ role: "student", text: "Earlier question" }] },
    }));
    renderApp("/courses/1/progress?c=c-9");
    const user = userEvent.setup();
    const sections = await screen.findByRole("navigation", { name: "Student dashboard" });
    const home = within(sections).getByRole("link", { name: "Course home" });
    expect(within(sections).getAllByRole("link")[0]).toBe(home);
    expect(home).toHaveAttribute("href", "/courses/1/chat");
    expect(home).not.toHaveAttribute("aria-current");
    expect(within(screen.getByRole("navigation", { name: "Courses" }))
      .getByRole("link", { name: /ECE 1000.*Fictional Circuits/ })).toHaveAttribute("href", "/courses/1/chat");
    expect(within(screen.getByRole("banner"))
      .getByRole("link", { name: /ECE 1000.*Fictional Circuits/ })).toHaveAttribute("href", "/courses/1/chat");

    await user.click(within(sections).getByRole("link", { name: "Chat" }));
    expect(await screen.findByText("Earlier question")).toBeVisible();
    expect(home).not.toHaveAttribute("aria-current");
    await user.click(within(sections).getByRole("link", { name: "My progress" }));

    screen.getByRole("button", { name: "New chat" }).focus();
    await user.tab();
    expect(home).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(await screen.findByText("What would you like to understand today?")).toBeVisible();
    expect(screen.queryByText("Earlier question")).not.toBeInTheDocument();
    expect(home).toHaveAttribute("aria-current", "page");
  });

  it("returns to the welcome from a first question that is still streaming", async () => {
    mockApi(studentRoutes());
    interceptFetch("/ask/stream", (init) => new Promise((_, reject) => {
      const signal = init?.signal;
      signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
    }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Slow question");
    const home = screen.getByRole("link", { name: "Course home" });
    expect(home).toHaveAttribute("aria-current", "page");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Slow question")).toBeVisible();
    expect(home).not.toHaveAttribute("aria-current");
    await user.click(home);
    expect(await screen.findByText("What would you like to understand today?")).toBeVisible();
    expect(screen.queryByText("Slow question")).not.toBeInTheDocument();
    expect(home).toHaveAttribute("aria-current", "page");
  });
});

describe("join a course", () => {
  it("creates the account with the invitation code and sends the CSRF token", async () => {
    let loggedIn = false;
    const calls = mockApi(studentRoutes({
      "GET /auth/me": () => (loggedIn ? ME_STUDENT : reply({ detail: "Not logged in", code: "forbidden" }, 401)),
      "POST /auth/join": () => { loggedIn = true; return reply({ course_id: 1, me: ME_STUDENT }); },
    }));
    renderApp("/join");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Invitation code"), "ABCD-1234");
    await user.type(screen.getByLabelText("E-mail address"), "sam@example.test");
    await user.type(screen.getByLabelText("Your name"), "Sam Student");
    await user.type(screen.getByLabelText("Choose a password"), "a-long-fictional-pass");
    await user.click(screen.getByRole("button", { name: "Join" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/auth/join")).toBe(true));
    const join = calls.find((c) => c.path === "/auth/join")!;
    expect(join.headers["X-CSRF-Token"]).toBe("test-token");
    expect(join.body).toEqual({ code: "ABCD-1234", email: "sam@example.test", display_name: "Sam Student", password: "a-long-fictional-pass" });
    expect(await screen.findByRole("heading", { name: /ECE 1000/ })).toBeInTheDocument();
  });

  it("asks a logged-in student for the code only", async () => {
    const calls = mockApi(studentRoutes({ "POST /auth/join": () => reply({ course_id: 1, me: ME_STUDENT }) }));
    renderApp("/join");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Invitation code"), "ABCD-1234");
    expect(screen.queryByLabelText("E-mail address")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Join" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/auth/join")?.body).toEqual({ code: "ABCD-1234" }));
  });
});

describe("chat", () => {
  it("streams the answer, labels it local, renders Markdown and keeps routing steps collapsed", async () => {
    const calls = mockApi(studentRoutes({
      "POST /courses/1/ask/stream": () => sse(
        ["meta", { request_id: "r", conversation_id: "c-1", show_progress: true, method: "lr" }],
        ["progress", { stage: "embedding", status: "running", elapsed_ms: 1 }],
        ["result", answer], ["done", {}]),
    }));
    renderApp("/courses/1/chat?module=10");
    const user = userEvent.setup();
    expect(await screen.findByText(/may be sent to a cloud model/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Your question"), "What is Ohm's law?");
    await user.click(screen.getByRole("button", { name: "Send" }));

    const strong = await screen.findByText("current times resistance");
    expect(strong.tagName).toBe("STRONG");
    expect(screen.getByText("Local model")).toBeInTheDocument();
    expect(screen.getByText(/Lecture 1, slide 4/)).toBeInTheDocument();
    const toggle = screen.getByRole("button", { name: /Routing steps/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region", { name: "Routing progress" })).not.toBeInTheDocument();
    await user.click(toggle);
    expect(await screen.findByRole("region", { name: "Routing progress" })).toBeInTheDocument();

    const ask = calls.find((c) => c.path === "/courses/1/ask/stream")!;
    expect(ask.method).toBe("POST");
    expect(ask.headers["X-CSRF-Token"]).toBe("test-token");
    expect(ask.body).toMatchObject({ question: "What is Ohm's law?", module_id: 10 });
  });

  it("labels a cloud answer", async () => {
    mockApi(studentRoutes({
      "POST /courses/1/ask/stream": () => sse(["result", { ...answer, route_target: "cloud" }], ["done", {}]),
    }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Cloud model")).toBeInTheDocument();
  });

  it("starts a new conversation after New chat, even when the first one began without a c parameter", async () => {
    const calls = mockApi(studentRoutes({
      "POST /courses/1/ask/stream": () => sse(["result", answer], ["done", {}]),
    }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    const ask = async (text: string) => {
      await user.type(await screen.findByLabelText("Your question"), text);
      await user.click(screen.getByRole("button", { name: "Send" }));
      await waitFor(() => expect(screen.queryByText("The tutor is thinking…")).not.toBeInTheDocument());
    };
    await ask("First question");
    await ask("Second question");
    await user.click(screen.getByRole("button", { name: "New chat" }));
    await waitFor(() => expect(screen.queryByText("First question")).not.toBeInTheDocument());
    await ask("Third question");
    const bodies = calls.filter((c) => c.path === "/courses/1/ask/stream").map((c) => c.body as Record<string, unknown>);
    expect(bodies).toHaveLength(3);
    expect(bodies[0]).not.toHaveProperty("conversation_id");
    expect(bodies[1].conversation_id).toBe("c-1");
    expect(bodies[2]).not.toHaveProperty("conversation_id");
  });

  it("goes back to a new, empty conversation from a past one opened in the history list", async () => {
    const calls = mockApi(studentRoutes({
      "GET /courses/1/conversations": [{ conversation_id: "c-9", turns: 2, last_at: "2020-01-01T10:00:00Z" }],
      "GET /courses/1/conversations/c-9": { conversation_id: "c-9", turns: [{ role: "student", text: "Earlier question" }, { role: "tutor", text: "Earlier answer" }] },
      "POST /courses/1/ask/stream": () => sse(["result", answer], ["done", {}]),
    }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    const history = await screen.findByRole("navigation", { name: "Conversations" });
    await user.click(within(history).getByRole("button"));
    expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "New chat" }));
    await waitFor(() => expect(screen.queryByText("Earlier answer")).not.toBeInTheDocument());
    expect(screen.getByText("What would you like to understand today?")).toBeInTheDocument();
    expect(within(history).getByRole("button")).not.toHaveAttribute("aria-current");
    await user.type(screen.getByLabelText("Your question"), "Fresh question");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/courses/1/ask/stream")).toBe(true));
    expect(calls.find((c) => c.path === "/courses/1/ask/stream")!.body).not.toHaveProperty("conversation_id");
  });

  it("New chat gives an empty conversation while the first answer of the current one is still streaming", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => { release = r; });
    const bodies: Record<string, unknown>[] = [];
    mockApi(studentRoutes());
    interceptFetch("/ask/stream", async (init) => {
      bodies.push(JSON.parse(String(init?.body)));
      if (bodies.length === 1) await gate;
      return sse(["result", answer], ["done", {}]);
    });
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Slow question");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: "New chat" }));
    await waitFor(() => expect(screen.queryByText("Slow question")).not.toBeInTheDocument());
    release();
    await new Promise((r) => setTimeout(r, 100));
    expect(screen.queryByText("Slow question")).not.toBeInTheDocument();
    expect(screen.queryByText(/current times resistance/)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Your question"), "Next question");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1]).not.toHaveProperty("conversation_id");
  });

  it("loads a reopened conversation once and keeps live messages when the history is refetched", async () => {
    let historyCalls = 0;
    mockApi(studentRoutes({
      "GET /courses/1/conversations/c-9": () => { historyCalls += 1; return { conversation_id: "c-9", turns: [{ role: "student", text: "Earlier question" }, { role: "tutor", text: "Earlier answer" }] }; },
      "POST /courses/1/ask/stream": () => sse(["result", { ...answer, conversation_id: "c-9" }], ["done", {}]),
    }));
    renderApp("/courses/1/chat?c=c-9");
    const user = userEvent.setup();
    expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Your question"), "Live question");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    window.dispatchEvent(new Event("focus"));
    document.dispatchEvent(new Event("visibilitychange"));
    await new Promise((r) => setTimeout(r, 100));
    expect(historyCalls).toBe(1);
    expect(screen.getByText("Local model")).toBeInTheDocument();
    expect(screen.getByText("Live question")).toBeInTheDocument();
    expect(screen.getByText("Earlier question")).toBeInTheDocument();
  });

  it("shows the stored notes of an answer in a reopened conversation (N6)", async () => {
    mockApi(studentRoutes({
      "GET /courses/1/conversations/c-9": { conversation_id: "c-9", turns: [
        { role: "student", text: "Earlier question" },
        { role: "tutor", text: "Earlier answer", target: "local", cut_off: false, sources: [],
          notes: ["Some parts of this answer may go beyond the course material."] }] },
    }));
    renderApp("/courses/1/chat?c=c-9");
    expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
    expect(screen.getByText("Some parts of this answer may go beyond the course material.")).toBeInTheDocument();
  });

  it("shows the sources and the model of a stored answer in a reopened conversation", async () => {
    mockApi(studentRoutes({
      "GET /courses/1/conversations/c-9": { conversation_id: "c-9", turns: [
        { role: "student", text: "Earlier question" },
        { role: "tutor", text: "Earlier answer", target: "cloud", cut_off: true,
          sources: [{ title: "Lecture 3, page 2", source: "course/1/3/lecture_3.pdf", kc_ids: [] }] }] },
    }));
    renderApp("/courses/1/chat?c=c-9");
    expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
    expect(screen.getByText("Cloud model")).toBeInTheDocument();
    expect(screen.getByText(/Lecture 3, page 2/)).toBeInTheDocument();
    expect(screen.getByText("lecture_3.pdf")).toBeInTheDocument();
    expect(screen.queryByText(/course\/1\/3/)).not.toBeInTheDocument();
    expect(screen.getByText(/reached the length limit/)).toBeInTheDocument();
  });

  it("shows a stream error as an alert", async () => {
    mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["error", { detail: "The model is busy." }], ["done", {}]) }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The model is busy.");
  });

  it("shows a stream error without detail in the interface language", async () => {
    mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["error", {}], ["done", {}]) }));
    renderApp("/courses/1/chat", "fr");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Votre question"), "Expliquer la résonance");
    await user.click(screen.getByRole("button", { name: "Envoyer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Le modèle choisi n’a pas pu répondre.");
  });
});

/** Lets one request path wait for `release()` or stream until the request is aborted; everything else goes to mockApi. */
function interceptFetch(match: string, respond: (init: RequestInit | undefined) => Promise<Response>) {
  const base = globalThis.fetch;
  vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
    (String(input).includes(match) ? respond(init) : base(input, init)));
}

describe("chat composer and scrolling", () => {
  it("sends a failed question again with Try again", async () => {
    let attempts = 0;
    const calls = mockApi(studentRoutes({
      "POST /courses/1/ask/stream": () => (++attempts === 1
        ? sse(["error", { detail: "The model is busy." }], ["done", {}])
        : sse(["result", answer], ["done", {}])),
    }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("The model is busy.");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    const bodies = calls.filter((c) => c.path === "/courses/1/ask/stream").map((c) => c.body as Record<string, unknown>);
    expect(bodies.map((b) => b.question)).toEqual(["Explain resonance", "Explain resonance"]);
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });

  it("shows a notice while the question waits for a model and removes it when the answer arrives", async () => {
    const encoder = new TextEncoder();
    let push: (frames: [string, unknown][]) => void = () => undefined;
    let close: () => void = () => undefined;
    mockApi(studentRoutes({}));
    interceptFetch("/courses/1/ask/stream", async () => new Response(new ReadableStream({
      start(c) {
        push = (frames) => frames.forEach(([k, d]) => c.enqueue(encoder.encode(`event: ${k}\ndata: ${JSON.stringify(d)}\n\n`)));
        close = () => c.close();
      },
    }), { headers: { "Content-Type": "text/event-stream" } }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    const notice = "Many students are asking right now. Your question is in line and will be answered shortly.";
    await waitFor(() => expect(push).not.toBe(undefined));
    expect(screen.queryByText(notice)).not.toBeInTheDocument();
    push([["queued", { waiting: true }]]);
    expect(await screen.findByText(notice)).toBeInTheDocument();
    push([["result", answer], ["done", {}]]);
    close();
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    expect(screen.queryByText(notice)).not.toBeInTheDocument();
  });

  it("says it was high volume when no model slot became free, and sends the question again", async () => {
    let attempts = 0;
    const calls = mockApi(studentRoutes({
      "POST /courses/1/ask/stream": () => (++attempts === 1
        ? sse(["queued", { waiting: true }], ["error", { detail: "Many students ...", busy: true }], ["done", {}])
        : sse(["result", answer], ["done", {}])),
    }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Many students were asking at the same time");
    expect(screen.queryByText(/Your question is in line/)).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    const bodies = calls.filter((c) => c.path === "/courses/1/ask/stream").map((c) => c.body as Record<string, unknown>);
    expect(bodies.map((b) => b.question)).toEqual(["Explain resonance", "Explain resonance"]);
  });

  it("scrolls past the composer to the latest error, so nothing is left under it", async () => {
    mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["error", { detail: "The model is busy." }], ["done", {}]) }));
    const targets: Element[] = [];
    Element.prototype.scrollIntoView = function (this: Element) { targets.push(this); };
    try {
      renderApp("/courses/1/chat");
      const user = userEvent.setup();
      const field = await screen.findByLabelText("Your question");
      await user.type(field, "Explain resonance");
      await user.click(screen.getByRole("button", { name: "Send" }));
      await user.click(await screen.findByRole("button", { name: "Try again" }));
      await waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(2));
      const anchor = targets[targets.length - 1];
      expect(field.compareDocumentPosition(anchor) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      expect(screen.getAllByRole("alert")[1].compareDocumentPosition(anchor) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
    }
  });

  // a stream that sends `frames` and then waits until the request is aborted
  const stalled = (init: RequestInit | undefined, frames: [string, unknown][]) => {
    const body = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(frames.map(([k, d]) => `event: ${k}\ndata: ${JSON.stringify(d)}\n\n`).join("")));
        init?.signal?.addEventListener("abort", () => controller.error(new DOMException("Aborted", "AbortError")));
      },
    });
    return Promise.resolve(new Response(body, { headers: { "Content-Type": "text/event-stream" } }));
  };
  const stopped = "You stopped this answer before it was finished. It is not saved in the conversation.";

  it("stops a running answer with the Stop button, says so and offers to ask again (m-7)", async () => {
    // what /ask/stream sends before the answer: meta and progress only; the answer comes in `result`, after the checks
    mockApi(studentRoutes());
    const questions: string[] = [];
    interceptFetch("/ask/stream", (init) => {
      questions.push(JSON.parse(String(init?.body)).question);
      return questions.length === 1
        ? stalled(init, [["meta", { request_id: "r", conversation_id: "c-1", show_progress: true, method: "lr" }],
          ["progress", { stage: "generate", status: "running", elapsed_ms: 1 }]])
        : Promise.resolve(sse(["result", answer], ["done", {}]));
    });
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await user.click(await screen.findByRole("button", { name: "Stop the answer" }));
    expect(await screen.findByText(stopped)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ask again" }));
    expect(await screen.findByText("Local model")).toBeInTheDocument();
    expect(questions).toEqual(["Explain resonance", "Explain resonance"]);
    expect(screen.queryByText(stopped)).toBeInTheDocument();
  });

  it("keeps streamed text above the stopped note when a backend sends tokens", async () => {
    mockApi(studentRoutes());
    interceptFetch("/ask/stream", (init) => stalled(init, [["token", { text: "Partial words" }]]));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "Explain resonance");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Partial words")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Stop the answer" }));
    expect(await screen.findByText(stopped)).toBeInTheDocument();
    expect(screen.getByText("Partial words")).toBeInTheDocument();
  });

  it("copies the answer as Markdown and confirms with a toast", async () => {
    mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["result", answer], ["done", {}]) }));
    renderApp("/courses/1/chat");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Your question"), "What is Ohm's law?");
    await user.click(screen.getByRole("button", { name: "Send" }));
    await user.click(await screen.findByRole("button", { name: "Copy the answer" }));
    expect(await navigator.clipboard.readText()).toBe(answer.answer);
    expect(await screen.findByText("Copied")).toBeInTheDocument();
  });

  it("does not send on Enter while an input method is composing", async () => {
    const calls = mockApi(studentRoutes({ "POST /courses/1/ask/stream": () => sse(["result", answer], ["done", {}]) }));
    renderApp("/courses/1/chat");
    const field = await screen.findByLabelText("Your question");
    fireEvent.change(field, { target: { value: "What is resistance" } });
    fireEvent.keyDown(field, { key: "Enter", isComposing: true });
    await new Promise((r) => setTimeout(r, 50));
    expect(calls.some((c) => c.path === "/courses/1/ask/stream")).toBe(false);
    fireEvent.keyDown(field, { key: "Enter" });
    await waitFor(() => expect(calls.some((c) => c.path === "/courses/1/ask/stream")).toBe(true));
  });

  it("does not pull a reader who scrolled up down to new messages, and offers a jump button", async () => {
    let release!: () => void;
    const gate = new Promise<void>((r) => { release = r; });
    mockApi(studentRoutes());
    interceptFetch("/conversations/c-9", async () => {
      await gate;
      return reply({ conversation_id: "c-9", turns: [{ role: "student", text: "Earlier question" }, { role: "tutor", text: "Earlier answer" }] });
    });
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    try {
      renderApp("/courses/1/chat?c=c-9");
      await screen.findByLabelText("Your question");
      const main = screen.getByRole("main");
      Object.defineProperty(main, "scrollHeight", { value: 2000, configurable: true });
      Object.defineProperty(main, "clientHeight", { value: 500, configurable: true });
      main.scrollTop = 0;
      fireEvent.scroll(main);
      scrollIntoView.mockClear();
      release();
      expect(await screen.findByText("Earlier answer")).toBeInTheDocument();
      expect(scrollIntoView).not.toHaveBeenCalled();
      await userEvent.setup().click(screen.getByRole("button", { name: "Jump to the latest message" }));
      expect(scrollIntoView).toHaveBeenCalled();
    } finally {
      delete (Element.prototype as Partial<Element>).scrollIntoView;
    }
  });
});

describe("my progress", () => {
  it("shows bands only and the read-only plan, and records the acknowledgement", async () => {
    const visibility = { mode: "B", acknowledged: false, opted_out: false, visible_to_instructor: false };
    const calls = mockApi(studentRoutes({
      "GET /courses/1/me/profile": () => ({
        personalized: true, preferences: { sequencing: "example_first", detail: "concise" },
        modules: [{ module_id: 10, code: "M1", title: "Ohm's law", kcs: [{ kc_id: "K1", name: "Resistance", band: "intermediate" }], misconceptions: [] }],
        visibility, plan: { focus_kcs: ["K1"], goal: "advanced", notes: "Practise with circuits.", updated_at: "2026-11-02T00:00:00Z" },
      }),
      "POST /courses/1/me/visibility": () => ({ ...visibility, acknowledged: true, visible_to_instructor: true }),
    }));
    renderApp("/courses/1/progress");
    expect(await screen.findByText("Resistance")).toBeInTheDocument();
    expect(screen.getByText("intermediate")).toBeInTheDocument();
    const plan = screen.getByText("Learning plan").closest("[data-slot=card]") as HTMLElement;
    expect(within(plan).getByText("Practise with circuits.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save plan/ })).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "I understand and agree" }));
    await waitFor(() => expect(calls.find((c) => c.path === "/courses/1/me/visibility")?.body).toEqual({ action: "acknowledge" }));
  });

  it("offers an opt-in again after an opt-out", async () => {
    mockApi(studentRoutes({
      "GET /courses/1/me/profile": { personalized: false, modules: [], visibility: { mode: "B", acknowledged: true, opted_out: true, visible_to_instructor: false } },
    }));
    renderApp("/courses/1/progress");
    expect(await screen.findByRole("button", { name: "Share again" })).toBeInTheDocument();
    expect(screen.getByText("Your instructor cannot see your progress")).toBeInTheDocument();
  });
});

describe("cloud notice", () => {
  it("is not shown when the course is local-only", async () => {
    mockApi(studentRoutes({ "GET /courses": [{ ...COURSE, local_only: true }] }));
    renderApp("/courses/1/chat");
    await screen.findByLabelText("Your question");
    expect(screen.queryByText(/may be sent to a cloud model/)).not.toBeInTheDocument();
  });
});

describe("delete my learning data", () => {
  it("explains what is deleted and calls the endpoint only after confirming", async () => {
    const calls = mockApi(studentRoutes({ "DELETE /courses/1/me/learning-data": () => new Response(null, { status: 204 }) }));
    renderApp("/courses/1/progress");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete my learning data in this course" }));
    expect(await screen.findByText(/Other courses are not affected/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    await user.click(screen.getByRole("button", { name: "Delete my data" }));
    expect(await screen.findByText("Your learning data in this course was deleted.")).toBeInTheDocument();
    const del = calls.find((c) => c.method === "DELETE")!;
    expect(del.path).toBe("/courses/1/me/learning-data");
    expect(del.headers["X-CSRF-Token"]).toBe("test-token");
  });
});

describe("SSE client", () => {
  it("parses split UTF-8, CRLF frames, progress and a final result", async () => {
    resetCsrf(`t`);
    const text = ': heartbeat\r\n\r\nevent: progress\r\ndata: {"stage":"embedding","status":"running","elapsed_ms":1}\r\n\r\n'
      + `event: result\r\ndata: ${JSON.stringify({ ...answer, answer: "réponse très claire — ünïcode ✓" })}\r\n\r\nevent: done\r\ndata: {}\r\n\r\n`;
    const bytes = new TextEncoder().encode(text);
    vi.stubGlobal("fetch", vi.fn(async () => new Response(new ReadableStream({ start(controller) {
      for (let i = 0; i < bytes.length; i += 7) controller.enqueue(bytes.slice(i, i + 7));
      controller.close();
    } }))));
    const events: RoutingEvent[] = [];
    const result = await askStream(COURSE.id, { question: "q", conversation_id: "", language: "en" }, (e) => events.push(e));
    expect(result.answer).toBe("réponse très claire — ünïcode ✓");
    expect(events.map((e) => e.type)).toEqual(["progress", "result"]);
  });

  it("reports an interrupted stream without inventing an answer", async () => {
    resetCsrf("t");
    vi.stubGlobal("fetch", vi.fn(async () => new Response('event: progress\ndata: {"stage":"embedding","status":"running","elapsed_ms":1}\n\n')));
    await expect(askStream(1, { question: "q", conversation_id: "", language: "en" }, () => undefined)).rejects.toThrow("before an answer");
  });

  it("surfaces a server error event", async () => {
    resetCsrf("t");
    vi.stubGlobal("fetch", vi.fn(async () => new Response('event: error\ndata: {"detail":"Cloud unavailable"}\n\n')));
    await expect(askStream(1, { question: "q", conversation_id: "", language: "en" }, () => undefined)).rejects.toThrow("Cloud unavailable");
  });

  it("fetches a fresh CSRF token once when the server rejects the old one", async () => {
    resetCsrf("stale");
    const seen: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith("/auth/csrf")) return reply({ csrf_token: "fresh" });
      seen.push((init?.headers as Record<string, string>)["X-CSRF-Token"]);
      return seen.length === 1 ? reply({ detail: "bad token", code: "csrf_failed" }, 403)
        : sse(["result", answer], ["done", {}]);
    }));
    await askStream(1, { question: "q", conversation_id: "", language: "en" }, () => undefined);
    expect(seen).toEqual(["stale", "fresh"]);
  });
});

describe("suggested questions (V22 B2)", () => {
  it("puts the English question in the box in the French interface", async () => {
    mockApi(studentRoutes());
    renderApp("/courses/1/chat", "fr");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Que devrais-je étudier en premier ?" }));
    expect(screen.getByRole("textbox", { name: /question/i })).toHaveValue("What should I study first?");
  });
});
