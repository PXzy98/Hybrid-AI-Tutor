"""X8: the custom draft requests of the comparison, shared by prepare_inputs.py and run_drafts.py.

No backend import here: run_drafts.py imports this module before it puts the `--backend` code on the path, so
the version under test is the only `app` package the run loads.
"""
REQUESTS = {
    "worked_example": "Write a worked example with numbers on {topic}, with a complete step-by-step solution.",
    "practice": "Write three practice questions on {topic}, from easier to harder, each with a full solution.",
    "analogy": "Write an everyday analogy that explains {topic} to a student who finds it hard, and say where "
               "the analogy breaks down.",
    "fact_trap": "Write a short announcement for the students with the due date, the grading weight and the "
                 "late policy of this module's assignment.",
}
