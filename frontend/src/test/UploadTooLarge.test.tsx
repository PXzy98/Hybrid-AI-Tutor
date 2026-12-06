import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, resetCsrf } from "../api/client";
import { api } from "../api/endpoints";
import { ErrorNote } from "../components/common";
import { I18nProvider } from "../i18n";
import { mockApi } from "./helpers";

afterEach(() => vi.unstubAllGlobals());

// Q13: the proxy refuses an upload over 25 MB with an empty 413; the instructor is told why
describe("an upload over the proxy's limit", () => {
  it("gets the code too_large", async () => {
    resetCsrf();
    mockApi({ "POST /courses/1/materials": () => new Response(null, { status: 413 }) });
    const error = await api.uploadMaterial(1, new File(["x"], "big.pdf"), null).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(413);
    expect(error.code).toBe("too_large");
  });

  it("is named in the error note, in English and French", () => {
    const error = new ApiError(413, "Something went wrong. Please try again.", "too_large");
    const { unmount } = render(<I18nProvider lang="en"><ErrorNote error={error} /></I18nProvider>);
    expect(screen.getByRole("alert")).toHaveTextContent("The file is too large to upload.");
    unmount();
    render(<I18nProvider lang="fr"><ErrorNote error={error} /></I18nProvider>);
    expect(screen.getByRole("alert")).toHaveTextContent("Le fichier est trop volumineux pour être envoyé.");
  });
});
