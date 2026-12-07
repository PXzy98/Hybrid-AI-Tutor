import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { CheckItem } from "../api/endpoints";
import { resetCsrf } from "../api/client";
import CheckCard from "../components/CheckCard";
import { shuffleOptions } from "../lib/shuffle";

const ITEM: CheckItem = {
  id: "HBP.1-q3",
  kc_id: "HBP.1",
  stem: "Why is high blood pressure often called a 'silent' condition?",
  options: { B: "It only matters in older adults", A: "It can only be measured while asleep",
             D: "It always causes headaches", C: "It often causes no noticeable symptoms" },
};

function renderCard() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <CheckCard courseId={1} item={ITEM} />
    </QueryClientProvider>,
  );
}

beforeEach(() => resetCsrf());
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe("CheckCard", () => {
  it("renders the four options lettered A to D, without any answer key", () => {
    vi.spyOn(Math, "random").mockReturnValue(0.999); // keeps the stored order
    renderCard();
    const radios = screen.getAllByRole("radio");
    expect(radios.map((r) => (r as HTMLInputElement).value)).toEqual(["A", "B", "C", "D"]);
    expect(screen.queryByText(/correct/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/answer is/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check answer" })).toBeDisabled();
  });

  it("submits the chosen option and shows the server's verdict", async () => {
    const fetchMock = vi.fn(async (url: string) => url.endsWith("/auth/csrf")
      ? new Response(JSON.stringify({ csrf_token: "t" }))
      : new Response(JSON.stringify({
        correct: false, correct_choice: "C", explanation: "Many people feel well.", kc_id: "HBP.1",
        kc_level: "basic", kc_band: "basic", next_kc: { kc_id: "HBP.1", name: "What blood pressure numbers mean", reason: "r" },
      }), { status: 200, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    // shown order B, C, D, A: the stored D ("headaches") is shown as C, the stored answer C as B
    vi.spyOn(Math, "random").mockReturnValue(0);
    const user = userEvent.setup();
    renderCard();
    expect(screen.getByText("It often causes no noticeable symptoms").parentElement).toHaveTextContent(/^B\./);

    await user.click(screen.getByLabelText(/It always causes headaches/));
    await user.click(screen.getByRole("button", { name: "Check answer" }));

    const [url, init] = fetchMock.mock.calls.find(([u]) => !u.endsWith("/auth/csrf"))! as unknown as [string, RequestInit];
    expect(url).toBe("/api/v2/courses/1/check");
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(JSON.parse(init.body as string)).toEqual({ item_id: "HBP.1-q3", choice: "D" });
    expect((init.headers as Record<string, string>)["X-CSRF-Token"]).toBe("t");

    expect(await screen.findByText("Not quite. The answer is B.")).toBeInTheDocument();
    expect(screen.getByText("Many people feel well.")).toBeInTheDocument();
    expect(screen.getByText(/What blood pressure numbers mean/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Check answer" })).not.toBeInTheDocument();
    for (const radio of screen.getAllByRole("radio")) expect(radio).toBeDisabled();
  });
});

describe("shuffleOptions (M-7)", () => {
  it("keeps every option with its stored letter and letters them in the shown order", () => {
    const shown = shuffleOptions(ITEM.options);
    expect(shown.map((o) => o.label)).toEqual(["A", "B", "C", "D"]);
    expect(Object.fromEntries(shown.map((o) => [o.key, o.text]))).toEqual(ITEM.options);
  });

  it("does not always put the same option first", () => {
    const first = new Set(Array.from({ length: 200 }, () => shuffleOptions(ITEM.options)[0].key));
    expect(first.size).toBeGreaterThan(1);
  });
});
