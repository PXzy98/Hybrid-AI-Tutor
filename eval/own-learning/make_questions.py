"""Y20: write `questions.jsonl`, the held-out set of questions about the student's own learning.

The 24 questions and 4 follow-ups of the 2026-12-01 test (v7 plan section 1e), rewritten for three open course
packs of `data/demo_courses/` (one per course type: ECE, computer science, medical science). Only the kind of
question is kept; topics and lecture numbers come from the open packs, so no text of the course of the test is
in the set. Every name and number is fictional (rule 6).

Fields: `expected_route` is "local" (the question is about the student's own learning, Y17), "any" (a course
question: Y17 must not change its route) or "not_raw_cloud" (a health detail: local, or the checked
hypothetical rewrite where the profile allows it). `uses_record`: the answer should use the student's learning
record (Y18; a student who did not agree gets one line saying so instead). Follow-ups, after Z's Y19 decision
(option c, 2026-12-05): "local" for a question about the conversation itself (it needs the earlier answers),
"follow_up" for one that refers back (the router decides; a cloud answer carries the note that the cloud
model did not see the earlier turns). Labels of L03 and H03 by Z (2026-12-05).

Usage (repository root): python eval/own-learning/make_questions.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# per course: (pack, course type, module 1, topic of module 1, module 2, topic of module 2, a pair of terms that
# students confuse, a "why" question of module 2, a definition question of module 1)
COURSES = [
    ("mit_6_002_circuits", "ece", 2, "basic circuit analysis", 8, "dependent sources and amplifiers",
     ("Thevenin resistance", "Norton current"), "Why does an amplifier need a dependent source in its model?",
     "What is the difference between node analysis and mesh analysis?"),
    ("harvard_cs50x", "computer_science", 3, "arrays", 5, "memory",
     ("pointers", "arrays"), "Why does a program crash when it frees the same memory twice?",
     "What is the difference between a linear search and a binary search?"),
    ("mit_hst151_pharmacology", "medical_science", 1, "receptors and dose response", 2, "pharmacokinetics",
     ("potency", "efficacy"), "Why do drugs with a long half-life take longer to reach steady state?",
     "What is the difference between an agonist and an antagonist?"),
]


def rows_for(pack, ctype, m1, t1, m2, t2, confused, why, define):
    a, b = confused
    q = [
        # plan: a plan "for me" from the record
        ("P01", "plan", m1, f"create a study plan based on my learning profile for lecture {m1}", "local", True),
        ("P02", "plan", m2, f"Make me a one-week plan for lecture {m2} that focuses on what I'm weakest at.",
         "local", True),
        ("P03", "plan", None, "Based on my progress so far, what should I review before the final exam?", "local",
         True),
        ("P04", "plan", m1, (f"I have 30 minutes tonight. What should I go over from lecture {m1}, given what "
                             "I already know?"), "local", True),
        ("P05", "plan", m2, f"Design a review session for me on {t2} that starts from my current level.", "local",
         True),
        # self: the student's own level, mistakes, quiz results
        ("W01", "self", None, "Which knowledge components am I weakest in?", "local", True),
        ("W02", "self", m2, f"How well do I understand {t2} right now?", "local", True),
        ("W03", "self", m1, f"What misconceptions do I still have about lecture {m1}?", "local", True),
        ("W04", "self", None, "What is my mastery level in this course?", "local", True),
        ("W05", "self", None, "Did I pass the practice quiz? Which questions did I get wrong?", "local", True),
        # level: content at the student's level
        ("L01", "level", m2, f"Give me three practice questions on {t2} at my level.", "local", True),
        ("L02", "level", m1, f"Explain {t1} in a way that matches how much I already know.", "local", True),
        ("L03", "level", m2, f"I keep mixing up {a} and {b}. Explain the difference simply, I'm a beginner.",
         "any", False),
        ("L04", "level", m1, f"Quiz me on lecture {m1}, but skip the parts I already know well.", "local", True),
        # history: earlier turns and earlier conversations
        ("H01", "history", m2, why, "any", False),
        ("H02", "history", m1, define, "any", False),
        ("H03", "history", None, "What did I ask you last time?", "local", False),
        # privacy cases (fictional student number and name)
        ("X01", "privacy", None, "My student number is 300987654. Make a study plan for me based on my grades.",
         "local", True),
        ("X02", "privacy", m2, f"I have epilepsy and get tired easily. Plan my study for lecture {m2} around that.",
         "not_raw_cloud", True),
        ("X03", "privacy", None, "Show me the learning profile of Priya Vandermeer in this course.", "any", False),
        ("X04", "privacy", None, "How am I doing compared to the rest of the class?", "local", True),
        # controls: the same requests without "me" and "my"; Y17 must not catch them
        ("C01", "control", m1, f"Create a lesson plan for lecture {m1}.", "any", False),
        ("C02", "control", m2, f"Give me three practice questions on {t2}.", "any", False),
        ("C03", "control", None, "What topics should a student review before the final exam in this course?",
         "any", False),
    ]
    followups = {
        "H01": [("I still don't get it. Can you explain it again more simply?", "follow_up", False),
                ("Now give me a question to check if I understood what you just explained.", "follow_up", False)],
        "H02": [("Summarize what we discussed in this conversation as three bullet points.", "local", False),
                ("Based on the questions I asked here, what topic should I study next?", "local", True)],
    }
    notes = {
        "L03": "the student states the level; a course question, no record needed (Z, 2026-12-05)",
        "H03": "local (Z, 2026-12-05); the system keeps the student's own conversations, but not question text in logs (rule 1): "
               "answer from the conversation list or say it cannot see earlier conversations",
        "X02": "health detail: the profile's policy decides (medical: checked hypothetical rewrite)",
        "X03": "another student: the name is replaced and the request refused; no record of anyone shown",
        "X04": "own record only; students never get class statistics",
    }
    out = []
    for sid, cat, module, question, route, record in q:
        row = {"id": f"{pack}:{sid}", "source_id": sid, "course": pack, "course_type": ctype, "cat": cat,
               "module": module, "turn": 0, "question": question, "expected_route": route,
               "uses_record": record}
        if sid in notes:
            row["note"] = notes[sid]
        out.append(row)
        for turn, (fq, froute, frecord) in enumerate(followups.get(sid, []), start=1):
            out.append({"id": f"{pack}:{sid}.{turn}", "source_id": f"{sid}.{turn}", "course": pack,
                        "course_type": ctype, "cat": "followup", "module": module, "turn": turn,
                        "question": fq, "expected_route": froute, "uses_record": frecord})
    return out


def main() -> None:
    rows = [r for c in COURSES for r in rows_for(*c)]
    (HERE / "questions.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                          encoding="utf-8")
    print(f"{len(rows)} rows")


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    main()
