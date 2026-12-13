# To do

State of 2026-12-07. Every task of the v4 guide and of the v5, v6 and v7 plans is merged or decided, and so are the findings of the
acceptance test, except the items below. [docs/HANDOVER.md](docs/HANDOVER.md) says where each area stands; the guide's section 7.0
([docs/v4-implementation-guide.md](docs/v4-implementation-guide.md)) says how the plans fit together. Jira
project G1 tracks the same IDs.

## Open

| ID | Task | Owner | Status |
|---|---|---|---|
| V10 to V12 | Production on the client's AWS account with the domain, monitoring and backups; the production local model and the alert receiver | Z | waits for the AWS details; the single container (#185), the deployment check (Q12), attack checks (Q13) and backup scripts (Q15) are ready to run there |
| V17 | Browser test again on the production site; Q12, Q13 and Q15 again there | Z | after V10 |
| — | Manual screen reader check (web audit leftover) | T, Z | a person with a screen reader; the automated part is merged (#239) |
| — | The 30 revised diagnostic items of the medical demo topics (`content/topics/`): the audience (undergraduate or medical school) with the client; a person approves them | Z | to decide with the client |
| T12 | Routing, frontend and web search handover notes | T | manuals done; the notes go into the handover |
| — | Final report and the handover to the client | all | open |

## Known limits (accepted)

- A badly garbled question ("wen dose the cours end?") can still miss the syllabus (S14); its paraphrase is
  found at rank 1.
- A course question the material does not answer is answered locally from general knowledge, labelled as such
  in the answer (M2, #237); 15 of 181 questions in G1-99 (#234).
- E4 with the E6 cases (`eval/privacy-audit/run.py --e6`, run of 2026-12-06) still reports LEAK on contrived
  phrasings: a lower-case self-given name ("hey its …") and "5 points below the class average" reach the cloud
  request (2 of 261, was 10 of 272), and 7 such values stay in the student's own history (`session_turn.text`, 5
  also in `request_log.sanitized_question`). Z decided on 2026-12-07 not to fix it: students do not write to the
  tutor like this. The API v2 audit (Q11, #187) has 0 leaks.
- Q9 (speed) went to the next group.
- Acceptance test of 2026-12-07 (HANDOVER section 2): M-1 (an e-mail address on a reserved or internal domain
  such as `.invalid` reaches the cloud model) and M-3 (an archived course is not read-only) are not fixed (Z,
  2026-12-07); everything else found was fixed in #247 to #258.
- Mode B (the instructor's individual view) is not finished and stays off.
- KC prerequisites cannot point to a KC of another module.

## Not this term

Targeted material for single students (only the learning plan with notes now); a Chinese interface or further Chinese input work (Z, 2026-12-06); the
individual view by the student's choice (V23, dropped by Z on 2026-12-07; mode B stays off). Tests and demos use
the eight open course packs in `data/demo_courses/`.

## Waiting for others

- The client: the AWS account and region (V10), the domain (V11), the alert receiver (V12), which handover items are wanted.
- Z: the production local model (V12).
