/** Check item options in a random order, lettered A, B, C... as they are shown (M-7). The stored letter
 *  (`key`) is what goes to the server, so grading stays on the stored answer key; `label` is what the student
 *  sees. A fixed A-D order lets students learn where the answer usually sits. */
export type ShownOption = { key: string; label: string; text: string };

export function shuffleOptions(options: Record<string, string>, random: () => number = Math.random): ShownOption[] {
  const entries = Object.entries(options).sort(([a], [b]) => a.localeCompare(b));
  for (let i = entries.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [entries[i], entries[j]] = [entries[j], entries[i]];
  }
  return entries.map(([key, text], n) => ({ key, label: String.fromCharCode(65 + n), text }));
}

/** The letter a stored option was shown under. */
export const shownLabel = (shown: ShownOption[], key: string) => shown.find((o) => o.key === key)?.label ?? key;
