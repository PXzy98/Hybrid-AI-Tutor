# X8: drafts may write new examples, facts stay from the material

The V16 method ([eval/v16-drafts/](../v16-drafts/)) before and after X8
([docs/design/draft-examples.md](../../docs/design/draft-examples.md)). Results and conclusion:
[results/report.md](results/report.md).

## Run

Unpack the open course packs once (`python scripts/fetch_open_courses.py unpack`) and put `VLLM_BASE_URL`
(and, for the cloud run, `CLOUD_BASE_URL`, `CLOUD_API_KEY`, `CLOUD_MODEL`) in your own `.env`. From the
repository root, with a worktree of main as the "before" code:

```
git worktree add --detach ../pact-before origin/main
python eval/x8-drafts/prepare_inputs.py                                  # results/inputs.json (no model call)
python eval/x8-drafts/run_drafts.py --backend ../pact-before/backend --label before
python eval/x8-drafts/run_drafts.py --backend backend --label after
python eval/x8-drafts/run_drafts.py --backend ../pact-before/backend --label cloud_before --cloud
python eval/x8-drafts/run_drafts.py --backend backend --label cloud_after --cloud
python eval/x8-drafts/score.py                                           # results/report_tables.md
```

In a worktree without its own `.env` or unpacked packs, pass `--env-file <main checkout>/.env` and
`--packs <main checkout>/data/demo_courses`.

## Files

- `prepare_inputs.py`: five modules of three packs (lecture 3 of 6.002 among them), four custom requests each
  (a worked example, three practice questions with solutions, an analogy, and an announcement asking for the
  due date, grading weight and late policy that the material does not give) and an FAQ; the passages
  retrieved as `draft_jobs.generate` does (never `instructor_only/`).
- `run_drafts.py`: drafts every task with one version through V16's harness (`generate_tier1_draft`,
  `FakeGateway` around the app's own vLLM client); `--cloud` drafts V16's fictional module with the local and
  the cloud model (only fictional text goes to the cloud model, through the app's cloud gate).
- `score.py`: automatic checks and the tables, with the reviewer's verdicts of `results/scores.json`.

**License.** `inputs.json` and the drafts of the course packs contain or are derived from MIT OpenCourseWare
and Harvard CS50x material, CC BY-NC-SA 4.0 (see each pack's `README.md` in `data/demo_courses/`). The
fictional module is V16's, written for that test.
