/** Check item options in a random order, lettered A, B, C... as they are shown (M-7). The stored letter
 *  (`key`) is what goes to the server, so grading stays on the stored answer key; `label` is what the student
 *  sees. A fixed A-D order lets students learn where the answer usually sits.
 *
 *  Options whose meaning depends on the order keep it:
 *  - "All of the above", "None of these", "Both of them" ... stay at their stored position (the others move
 *    around them), so "above" still means the options above;
 *  - when an option names other options by letter ("A and B", "option C"), or every option is a number or a
 *    range ("10 to 20", "< 5 mV"), the item keeps its stored order. */
export type ShownOption = { key: string; label: string; text: string };

const PINNED = /\b(all|none|both|neither)\b.*\b(above|below|these|those|them|options|answers|choices)\b/i;
const NAMES_A_LETTER = /\b(options?|answers?|choices?)\s+[A-H]\b|\b[A-H]\s*(,|and|or|&)\s*[A-H]\b/;
const NUMERIC = /^\s*[<>≤≥~≈±$€£+-]?\s*\d/;

/** Whether the item must keep its stored order as a whole. */
export function keepsOrder(options: Record<string, string>): boolean {
  const texts = Object.values(options);
  return texts.some((text) => NAMES_A_LETTER.test(text)) || (texts.length > 1 && texts.every((text) => NUMERIC.test(text)));
}

export function shuffleOptions(options: Record<string, string>, random: () => number = Math.random): ShownOption[] {
  const entries = Object.entries(options).sort(([a], [b]) => a.localeCompare(b));
  if (!keepsOrder(options)) {
    const free = entries.map((_, n) => n).filter((n) => !PINNED.test(entries[n][1]));
    const moved = free.map((n) => entries[n]);
    for (let i = moved.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [moved[i], moved[j]] = [moved[j], moved[i]];
    }
    free.forEach((n, i) => { entries[n] = moved[i]; });
  }
  return entries.map(([key, text], n) => ({ key, label: String.fromCharCode(65 + n), text }));
}

/** The letter a stored option was shown under. */
export const shownLabel = (shown: ShownOption[], key: string) => shown.find((o) => o.key === key)?.label ?? key;
