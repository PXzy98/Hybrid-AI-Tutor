# Y21: questions about the course itself

Do questions about the course itself (a summary of a lecture or of the syllabus, the course's name, dates,
grading, rules) route local, and are their local answers correct, without made-up dates?

- `make_questions.py` writes `questions.jsonl`: 105 questions, 11 per open course pack (its 7 logistics
  questions of S11, two "what is lecture N about" in different wordings, a summary, the course name or code)
  and 17 on BMG5109, written from its syllabus and project requirements, none about a person. 10 of them are
  not answered by the material (`gold: []`): the answer must say so, not invent it.
- `run.py` indexes every course with the S11 harness (the course type's privacy scan, never
  `instructor_only/`) and routes each question with the product's own route functions (`analyze`, the
  retrieve step's lecture scope, `with_course_info`, the evidence models, `decide`, `select_passages`).
  `--answer` lets the trusted local vLLM answer the questions routed local with the app's prompt code, and
  the same model grades them with the S11 answer-quality judge.
- BMG5109 is read from `--bmg` (its PDF files are not in the repository; authorized for any use by the
  project lead on 2026-12-05). Its rows stay out of `results/predictions_*.jsonl`; only its aggregate numbers
  are in `results/metrics_*.json` and the report.

```
python eval/course-questions/make_questions.py --packs <unpacked demo courses>
python eval/course-questions/run.py --label before --packs <...> --bmg <BMG5109 folder>          # main
python eval/course-questions/run.py --label after --packs <...> --bmg <...> --answer --env-file .env
```

Results: [report.md](report.md).
