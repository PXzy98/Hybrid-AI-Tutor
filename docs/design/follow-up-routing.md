# Routing follow-ups in a conversation (Y19, with Y23)

Proposal for Z to decide (v7 plan sections 1e and 1f).

**Decision (Z, 2026-12-05): option (c), and questions about the conversation itself always go local; Y23 as
proposed in section 3.** Options (a) and (b) are not implemented: the cloud still gets no earlier turn.
Implemented in `app/routing/follow_up.py` (the follow-up test of section 2), `route_input` (Y23), the route
step (`CONVERSATION_REASON`) and the generate step (`CLOUD_NO_HISTORY_NOTE`); measured in
`eval/follow-up/` and `eval/own-learning/`. The note cannot offer a local answer: students have no way to
choose the model, which would need an API and interface addition.

## 1. The problem

The route is decided again for every question, and the two routes see different things:

| | Local model | Cloud model |
|---|---|---|
| Earlier turns of the conversation | the last `sessions.history_turns` (6) turns, sanitized questions and the answers | none: `CloudRequest` has no history field (`llm.cloud.history_turns: 0` is not read anywhere) |
| Learner record (Y18) | yes, for questions about the student's own learning | never (rule 2) |

So a conversation that changes route loses its memory. In the 2026-12-01 test the first question went to the
local model and the two follow-ups to the cloud, which answered "this is the first message in our
conversation". Three local turns in a row worked.

The earlier turns also push the route the wrong way (Y23): the router embeds the last four student questions
with the current one (`RouteInput.contextual_question`), and the evidence check prefixes them as "Context:". A
self-contained question went local alone and to the cloud as the fourth question of a conversation (evidence
head 0.18 alone, 0.77 with the context, then rejected).

## 2. What a follow-up is

Most questions in a conversation are self-contained ("what is a Thevenin equivalent?"). A **follow-up** needs
the earlier turns to be understood:

- **refers back**: "explain it again more simply", "why is that?", "give me a question on this";
- **about the conversation itself**: "summarize what we discussed", "based on what I asked here, what next?".

Proposed test (shared by Y19 and Y23): a question is a follow-up when it refers back (`refers_back` of
`app/privacy/session_health.py`, extended with "again", "more simply", "what you just", "the last answer",
"above") **and** names no course content of its own (no word that the course index knows and the conversation
did not already use), or when it is about the conversation ("we discussed", "this conversation", "I asked
here"). A rule, like Y17, so it is the same for every course type and can be tested on a fixed list.

Relaxed after the acceptance test of 2026-12-07 (M-6): a question that points back with a pronoun ("it", "its",
"them", "that" standing alone, not "this theorem") may add up to two new words of its own ("explain that more
simply, with a small example", "why is that faster?", "what is its time complexity?"), and words about how to
present an answer (example, analogy, diagram, code, plain English, ...) or only relate and compare (relate,
compare, difference, ...) are not content, so "how does this relate to superposition?" is a follow-up. A pronoun after a new
word of the question itself ("what are arteries, and what do they carry?") does not point back. The 814
questions of the routing sets are still all self-contained (`eval/follow-up/`: 0 read as follow-ups).

## 3. Y23: context only for follow-ups

Independent of the options below and proposed in any case:

- a **self-contained** question is routed and evidence-checked on its own words only (no "Previous student
  questions", no "Context:");
- a **follow-up** keeps today's behaviour: the earlier questions help to read "it" and to find its passages.

Done when: a self-contained question routes the same alone and as the fourth question of a conversation
(multi-turn tests), and the routing reports of each course type are not worse.

## 4. Where a follow-up goes: the options

**(a) A follow-up stays on the route of the turn it follows.** After a local turn, the follow-up is local and
sees the history it needs. After a cloud turn the problem remains (the cloud has no history), so (a) alone
fixes the 2026-12-01 case but not "cloud, then follow-up".
- Privacy: nothing new leaves the deployment.
- Cost: some follow-ups the cloud would answer better stay local.

**(b) The cloud gets the earlier questions.** `CloudRequest` gains `earlier_questions: list[str]`: the last
N (proposed 3) student questions of the conversation, as stored, so already sanitized, checked again by the
`pii_leak` checker like the question. **Never the earlier answers**: a local answer may quote the learner
record (Y18), the original question or a health detail, and no filter has checked it for the cloud.
- Privacy: more student text leaves the deployment (sanitized questions only). A health detail in an earlier
  turn already keeps the follow-up local (`session_health.py`); E6 multi-turn cases (21 in the main set) must
  be run on what would be sent, before and after.
- Rule 2 and the allow-list change: Z decides (v7 plan).
- Limit: the cloud still does not see its own earlier answers, so "explain it again more simply" re-answers
  the earlier question simply. That is usually what the student wants.

**(c) The cloud answer says it cannot see the conversation.** A fixed note under a cloud answer to a
follow-up: "The cloud model does not see the earlier turns of this conversation; ask the local model ..."
- Privacy: nothing new leaves.
- The student has to act; it explains the forgetting but does not fix it.

## 5. Recommendation

**(a) for follow-ups of a local turn, plus (b) for follow-ups of a cloud turn, with (c) as the fallback while
(b) is not decided or when the course is set to keep history local.** Questions about the conversation itself
("summarize what we discussed") always go local: they need the earlier answers, which never go to the cloud.

| Turn before | Follow-up goes | It sees |
|---|---|---|
| local | local (a) | the history, as today |
| cloud | cloud (b) | the earlier sanitized questions, not the answers |
| cloud, (b) not enabled | cloud with the note (c) | nothing earlier |
| any, about the conversation itself | local | the history |
| any, a health detail earlier in the session | local (as today) | the history |

If Z does not want (b): (a) + (c), and questions about the conversation local.

## 6. How it is measured

- Y20 set (`eval/own-learning/`): its 12 follow-ups get an expected route from the decision, and the runner
  routes multi-turn conversations (today it routes first turns only).
- Multi-turn tests with fake models: the second and third turn of a conversation answer from the earlier turns
  on both routes; a self-contained question routes the same alone and inside a conversation (Y23).
- E6 multi-turn cases on what reaches the cloud (only if (b)), before and after; not worse.
- The routing reports of each course type (`eval/routing-ece/`, `eval/routing-bme/`), not worse (Y23).
