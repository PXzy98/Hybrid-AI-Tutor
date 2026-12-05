import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api/client";
import { ErrorNote } from "../components/common";
import { I18nProvider } from "../i18n";
import MessageList, { SLOW_AFTER_MS, type Message } from "../pages/student/chat/MessageList";
import { mockApi, renderApp, reply } from "./helpers";

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

// Q6: what a student sees when the model or the database is down
describe("failure behaviour", () => {
  const list = (pending: boolean, partial = "", lang: "en" | "fr" = "en") => (
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter><I18nProvider lang={lang}>
        <MessageList courseId={1} messages={[{ role: "student", text: "Q" }] as Message[]} partial={partial}
                     pending={pending} loadingHistory={false} historyError={null}
                     onSuggest={() => undefined} onRetry={() => undefined}><div /></MessageList>
      </I18nProvider></MemoryRouter>
    </QueryClientProvider>
  );

  it("says so when an answer takes longer than usual, and only then", () => {
    vi.useFakeTimers();
    const { rerender } = render(list(true));
    expect(screen.queryByText(/taking longer than usual/)).toBeNull();
    act(() => { vi.advanceTimersByTime(SLOW_AFTER_MS - 1000); });
    expect(screen.queryByText(/taking longer than usual/)).toBeNull();
    act(() => { vi.advanceTimersByTime(1000); });
    expect(screen.getByText(/taking longer than usual/)).toBeVisible();
    rerender(list(true, "The first words"));  // the answer started: no more waiting notice
    expect(screen.queryByText(/taking longer than usual/)).toBeNull();
  });

  it("says it in French too", () => {
    vi.useFakeTimers();
    render(list(true, "", "fr"));
    act(() => { vi.advanceTimersByTime(SLOW_AFTER_MS); });
    expect(screen.getByText(/plus de temps que d’habitude/)).toBeVisible();
  });

  it("names a database outage in plain words", () => {
    const error = new ApiError(503, "The service is briefly unavailable. Please try again in a minute.", "unavailable");
    render(<I18nProvider lang="fr"><ErrorNote error={error} /></I18nProvider>);
    expect(screen.getByRole("alert")).toHaveTextContent("Le service est brièvement indisponible.");
  });

  it("tells a logged-in user the service is briefly unavailable, not that the server is unreachable", async () => {
    const down = reply({ detail: "The service is briefly unavailable. Please try again in a minute.", code: "unavailable" }, 503);
    mockApi({ "GET /auth/me": () => down.clone() });
    renderApp("/courses");
    expect(await screen.findByRole("alert")).toHaveTextContent("The service is briefly unavailable.");
  });
});
