# v7 plan (draft of 2026-11-30)

Work for after Design Day (2026-12-03). Code is frozen from 2026-12-01 until Design Day, so nothing here starts
before 12/4. The guide's rules ([v4-implementation-guide.md](../v4-implementation-guide.md) section 2) apply
unchanged. New task IDs are `Y1`...; earlier IDs are kept.

## 0. Status on 2026-12-07

| Task | State |
|---|---|
| Y1 to Y7 interface redesign | merged (#190) |
| Y8 to Y12 phone pages | cancelled by Z on 2026-12-05 (Y8 design approved; Y9 to Y12 not built, #193 closed); the current narrow layout stays |
| Y13 to Y16 newer OpenAI models | merged (#220, #214, #223, #224, #233); Z keeps DeepSeek as the cloud model for now |
| Y17 to Y20 questions about the student's own learning | merged (#202, #205, #226, #197); Y19 with option (c) |
| Y21 course questions answered from the course documents | merged (#189, #215) |
| Y22 to Y25 | merged (#229, #226, #199, #198) |
| V23, carried over from v6 | dropped by Z on 2026-12-07 |
| Product name | ScholarMind AI again after Design Day (#191, X9s) |

Every v7 task is closed. The work left after it is in [HANDOVER.md](../HANDOVER.md).

## 1. Interface redesign (decided by Z on 2026-11-30; phone pages added the same day)

Source: the design canvas "PACT UI redesign concepts", row "Version 4: the PACT app itself, polished" (Z's
private canvas on claude.ai; export the frames as PNG from it for reviews). Same pages, same features and the
same words as today; only the look changes. Brand: the app's teal (`--primary`) plus the pamphlet's amber
(`#F2A541`) as the one accent.

Z chose to do all of it after Design Day, the low-risk part included, so the demo build stays as tested.

### 1a. Low-risk polish (styles only, no new text)

| ID | Task | Done when |
|---|---|---|
| Y1 | **Student chat polish**: model badge with a shield icon ("Local model" / "Cloud model"); routing steps as a row of small cards, the privacy check in amber when it changed the route; numbered source cards; the composer as a raised rounded card with a round send button; tutor avatar | frontend tests pass; screenshots en/fr, light/dark, desktop and 390 px |
| Y2 | **Sidebar polish**: course picker with a coloured course badge; "New chat" as the primary button; a small tinted icon per menu item; unread count on Announcements | same |
| Y3 | **Class overview polish**: stat cards with tinted icons, a bar under "Answered by the local model"; "hidden" shown as a lock badge "Hidden · under 5" (same rule, clearer); the hard-topics card in amber with its draft button | same; no change to what is hidden (the API still decides, rule 3) |
| Y4 | **Login card polish** (keeps `AuthLayout`): shadow and larger radius, larger primary button, a line with a lock icon under the card using existing translated text | Join page checked too; login tests unchanged |

### 1b. Larger changes

| ID | Task | Risks to handle | Done when |
|---|---|---|---|
| Y5 | **Split login page**: brand panel on the left (logo, one line, three points with icons), the login card on the right | `AuthLayout` is shared with the **Join** page (students enter with an invitation code there): change both or give login its own layout without duplicating code; **5 frontend test files** check the login page (accessibility, French, tab title, quality walk) and the h1 moves; new left-panel text needs **French** (often 20–30% longer, half the width); on a **phone** the panel must not push the form below the first screen; the new privacy claims must match the privacy notice and the pamphlet, never claim more than the system does | Join and login both work; tests updated; en/fr screenshots at desktop and 390 px; claims checked against `PrivacyNotice` |
| Y6 | **AI assistant form**: draft kinds as selectable cards instead of a drop-down; "Material to use" as chips; model choice as two cards with their explanation; draft list with coloured status badges | The design shows quiz and knowledge-item drafts among the kinds, which today live on the Quizzes and Course content pages: decide whether to move them or keep the cards to the four tier 1 kinds; keyboard and screen-reader use of radio cards | decision recorded; tests for the form updated |
| Y7 | **Design tokens**: the amber accent and the tinted icon colours as CSS variables (light and dark), so Y1 to Y6 use tokens, not hex values | dark mode contrast (4.5:1 for text) | tokens in `index.css`; contrast checked |

### 1c. Phone pages (added by Z on 2026-11-30, cancelled by Z on 2026-12-05)

**Cancelled.** Z dropped the phone pages from v7 on 2026-12-05. The Y8 frames were approved but Y9 to Y12 are not
built (#193, the touch sizes of Y12, was closed without merging); the phone keeps today's narrow desktop layout.
The section is kept as a record of what was planned; the Jira cards carry the label `cancelled`.

Today the phone layout is the desktop layout made narrow: below 48rem the sidebar becomes a sheet behind a menu
button (`AppShell.tsx`), wide tables scroll or pin their action column, and every page scrolls inside `main`.
Students will mostly use PACT on a phone, so the student pages get their own phone design; instructor and admin
pages only have to work well on a phone. Design first: phone frames (375 px) in the same canvas as Y1 to Y6,
approved by Z before any code.

| ID | Task | Risks to handle | Done when |
|---|---|---|---|
| Y8 | **Phone design** for the student pages: course home, chat, conversation list, quizzes and a quiz attempt, My progress, announcements, the privacy notice, login and join; and for the instructor's most used pages on a phone: class overview, announcements, members | Same pages, features and words as on the desktop; the privacy notice and the statistics-only rule look the same on every size; French text 20–30 % longer | frames approved by Z; one frame per page en and fr |
| Y9 | **Student navigation on a phone**: a bottom tab bar (Chat, Quizzes, My progress, Announcements) instead of the menu sheet; the course picker at the top; "New chat" reachable with one tap. Desktop keeps the sidebar | `AppShell` is shared by every role: the tab bar only for students in a course, the sheet stays for instructors and admins; the V24 scroll rule (a new page starts at the top, back returns to the old position) must keep working; the tab bar must not cover the composer or the last line of a page (safe-area insets on iPhone) | frontend tests for each role's navigation at 375 px and at desktop width; V24 tests still pass |
| Y10 | **Chat on a phone**: the composer fixed at the bottom and kept above the on-screen keyboard; routing steps folded into one line that opens; source cards in one row that scrolls sideways; the "busy" notice (X7) and the privacy notes visible without scrolling; long formulas and tables scroll inside their own box, never the page | iOS Safari and Android Chrome resize the page differently when the keyboard opens (`visualViewport`, `dvh`); KaTeX and wide tables; the streaming answer must not jump while the student scrolls up | checked by hand on one iPhone and one Android phone, and in the browser test at 375 and 390 px; no horizontal page scroll |
| Y11 | **Tables become cards on a phone** where a row is one thing (members, accounts, materials, quizzes, drafts): each row a card with its main fields and its actions in a menu | The same data and the same actions as the table; screen readers still get the field names; nothing the API hides becomes visible (rule 3) | tests render both forms; no action lost |
| Y12 | **Touch and reading size**: tap targets at least 44 px, form fields at 16 px so iOS does not zoom, readable line length, dark mode contrast 4.5:1 | Changing sizes in shared `ui/` components touches every page on the desktop too | before/after screenshots of the desktop pages show no unwanted change |

Planned order (no longer applies): Y8 (design) before any phone code; Y12 and Y7 together; then Y9, Y10, Y11.

Order: Y7 first, then Y1 to Y4 (one PR each or Y1+Y2 together), then Y5 and Y6. Each PR: `npm run build && npm
test`, screenshots attached, no API change (if one is needed, the OpenAPI step of AGENTS.md).

## 1d. Full support for OpenAI's newer models (added by Z on 2026-11-30)

Today every cloud call goes through `OpenAICompatClient` (`app/llm/openai_compat.py`), which uses Chat
Completions with `temperature` and `max_tokens`. That works for DeepSeek and other compatible servers, but
OpenAI's newer reasoning models reject `max_tokens` (they take `max_completion_tokens`) and any temperature
other than the default, and their full feature set (reasoning effort, structured output, reasoning token counts,
incomplete answers) is in the Responses API. Model connections today know two kinds, `ollama` and
`openai_compat` (`app/llm/endpoints.py`). Web search already calls the Responses API (`app/websearch/`), but only
for searching.

| ID | Task | Risks to handle | Done when |
|---|---|---|---|
| Y13 | **A third connection kind, `openai_responses`**: a client for the Responses API with the same interface as the other clients (`complete`, `stream`, JSON schema, `LLMResult` with `cut_off`), so the gateway, the cloud gate and every caller stay unchanged. Maps: `max_output_tokens`; `reasoning.effort` from the connection's settings; no `temperature` for reasoning models; structured output through `text.format` with the JSON schema; streaming from the `response.output_text.delta` events; `status: incomplete` with `max_output_tokens` as `cut_off`; usage with the reasoning tokens counted apart. **`store: false` on every request**, so OpenAI does not keep the conversation; no tools unless the caller asks (web search keeps its own path) | Rule 2: only through the cloud gate (`CloudRequest` allow-list and `CloudClient`), never trusted local; no prompt text in logs or errors (provider errors give the HTTP status only, as today); the model's hidden reasoning must not reach the student or the logs; the SSRF rules for the base URL stay (`app/llm/ssrf.py`); hosted APIs get fictional data only in tests and evaluations (rule 6) | unit tests with a fake Responses server (requests built, `store: false`, schema, stream, cut-off, errors without text); the existing cloud tests pass with the new kind; `kind` added to v2 additively, OpenAPI and `schema.d.ts` regenerated |
| Y14 | **Chat Completions for newer OpenAI models too**: `OpenAICompatClient` sends `max_completion_tokens` instead of `max_tokens` and leaves out `temperature` when the connection says the model is a reasoning model (a setting on the connection, not a guess from the model name) | DeepSeek, vLLM and Ollama keep the request they get today | tests for both request shapes; the local vLLM request unchanged |
| Y15 | **Admin page and settings**: the Model connections page offers the new kind and, for OpenAI connections, the reasoning effort and the "reasoning model" switch (en and fr); the connection test (`test_connection`) works for the new kind; `docs/MODEL_CONNECTIONS.md` and `.env.example` describe it | the connection test must not send course text; keys only in `.env` or the encrypted settings (rule 6) | admin test and browser check with a fictional prompt |
| Y16 | **Measure before switching**: the V16 draft comparison and the long cloud questions of V13 (`eval/load-test/output_lengths.py cloud --hard`) on one newer OpenAI model against the current DeepSeek connection: quality, cut-offs, time, tokens and cost per answer. Fictional course material and fictional questions only (rule 6: hosted model APIs get fictional data only, so not the open packs either) | the cost of the run (Z sets a limit first) | a short report; Z decides which cloud model the deployment uses |

Order: Y14 (small), then Y13, Y15, Y16. The cloud model in use does not change until Z decides after Y16.

## 1e. Questions about the student's own learning (found on 2026-12-01)

Test: 24 questions plus 4 follow-ups on BMG5109 (dev server, database `tutor_bmg`), each asked by a student with
learner data (all 8 KCs at "basic", no misconceptions) and by one who did not agree to learner data. Kinds: a
study or lesson plan "based on my learning profile", "which KCs am I weakest in", "did I pass the quiz",
practice "at my level", follow-ups in one conversation, and privacy cases (a student number, a health detail,
another student's profile, "compared to the class"). Questions, script and answers: `var/profile-questions/`
(local, git-ignored). No answer made up a mark or a profile, and every privacy case was handled as designed:
the student number stayed local, another student's name was replaced and refused, the health detail went to the
cloud only as the checked hypothetical rewrite that `biomedical_engineering` allows. Instead, the feature does
not work:

1. **Most of these questions go to the cloud model**, which only gets the three labels (level, sequencing,
   detail). All five plan questions, "what misconceptions do I have", "did I pass the quiz", "practice at my
   level" and "what did I ask last time" went to the cloud. The answers say "I don't have a personal learning
   profile for you" and give a generic plan. The student with learner data got the same answers as the one
   without.
2. **The local model cannot answer them either.** "Which KCs am I weakest in" and "what is my mastery level"
   went to the local model, which said it cannot tell: the learner context holds one overall level and the
   misconceptions of the KCs of the question, not the level of each KC or the quiz results. The level in these
   answers ("intermediate") also differs from what My progress shows ("basic" for every KC).
3. **A conversation loses its earlier turns when a follow-up goes to the cloud.** Three local turns in a row
   worked. In another conversation the first question went to the local model and the two follow-ups to the
   cloud, which gets no history (`cloud.history_turns: 0`); it answered "this is the first message in our
   conversation". The route can change on every turn, so the tutor seems to forget mid-conversation.

| ID | Task | Owner | Risks to handle | Done when |
|---|---|---|---|---|
| Y17 | **Questions about the student's own learning stay local**: a question that asks about the student's own progress, level, mistakes, quiz results or earlier questions, or for a plan "for me", goes to the local model. A question type next to `logistics` (`app/routing/question_type.py`), so one rule decides it for every course type | T (routing) | Do not catch "my" in course questions ("my circuit", "my project"); the routing heads of each course type and their held-out sets must not get worse; the type must be decided before the cloud gate | a question set of this kind (from the BMG5109 test, rewritten for ECE and CS) routes 100% local; E6 and the routing reports no worse |
| Y18 | **The local model sees the student's own learning record**: for Y17 questions, the local prompt (`render_local`) gets the level of each KC of the module or course as on My progress, the open misconceptions and the latest quiz results (score and the KCs of the wrong answers); a student who did not agree gets none of it and is told so in one line. Only `render_local` ever sees it; the cloud request stays the three labels (rule 2) | S (learner), Z (privacy review) | Prompt length on the 9B model (a course with many KCs: only the module's KCs, or the weakest ones); the level shown in the answer must be the one My progress shows (finding 2); nothing of it in logs (rule 1) | tests with fake models: the record is in the local messages, never in a `CloudRequest`; the BMG5109 questions answered from the record; one level everywhere |
| Y19 | **A follow-up keeps the conversation**: decide how the route may change inside one conversation. Options: (a) once a conversation has a local turn, its follow-ups stay local; (b) the cloud gets the earlier turns too, sanitized as the question is (`cloud.history_turns` above 0); (c) the cloud answer says that it cannot see the earlier turns and offers to answer locally. (b) changes what leaves the deployment: Z decides, and E6 is run on multi-turn cases first | T (routing), Z (decides b) | Follow-ups such as "explain it again" or "summarize what we discussed" route on their own words today; a health detail in an earlier turn must keep the follow-up local (`session_health.py`, as today) | decision written here; multi-turn tests: the second and third turn of a conversation answer from the earlier turns |
| Y20 | **A question set for this kind**: the 24 questions and 4 follow-ups of the test as a held-out set in `eval/` (fictional, BMG5109 wording replaced by open course material), with the expected route and whether the answer should use the learner record | Z | Rule 6: fictional data only; the BMG5109 lecture notes are not public (do not copy their text) | set and a short report in the repository; run again after Y17 to Y19 |

Order: Y20 first (the measure), then Y17 and Y18 together, then Y19 after Z's decision.

## 1f. Course questions go to the cloud when the evidence check finds nothing (found on 2026-12-01)

In a test conversation on BMG5109 (Unraid build, `tutor_dev`) most answers came from the cloud model. Replayed on
the dev server (`var/profile-questions/route_probe2.py`, results in `results/route_probe2.json`, local only):

| Question | Cloud head | Why it went to the cloud |
|---|---|---|
| "summarize the syllabus", "what is lecture 1 about?", "what is this course about?", "what is the name of the course", "when will lecture 3 be held?" | 0.00 | the evidence head says course material is needed, and the evidence check rejected all 4 retrieved passages |
| "what are the steps taken to diagnose a disease in a patient?" | 0.62 | the `biomedical_engineering` heads want the cloud for a patient diagnosis question |
| "simplify the process for me" | 0.54 | short and without content: above threshold minus margin (0.52), so the capability gate fails |

The rule (`app/routing/semantic.py`, `decide`): local only when the cloud head is below `threshold -
uncertainty_margin` (0.52) **and**, if the question needs course material, at least one passage passes the
evidence check: relevance (`cross-encoder/ms-marco-MiniLM-L6-v2`, 0.6), then answerability
(`cross-encoder/qnli-electra-base`, 0.8). Scored offline against the passages of BMG5109: for the questions in
the first row the relevance model gives every syllabus and lecture 1 window about 0.0 (none of 23 or 48 windows
reaches 0.6); for "What are the basic requirements of a biopotential amplifier?" 19 of 96 windows score 1.0 and
the question stays local. The relevance model is trained on web search queries: it ranks passages for a
question about specific content, not for a question about the course itself (summary, overview, name, dates).
Plain content questions are not affected: 9 of 10 stayed local in the same run.

Two more findings from the replay:

- **The conversation pushes later questions to the cloud.** The router and the evidence check both add the last
  four questions of the conversation (`analyze_route.py`, `conversation_context`; `evidence.py` prefixes them as
  "Context:"). "what follows measurements and tests" went local on its own (evidence head 0.18, not required) and
  to the cloud as the fourth question of the conversation (0.77, required, then rejected). The longer a
  conversation, the more of it goes to the cloud.
- **Privacy false positive**: "when will lecture 3 take place" finds an `ADDRESS` ("3 take place", a house number
  and the street type "Place"); the lecture number is replaced, as `<ADDRESS_1>` in the test conversation.

| ID | Task | Owner | Risks to handle | Done when |
|---|---|---|---|---|
| Y21 | **Questions about the course itself** (summary of a lecture or the syllabus, the course's name, dates, grading): `question_kind` is already `logistics` for most of them. Answer them from the course-level documents and the module's own material without the passage-by-passage evidence check, or with a check that fits them; they stay local unless another rule sends them to the cloud | T (routing) | The cloud head and the privacy rules still apply; a logistics question whose answer is not in the syllabus must not get a made-up date (the answer says the material does not say) | a set of course questions on BMG5109 and on the open packs (syllabus, calendar, "what is lecture N about") routes local at 90% or more with correct answers; the routing reports no worse |
| Y22 | **The evidence check for this course material**: measure the relevance and answerability models on BMG5109 and the open packs (slides turned into text are not web passages); try a relevance threshold per course type, another relevance model (one trained on question-to-passage pairs such as the course's own check items), or the retriever's own score as a second signal | T (routing) | A lower bar lets passages through that do not answer the question (the answer then claims course support it does not have); keep the X2 notes ("could not confirm") true | a short report with precision and recall of the check per course type; the chosen setting written in `config.yaml` with its numbers |
| Y23 | **Conversation context only for follow-ups**: the earlier questions help to read "this", "it", "simplify that", but must not decide whether the current question needs material, nor enter the evidence check of a self-contained question. Use the context only when the question refers back (the test `refers_back` in `app/privacy/session_health.py` is a start) | T (routing) | Real follow-ups ("explain it again") still need the context to find their passages; Y19 decides where follow-ups go | multi-turn tests: a self-contained question routes the same alone and as the fourth question of a conversation |
| Y24 | **Lecture numbers are not addresses**: "lecture 3 take place", "week 5 Place", "room 2 Street" in a course sentence; the address recognizer needs more than a number and a street type word | Z (privacy) | Real street addresses must still be found (E6 positives) | E6 run again and not worse; tests with the course sentences |
| Y25 | **English names lose their first letters** (Jira G1-57): `clean_person` cut the French lead words "je", "ma", "mon", "mes" without a following space, so "I'm Maya Chen" became "I'm Ma<PERSON_1>" and "Ma" reached the cloud. A lead word is cut only as a whole word (a space follows, or it ends in an apostrophe: "l'asthme"). Fix ready on `claude/trusting-borg-6629ae` (ef2bf66) | Z (privacy) | French names and "J'ai de l'asthme" still cleaned as before | E6 run again and not worse; tests with English names starting "Ma", "Je", "Mo", "Me" |

Order: Y22 (the measure) with Y21, then Y23 together with Y19; Y24 and Y25 on their own.

## 2. Carried over from v6

Still open in [v6-plan.md](v6-plan.md); listed here so v7 is the one list after Design Day. Done since the draft:
X10b (#188), Q11 (#187), the fresh medical held-out set of Z22 (#184).

| ID | Task | Where |
|---|---|---|
| X8 | Drafts may write new examples and exercises; facts stay from the material | v6 section 2 (design agreed by Z first) |
| V23 | Individual view by the student's choice | v6 section 5 (Prof. Abbas agrees first) |
| V19 | Routing heads for ECE and CS | v6 section 5; #189 adopted the T4 candidate heads (seed + ECE/CS rows) as the shared heads; a before/after report per course type is still open |
| S13 | One onboarding and diagnostic per course | v6 section 5 |
| X11 | Weak evidence: evaluate again before turning it on (off) | v6 section 4 |
| T13 | Web search evaluation | v6 section 4 |
| Q2 to Q10, Q12, Q13, Q15 | The quality phase items not done before Design Day (Q14 and Q16 were for Design Day and are closed) | v6 section 2a |
| V10 to V12 | Production on Prof. Abbas's AWS, the domain, the local model (#185: one container for plain `docker run`) | v6 section 3 |
| — | Final report (about 12/20) and the handover to the client | v6 section 6 |
