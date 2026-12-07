# To do

State of 2026-12-07. Every task of the v4 guide and of the v5, v6 and v7 plans is merged or decided, except the
items below. [docs/HANDOVER.md](docs/HANDOVER.md) says where each area stands; the guide's section 7.0
([docs/v4-implementation-guide.md](docs/v4-implementation-guide.md)) says how the plans fit together. Jira
project G1 tracks the same IDs.

## Deadlines (syllabus)

Reflection #2 (ethics, individual) 11/18 · video 11/25 · Design Day 12/3 · final report and handover to the client about 12/20 (the date on Brightspace counts).

## Open

| ID | Task | Owner | Status |
|---|---|---|---|
| V10 to V12 | Production on Prof. Abbas's AWS account with the domain, monitoring and backups; the production local model and the alert receiver | Z | waits for the AWS details; the single container (#185), the deployment check (Q12), attack checks (Q13) and backup scripts (Q15) are ready to run there |
| V17 | Browser test again on the production site; Q12, Q13 and Q15 again there | Z | after V10 |
| E4 | Privacy audit with the E6 cases (`eval/privacy-audit/run.py --e6`) reports LEAK: a name the student gives in lower case ("hey its …") and a grade statement ("a 41 on the midterm") reach the cloud request, and values the filter misses stay in the stored rows (the sanitized question). The API v2 audit (Q11, #187) has 0 leaks | Z | open; the next privacy task (G1-57). Rule 4: E6 is re-run with any rule change |
| — | Manual screen reader check (web audit leftover) | T, Z | a person with a screen reader; the automated part is merged (#239) |
| — | The 30 revised diagnostic items: apply the AI review's suggestions or not, and the audience (undergraduate or medical school) with the client; a person approves them (`docs/review/AI_REVIEW_2026-11-22.md`) | Z | to decide with the client |
| — | `vite` / `vitest` major update (dev-only advisories) | T, Z | open |
| T12 | Routing, frontend and web search handover notes | T | manuals done; the notes go into the handover |
| — | Final report (about 12/20) and the handover to Prof. Abbas | all | open |

## Known limits (accepted)

- A badly garbled question ("wen dose the cours end?") can still miss the syllabus (S14); its paraphrase is
  found at rank 1.
- A course question the material does not answer is answered locally from general knowledge, labelled as such
  in the answer (M2, #237); 15 of 181 questions in G1-99 (#234).
- Q9 (speed) went to the next group.

## Not this term

Targeted material for single students (only the learning plan with notes now); a Chinese interface or further Chinese input work (Z, 2026-12-06); the
individual view by the student's choice (V23, dropped by Z on 2026-12-07; mode B stays off). Tests and demos use
the eight open course packs in `data/demo_courses/`.

## Waiting for others

- Prof. Abbas: the AWS account and region (V10), the domain (V11), the alert receiver (V12), which handover items he wants.
- Z: the production local model (V12).
