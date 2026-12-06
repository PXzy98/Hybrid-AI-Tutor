import { en } from "@/i18n/en";
import { fr } from "@/i18n/fr";

const terms = [en["chat.scopeHintTerms"], fr["chat.scopeHintTerms"]].join(" ").split(" ").join("|");
const reference = new RegExp(String.raw`(?:^|[^\p{L}\p{N}_])(?:(?:${terms})\s+|L)(\d+)(?![\p{L}\p{N}_]|\.\d)`, "giu");
const titleNumber = /(?:^|[^\p{L}\p{N}_])L?(\d+(?:\.\d+)?)(?![\p{L}\p{N}_]|\.\d)/giu;

export function scopeHint<T extends { title: string }>(question: string, modules: readonly T[]): T[] | null {
  const numbers = new Set(Array.from(question.matchAll(reference), (match) => Number(match[1])));
  if (numbers.size === 0) return null;
  return modules.filter((module, index) => numbers.has(index + 1)
    || Array.from(module.title.matchAll(titleNumber)).some((match) => numbers.has(Number(match[1]))));
}
