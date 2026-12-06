/** Q10: after a new deployment, a page that is still open asks for the chunks of the old build (a lazy page,
 * Markdown), which no longer exist. Vite then emits `vite:preloadError`; reload once so the page gets the new
 * build. A second failure soon after is a real outage, not a new build: let the error show instead of looping. */
export const RELOAD_KEY = "scholarmind-chunk-reload";
const WINDOW_MS = 30_000;

export function reloadForNewBuild(
  event: Event,
  storage: Pick<Storage, "getItem" | "setItem"> = window.sessionStorage,
  reload: () => void = () => window.location.reload(),
  now: number = Date.now(),
): boolean {
  let last = 0;
  try {
    last = Number(storage.getItem(RELOAD_KEY)) || 0;
  } catch {
    return false; // no storage: cannot tell a new build from a loop
  }
  if (now - last < WINDOW_MS) return false;
  try {
    storage.setItem(RELOAD_KEY, String(now));
  } catch {
    return false;
  }
  event.preventDefault();
  reload();
  return true;
}
