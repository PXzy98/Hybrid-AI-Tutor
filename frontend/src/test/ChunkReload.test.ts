import { describe, expect, it, vi } from "vitest";

import { RELOAD_KEY, reloadForNewBuild } from "../chunkReload";

function memory(initial: Record<string, string> = {}) {
  const data = { ...initial };
  return { getItem: (k: string) => data[k] ?? null, setItem: (k: string, v: string) => { data[k] = v; }, data };
}

describe("Q10 a missing chunk after a new deployment", () => {
  it("reloads the page once and marks the error handled", () => {
    const storage = memory();
    const reload = vi.fn();
    const event = new Event("vite:preloadError", { cancelable: true });
    expect(reloadForNewBuild(event, storage, reload, 100_000)).toBe(true);
    expect(reload).toHaveBeenCalledOnce();
    expect(event.defaultPrevented).toBe(true);
    expect(storage.data[RELOAD_KEY]).toBe("100000");
  });

  it("does not loop when the chunk is still missing right after the reload", () => {
    const storage = memory({ [RELOAD_KEY]: "100000" });
    const reload = vi.fn();
    const event = new Event("vite:preloadError", { cancelable: true });
    expect(reloadForNewBuild(event, storage, reload, 105_000)).toBe(false);
    expect(reload).not.toHaveBeenCalled();
    expect(event.defaultPrevented).toBe(false);
  });

  it("reloads again for a later deployment", () => {
    const reload = vi.fn();
    const event = new Event("vite:preloadError", { cancelable: true });
    expect(reloadForNewBuild(event, memory({ [RELOAD_KEY]: "100000" }), reload, 200_000)).toBe(true);
    expect(reload).toHaveBeenCalledOnce();
  });

  it("does nothing when session storage is blocked", () => {
    const reload = vi.fn();
    const blocked = { getItem: () => { throw new Error("blocked"); }, setItem: () => {} };
    expect(reloadForNewBuild(new Event("vite:preloadError"), blocked, reload, 1)).toBe(false);
    expect(reload).not.toHaveBeenCalled();
  });
});
