# Drafts may write new examples; facts stay from the material (X8)

Agreed by Z on 2026-12-06 (v6 plan section 2, v7 plan). Implemented with this note; the comparison is in
[eval/x8-drafts/](../../eval/x8-drafts/).

## 1. The problem

Every tier 1 instructor draft (project ideas, sample proposal, FAQ, custom), local and cloud, got one rule:
"Use only the supplied material; do not invent facts, dates, citations, or policies", and a custom draft
added "from the passages only ... say so instead of inventing it". A request for a worked example on a
lecture that has none (lecture 3 of 6.002 in the 2026-12-01 test) returned "the material has no example" on
both models: the rule did not tell a new example apart from an invented fact.

## 2. The rule

What a draft may write depends on what it is, not on the model:

| May be new | Never invented |
|---|---|
| worked examples, practice questions with solutions, analogies, scenarios, built on the concepts, definitions and formulas of the passages; numbers worked out step by step | dates and deadlines, grading, requirements and policies, citations, facts and numbers the material does not state |

A custom request that needs a fact the passages do not give (a due date, a grading weight) still gets "the
material does not say" in the draft, with a placeholder in square brackets for the instructor. The FAQ
guidance ("never invent dates, grading policies, or requirements") is unchanged.

Three details came from the comparison (section 5):

- the rule names "grading weights or rubrics, point values": the first run invented a rubric (50/30/20) in
  an announcement;
- the draft shows only the clean final solution, never the model's corrections: asked to "check" its
  numbers, the 9B model wrote "Wait, let's re-evaluate" into the draft; and a custom draft writes only what
  was asked;
- tier 1 local drafts get 4096 output tokens (the limit of the structure and quiz drafts) instead of the
  2048 of an answer, which cut most worked examples before their last solution; and a custom draft may cite
  no passage (a draft that only says the material lacks the due date was rejected).

Tier 2 drafts (KCs, check items, misconceptions) are the course's structure, not teaching text: they keep the
strict rule.

## 3. Both models, with a note

Z decided that the local model gets the new rule too, with a note:

- **Choosing the model** (AI assistant form, local option selected): "The local model has limited ability:
  its worked examples and exercises may contain mistakes. For public material, the cloud model writes better
  drafts." Shown only where the cloud option is offered (not in a local-only course).
- **On a tier 1 draft written by the local model**: "Written by the local model, which has limited ability:
  check the examples, exercises and their solutions before you use them." (warning)
- **On a tier 1 draft written by the cloud model**: "The examples and exercises are written by the AI: check
  them before you use them." (information)

The model of a draft is `sources.model` of `AiDraftOut` ("cloud" only for a confirmed cloud draft, V16), so no
API change. English and French texts.

## 4. What does not change

Prompt text, the local output limit, the empty citation of a custom draft and the notes only: no privacy
rule, no cloud gate change (cloud drafts are still for public
material only, confirmed by the instructor, never in a local-only course), no API change, and a draft is
still instructor-only until accepted.

## 5. How it is measured

`eval/x8-drafts/`, the V16 method before (main) and after (this change), the same retrieved passages for both:

- five modules of three open course packs (lecture 3 of 6.002 among them), each with three requests X8
  allows (a worked example, three practice questions with solutions, an analogy), one it must still refuse
  to invent (an announcement with the assignment's due date, grading weight and late policy), and an FAQ;
  drafted by the local model (Qwen3.5-9B on vLLM);
- the same five tasks on V16's fictional module with the local and the cloud model (only fictional text goes
  to the cloud model);
- each draft read and scored: usable (does what was asked, correct), refused (says the material has none),
  invented facts (dates, grading, requirements or numbers not in the passages, and wrong solutions).
