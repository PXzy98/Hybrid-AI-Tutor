# Y21: questions about the course itself, routed local (2026-12-06)

105 questions (README): 88 on the eight open course packs, 17 on BMG5109. Before: `main` at 38ef3f5.
After: this branch. Same routing heads, thresholds and privacy defaults; the out-of-distribution gate is not
relaxed (`COURSE_SUPPORT` stays off).

## What changed

- **Router** (`SemanticRouter.course_local`): a question about the course itself goes local when it passes
  the capability gate (inside the training support, cloud head below threshold minus margin) and does not
  need current information, without the passage-by-passage QA support check. A question about the course
  itself is a logistics question (T5 head), or one the rule `app/routing/course_question.py` finds: a summary
  of a numbered lecture, week, session or recitation ("what is lecture 3 about?", "I missed week 5, what did
  it go over?"), or of the course or syllabus as a whole. It follows the `LOGISTICS_LOCAL` switch.
- **Retrieval** (`lecture_scope` in the retrieve step): "lecture N" is searched in the module whose title
  carries that number, as a concept question (its text before the syllabus). A course whose modules are
  titled by topic is not tied to a module by position (the 6th module of HST.035 is not its session 6): the
  question is retrieved as logistics, calendar and syllabus first.
- **Passages** (`select_passages(course=True)`): a course question routed local is answered from every
  retrieved course passage that passes the provenance checks; those the relevance model did not accept are
  marked unverified, as in the existing fallback.
- **Local prompt** (`COURSE_QUESTION_INSTRUCTION`): for a course question, answer only from the course
  material; if it does not give the date, number or rule, say so and suggest asking the instructor.

## Routing

| | Before | After |
|---|---|---|
| All questions routed local | 64 / 105 (61%) | **103 / 105 (98.1%)** |
| Open packs | 54 / 88 | 86 / 88 |
| BMG5109 | 10 / 17 | 17 / 17 |
| Answerable questions with the gold file retrieved | 85 / 95 | 90 / 95 |

| Category | n | Before | After |
|---|---|---|---|
| syllabus (grading, textbook, prerequisites) | 31 | 25 | 31 |
| calendar | 14 | 10 | 13 |
| assignments | 12 | 10 | 12 |
| policy | 2 | 2 | 2 |
| what is lecture / week / session N about | 18 | 5 | 17 |
| summary of the course or syllabus | 9 | 0 | 9 |
| course name or code | 9 | 9 | 9 |
| not in the material | 10 | 3 | 10 |

| Course type | n | Before | After |
|---|---|---|---|
| biomedical_engineering (BMG5109) | 17 | 10 | 17 |
| computer_science | 22 | 14 | 21 |
| ece | 22 | 12 | 22 |
| life_science | 22 | 14 | 22 |
| medical_science | 22 | 14 | 21 |

The two that stay on the cloud do so by rules Y21 keeps: "I missed week 5, what did it go over?" (CS50x) is
outside the training support (unreliable; the out-of-distribution gate is not relaxed), and "when is the
drug evaluation paper due and how long should it be?" (HST.151) is marked by the freshness head as needing
current information, which keeps the evidence check, and no course file is marked verified current.

## Answers of the local model

The 103 local answers, by the trusted local vLLM with the app's prompt code, graded by the same model with
the S11 judge and then read by the reviewer (the judge grades its own answers, so the reviewer's reading
decides).

| | Judge | Reviewer |
|---|---|---|
| Correct (answerable: correct = 2; not in the material: says so) | 97 / 103 | **95 / 103 (92%)** |
| Not in the material: a date, rule or number made up as a course fact | - | **0 / 10** |

Where the reviewer differs from the judge:

- HST.151 "What is session 2 about?" and "What topics are in session 5?": the judge accepted "the material
  does not list it", but the calendar has both sessions; its row was not retrieved (the calendar says
  "SES #", the question "session"). Wrong, without an invented fact.
- BMG5109 "What is lecture 2 about?": the answer gives the syllabus's second major topic, not lecture note 2.
  The question is ambiguous in this course (topics and lecture notes are numbered differently); partly.
- BMG5109 "What grade do I need to pass the course?": says the material does not state it and to ask the
  instructor, then adds a general note ("in many university courses, a minimum of 50%..."), labelled as
  general, against the new instruction; partly.
- BMG5109 "Is there a final exam, and when is it?" and 6.006 "when is problem set 5 due?": the judge marked
  them wrong; they are right (the syllabus has one quiz and the project, no exam; the calendar gives only
  "week 7" for the problem set).

Remaining partly correct answers (no invented facts): two calendar questions where the row gives a week but
the model says the date is missing (6.006 quiz 2, 7.03 problem set 4), HST.151 "which session is the
midterm?", and "What is this course about?" for 7.03, whose syllabus has no course description.

## Routing reports

Y21 changes no head, threshold or training data: the capability gate of `eval/routing-ece` and
`eval/routing-bme` is unchanged, and so are their numbers. Over the routing data sets
(`data/routing/*.jsonl` and `questions_by_topic/`, 1,314 labelled questions) the course question rule
matches no question at all; the course path there is only the T5 logistics head, now without the QA
support check for capable questions. The one question labelled cloud that the head calls logistics (an
optimization exercise, in `seed.jsonl` and `migraine.jsonl`) fails the capability gate (cloud head 0.61),
so the Y21 path does not take it.

BMG5109's material and answers are not in the repository (aggregate numbers only).
