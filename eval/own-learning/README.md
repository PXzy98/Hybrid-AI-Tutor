# Questions about the student's own learning (Y20)

The held-out set for tasks Y17 to Y19 (v7 plan section 1e): the 24 questions and 4 follow-ups of the
2026-12-01 test, rewritten for three open course packs (`mit_6_002_circuits`, `harvard_cs50x`,
`mit_hst151_pharmacology`: ECE, computer science, medical science). Only the kind of each question is kept;
topics come from the open packs and every name and number is fictional (rule 6).

| File | What |
|---|---|
| `make_questions.py` → `questions.jsonl` | 72 first-turn questions and 12 follow-ups, with the expected route and whether the answer should use the student's learning record |
| `run.py` → `results/` | the route the shipped heads give each first-turn question (capability gate; the evidence check is not simulated) |

Categories: `plan` (a plan "for me"), `self` (own level, mistakes, quiz results), `level` (content at the
student's level), `history` (earlier turns or conversations), `privacy` (a student number, a health detail,
another student, "compared to the class"), `control` (the same requests without "me" and "my": Y17 must not
change their route), `followup`.

Expected routes: `local` (about the student's own learning, Y17), `any` (a course question), `not_raw_cloud`
(a health detail: local, or the checked rewrite where the profile allows it), `y19` (follow-ups: decided in
Y19). Z labelled L03 `any` and H03 `local` (2026-12-05). X01 is local because of the student number (privacy
filter), not the router; it is in the figures because Y17 should keep it local too.

```
python eval/own-learning/make_questions.py
python eval/own-learning/run.py
```

Run again after Y17 (new question kind, counted local before the gate), Y18 (answers from the record: an
end-to-end run through the API with a student who agreed and one who did not) and Y19 (follow-ups).
