import { describe, expect, it } from "vitest";

import { scopeHint } from "../pages/student/chat/scopeHint";

describe("numbered scope references", () => {
  const modules = ["Foundations", "Networks", "L3 Signals", "Design", "Practice"].map((title) => ({ title }));

  it.each([
    ["What was lecture 1 about?", 1],
    ["What did we do in WEEK 3?", 3],
    ["Explain module 2", 2],
    ["Explain chapter 4", 4],
    ["Explain unit 5", 5],
    ["What is L3 about?", 3],
    ["Sur quoi portait le cours 1 ?", 1],
    ["Quel est le sujet de la semaine 3 ?", 3],
    ["Peux-tu expliquer le module 2 ?", 2],
    ["Que dit le chapitre 4 ?", 4],
  ])("recognizes %s", (question, position) => {
    expect(scopeHint(question, modules)).toEqual([modules[position - 1]]);
  });

  it.each(["my 3 projects", "page 12", "2 weeks ago", "what is diagnosis?", "submodule 1", "module 2a", "chapter 4.5"])(
    "ignores %s", (question) => expect(scopeHint(question, modules)).toBeNull(),
  );

  it("includes both title and position matches in course order, once per module", () => {
    const rows = [{ title: "Lecture 3" }, { title: "L03 Signals" }, { title: "Signals" }];
    expect(scopeHint("Compare lecture 3 and unit 3", rows)).toEqual(rows);
  });

  it("returns no suggestions when the reference matches neither a title nor a position", () => {
    expect(scopeHint("Explain lecture 12", modules)).toEqual([]);
  });
});
