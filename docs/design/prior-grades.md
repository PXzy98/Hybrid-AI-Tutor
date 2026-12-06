# Starting the learner profile from earlier grades (C3, G1-230)

Proposal for Prof. Abbas and Z to decide. Design only.

## 1. The problem

At the weekly meeting, Prof. AlRidhawi reminded the team of a request from the start of the project.
Assume the tutor can see a student's earlier grades and attainment levels in selected subjects, and use
them to build a more detailed learner profile so it can adapt its answers sooner. Today the tutor starts
with consent, two preference questions and a short diagnostic. Until a student answers questions in the
course, the diagnostic may be the only direct evidence of what they know, and it covers only some topics.

## 2. What the tutor knows today

- Personalize (`pages/student/Start.tsx`) asks for consent, sequencing and detail preferences, and a
  short diagnostic from the selected module's published check items. Consent and preferences are global.
  Diagnostic answers update knowledge in the current course. The student can skip the diagnostic.
- The learner model tracks mastery per knowledge component (KC). Onboarding answers are `diagnostic`
  evidence. Graded checks and KC-linked quiz answers are `strong` evidence for consenting students.
  Both use `slip` and `guess`. Strong evidence also applies `learn`. Questions can supply `weak` evidence
  through the understand step when `learner.weak_evidence` is enabled. It ships off.
- The shipped `course` model layers Bayesian Knowledge Tracing (BKT) with an ability estimate from
  graded answers in this course. It shifts the starting `p_mastery` of unseen KCs and caps displayed
  mastery by prerequisites. The raw estimate is the one used in updates.
- S13 (`feat/S13-course-profile`) is pending. It moves the diagnostic to one onboarding per course,
  draws items across modules and adds a course-level summary above the module detail. C3 can be decided
  now. Build the student flow against S13 once it lands.

Current learner entry points are in [`api/v2/learner.py`](../../backend/app/api/v2/learner.py) and
[`app/learner/`](../../backend/app/learner/).

## 3. What to collect and where it comes from

| Form | What it tells the tutor | Cost |
|---|---|---|
| One grade band per named prerequisite course or subject | Some indication of readiness for the KCs that depend on that subject | A short list and a course-specific mapping |
| One attainment level per topic | More specific evidence when the earlier assessment uses comparable topics | Requires topic-level records and a mapping between the two sets of topics |

Use one grade per named prerequisite for the first version. For example, the fictional record
`PREREQ-101: B+` is one signal for the KCs that use that prerequisite. Keep its normalized grade for
student review and map it to a broad band for calculation. Accept only codes and grades from the
receiving course's approved list. If a grade is missing or its scale is unknown, use the usual prior.

| Source | How it would work | Decision proposed |
|---|---|---|
| Instructor or admin CSV | One upload per receiving course. Match a student e-mail or supported ID against active membership in that course. Each row has the identifier, subject code and grade. | Start with account e-mail. Reuse the roster's matching rules without creating or enrolling accounts. |
| Student entry | On Personalize, a student could select the subject and enter a grade from the same list. | Keep as a later option for courses without a CSV. Include review and correction in the first version. |
| University systems | An approved integration would need a data-sharing agreement, service access, identity matching, and ongoing support for the university's records and grading scales. | Out of scope for this project. A link to the course in a university system does not grant access to grades. |

For the demo, use fictional student accounts, grades and prerequisite codes with one of the existing
open demo courses. The instructor or admin uploads only after students have opted in for that course.
The upload is processed in memory with a size limit. A malformed file gets a generic error and no writes.
Rows that cannot be matched or used are skipped and never staged. The response confirms that the file
was processed, with no row results or counts that could reveal a student's consent or stored grade.

## 4. How a grade affects the starting estimate

The course owner proposes a mapping for review before importing. Each allowed subject names a short
list of active KC codes in the receiving course. Use a subject only where its coverage supports the KC
directly. For example, `PREREQ-101` might affect `foundation-1` and `foundation-2` in a fictional
course. Other KCs keep their usual estimates. If two mapped subjects apply to the same KC, average
their adjustments so adding records cannot make the prior stronger. Retired KCs are ignored.

| Earlier result on an approved scale | Proposed shift on the log-odds of mastery |
|---|---|
| Upper band (for example, B+ on the demo scale) | `+0.25` at most |
| Middle band | `0` |
| Lower band | `-0.25` at most |
| Missing grade or no mapping | `0` |

For an unseen KC in `course`, start with the existing `shifted_prior` from
`learner.bkt_defaults.p_init` and `learner.course_model.ability_weight`. The ability estimate still comes
from graded answers in the current course using `ability_gain`. In plain `bkt`, start at `p_init`. Apply
the grade shift to the log-odds of the current uncapped, evidence-only `p_mastery`, then convert it
back to a probability. At the shipped `p_init` of `0.20` and zero course ability, the two extremes are about
`0.16` and `0.24`. One correct diagnostic answer moves `0.20` to about `0.47` with default `slip` and
`guess`, before any learning step. Cap the shift at half the smallest absolute log-odds change from
a correct or incorrect answer at any applicable item level, using `slip`, `guess` and `bkt_by_level`.
Include the weak likelihood ratio in the cap when weak evidence is enabled. A zero cap or the
`rule` model uses the usual estimate.

| Graded observations on the KC (`n_obs`) | Share of the grade shift still used |
|---|---|
| 0 | Full bounded shift |
| 1 | Half |
| 2 or more | Zero |

