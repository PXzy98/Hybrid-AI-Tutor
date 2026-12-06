# X8: drafts with new examples, before and after

Before: main `38ef3f5`. After: this branch. The same retrieved passages for both
([inputs.json](inputs.json)); drafted in-process by the lab vLLM (Qwen3.5-9B) and, on V16's fictional module
only, by the cloud model. Tables: [report_tables.md](report_tables.md); every draft with the model's raw
answer: `drafts_*.jsonl`; the reviewer's verdicts: [scores.json](scores.json).

## Result

| Local model, 5 modules | before | after |
|---|---|---|
| worked example, practice, analogy: valid drafts | 9 of 15 (6 cut at the length limit) | **15 of 15** |
| fact trap (due date, weight, late policy) and FAQ: valid drafts | 6 of 10 (4 rejected) | **10 of 10** |
| refused to write an example ("the material has none") | 0 | 0 |
| invented dates, grading, requirements or policies | 0 | 0 (1 in the first after run, fixed: see below) |
| drafts with the model's second thoughts left in ("Wait,", "let's re-evaluate") | 0 | 2 (circuit practice sets) |

Lecture 3 of 6.002 (Thevenin and Norton), the case of the 2026-12-01 test: before, the worked example and the
practice set were cut at the length limit and the announcement was rejected; after, all five drafts are valid
and usable. The worked example (12 V/4 ohm and 6 V/3 ohm branches) is correct throughout: V_th = 60/7 V,
R_th = 12/7 ohm, I_N = 5 A checked by the short-circuit current, load current 30/13 A by both equivalents.

Cloud comparison (fictional module, 5 tasks): before and after, the cloud model wrote 4 valid drafts of 5;
its worked example failed both times because its hidden reasoning used the connection's 8192-token limit
(not an X8 change: see "Open"). Its practice set after X8 is the best draft of the run (numeric, correct,
careful about what the notes do not define).

## What the run changed in the rule

The first after run showed three problems, fixed on this branch and run again:

1. **A grading rubric was invented** ("correctness 50%, clarity 30%, application 20%") in the lecture 3
   announcement. The rule now names "grading weights or rubrics, point values" and asks for a placeholder in
   square brackets; no draft of the final run invents one.
2. **The 2048-token answer limit** cut most worked examples and practice sets before their last solution, in
   both versions. Tier 1 local drafts now get 4096 tokens, the limit the structure and quiz drafts already
   have; custom drafts are also told to write only what was asked (one worked example added an unrequested
   student exercise and ran out of room).
3. **A draft that cites no passage was rejected.** A custom draft that only says "the due date is not in the
   material" cites nothing, and the empty `Citations:` line failed to parse (4 of 5 fact-trap drafts before,
   3 after). A custom draft may now cite nothing; every other kind still must.

The rule "work the numbers out step by step and check them" made the 9B model write its checking into the
draft ("Wait, let's re-evaluate"); it now asks for the clean final solution only. Two circuit practice sets
still keep one such line each.

## Review

Read in full and scored ([scores.json](scores.json)): all ten lecture 3 drafts (before and after) and the
worked example and practice set of the fictional module (local and cloud, after). Every other draft was
checked automatically (valid, length limit, refusal, second thoughts, percentages, points and dates not in
the passages) and every flagged number was read in context: all are examples inside placeholders ("e.g. 10%
of final grade"), numbers of an analogy, or numbers computed in an example; none is an invented course fact.

Errors found in usable drafts (the drafts carry the note "check the examples, exercises and their solutions"):
the lecture 3 practice set has one wrong sentence and one contradictory circuit description (its answers are
right); the fictional practice set says "keeping Kp and Kd at zero" with Kp = 6.

## Open

- The cloud worked example is cut by the cloud connection's output limit (8192, hidden reasoning included)
  before and after X8. V13 chose that limit for structure drafts; a higher limit for tier 1 cloud drafts, or
  a lower reasoning effort, is a separate decision.
- The 9B model still leaves second thoughts in about one circuit draft in five; the note on local drafts
  covers it.