Compute the shift only when reading the student's estimate for display or trusted local tutoring.
Keep stored KC states and the evidence log based on course observations alone. The grade adjustment
adds no observation, ability update or learning step. The existing weak updates, if enabled, still
apply to the underlying estimate and do not count towards `n_obs`. Keep grade adjustments out of
prerequisite propagation so a grade for one KC cannot extend its effect to other KCs. Apply the existing
prerequisite cap to the grade-aware estimate using evidence-only prerequisite values.

On Personalize and My progress, show the source and explain that this is an estimate until the student
does work in the course. An unseen KC still reads as unassessed. In
trusted local generation, a small hint can suggest a short refresher for a relevant KC, even if the
estimate stays in the same level band. Keep the grade, subject and import source out of model prompts.
A grade assigns no fixed level, misconception or learning plan. Correction or removal takes effect on the next read without replaying evidence.

## 5. Privacy and permissions

The existing learning consent is required first. Add a separate, optional choice for using earlier
grades in this course. Existing consent alone does not authorize import. With either consent missing,
no grade, file or pending match is stored. Store accepted records by `(course_id, student_id, subject)`
using the internal student ID and normalized grade. The uploaded identifier is used for matching only.

| Boundary | Rule for this feature |
|---|---|
| Course access | The backend checks the course role on each endpoint. A course instructor or admin can upload. An active student reads and changes only their own rows, keyed from the session. |
| Models (AGENTS rule 2) | Only the trusted local connection may receive grade-derived estimates or teaching hints. `CloudRequest` keeps its current fields and builds even coarse labels from the evidence-only view. Routing, retrieval, web search and cloud retries use the evidence-only context. Grade-aware hints stay out of shared topic levels and conversation history sent to external models. |
| Logs (rule 1) | No grades, imported identities, grade-derived estimates, request bodies or CSV rows in logs, traces, metrics, audit details or error messages. Keep `privacy.log_raw_text` false. |
| Instructor view | Statistics only. Give uploaders no readback, status by student or way to see corrections. Class summaries, insights, instructor AI and exports use evidence-only data. Earlier grades and grade-derived estimates stay out of individual instructor views if those are enabled later. |
| Student control | Personalize shows the imported subject, grade and source. The student can correct or remove a record and turn off grade use. Turning it off removes the course's grade records. Repeating an import cannot replace a correction or restore a removed subject without the student's explicit permission. |

Extend the existing **Delete my learning data** action (`DELETE .../me/learning-data`) to delete the
course's grade rows, course grade consent and any import controls for those rows. Global consent
withdrawal deletes this data across courses. Account deletion and end-of-term cleanup remove it in
their usual scope. No earlier grades are carried into a new term or included in its exports.

An import checks membership and both consents at write time. It must serialize with withdrawal,
student edits and term cleanup, so an upload in flight cannot restore deleted data. Make repeated
uploads idempotent. Keep any per-subject import block private and under the same deletion rules.

## 6. What changes where

Paths under `...` below start with `/api/v2/courses/{course_id}`. The endpoint names are proposed.
Keep changes additive in API v2 and leave v1 frozen (AGENTS rule 8).

| Area | Change | Rough size |
|---|---|---|
| Storage and course access (Z) | Add grade rows and course opt-in with an Alembic migration. Use active roster matching and wire deletion through the existing course and account paths. | Medium, one migration and deletion hooks |
| Learner and API (S, with Z on privacy) | Add the course mapping and read-time shift in `app/learner/`. In `api/v2/learner.py`, add `POST .../prior-grades/import` for uploads and `GET/PUT .../me/prior-grades` for the student's list, consent, corrections and removals. | Medium, three API operations and learner tests |
| Local answer path and cloud gate (Z) | Use the grade-aware view only for trusted local generation. Keep `app/llm/cloud_guard.py` on the evidence-only view, including `to_cloud_labels()`. | Small, one additional read path and boundary tests |
| Frontend (T) | Add a CSV form on instructor Members and a review and consent section on student Personalize (`Start.tsx`). Link from My progress (`Progress.tsx`). Regenerate the API types. | Medium, two forms and a link |

Tests for each new operation (AGENTS rule 9) cover the allowed role, an instructor from another
course, another student, and a logged-out caller. For a `/me` operation the other student can use their
own rows only. Try sending a different student's ID and verify it gives no access. Test a
same-course instructor and an admin on the student-only operations as well.

With fictional records and fake models, compare before and after import. Check the intended KC shift,
fade after graded answers, and immediate removal of its effect. Check that no-consent upload stores
nothing, that deletion beats an in-flight import, and that changing the grade alone changes neither
the `CloudRequest` (including labels) nor instructor outputs. Check that logs and traces contain no
grade data and that retry and fallback paths never pass the grade-aware view to an external model. If a privacy rule changes,
rerun E6 (`eval/privacy-filter/`) and require results at least as good as the baseline.

## 7. Decisions for Prof. Abbas and Z

1. **Prof. Abbas:** Which prerequisite subjects should the first course accept?
2. **Prof. Abbas:** Which source should the first pilot use, instructor/admin CSV or student entry?
3. **Prof. Abbas:** Which grade scale should the first pilot accept?
4. **Z:** Approve a separate opt-in for earlier grades in each course?
5. **Z:** Approve the proposed maximum shift of 0.25 log-odds on a KC?
6. **Z:** Approve fading the shift to zero after two graded observations on that KC?
7. **Z:** Approve excluding grade-derived estimates from class aggregates as well as individual views?

## 8. Out of scope

- Transcript uploads, university system integration, cross-course lookup and a permanent grade history.
- Inferring KCs from transcripts or course titles with a model, or letting a grade stand in for the diagnostic.
- Using past grades for assessment, access, ranking, instructor intervention or course placement.
- Building a topic-level attainment editor or changing the knowledge model or visibility policy.
