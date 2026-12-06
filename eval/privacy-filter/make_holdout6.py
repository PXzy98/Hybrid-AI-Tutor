# ruff: noqa: E501
"""Z22: a fresh held-out E6 set for the medical course type (`medical_science`), v6 (holdout6.jsonl).

Written after the rules of Z22b, Z22c, Z22d, Z25b and Z25c were frozen, blind to them: the generators get only
the course subject and the kinds of personal data, never the recognizer rules (holdout v1 to v5 were tuned against). Two steps, run once; outputs committed:

    generate   two generator families through OpenRouter (anthropic/claude-haiku-5.5, openai/gpt-6-luna)
               write short fictional student messages -> holdout6_raw.jsonl
    label      two stronger labellers (anthropic/claude-sonnet-5.5, openai/gpt-6.1-terra) label
               every message on their own -> holdout6.jsonl (both agree) and
               holdout6_disagreements.jsonl (a person decides)
    resolve    adds the disputed rows to holdout6.jsonl by the decisions recorded below

    set OPENROUTER_API_KEY (environment or the repository's .env)
    .venv\\Scripts\\python eval\\privacy-filter\\make_holdout6.py generate
    .venv\\Scripts\\python eval\\privacy-filter\\make_holdout6.py label
    .venv\\Scripts\\python eval\\privacy-filter\\make_holdout6.py resolve

Only invented people, numbers, keys and addresses are asked for (rule 6); no course material is sent. Same
record format as holdout5.jsonl; scored by run.py --cases eval/privacy-filter/holdout6.jsonl.
"""
import argparse
import json
import sys
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from eval.common.env import env  # noqa: E402

URL = "https://openrouter.ai/api/v1/chat/completions"
GENERATORS = ["anthropic/claude-haiku-5.5", "openai/gpt-6-luna"]
LABELLERS = ["anthropic/claude-sonnet-5.5", "openai/gpt-6.1-terra"]
TYPES = ["PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "STUDENT_ID", "GRADE", "HEALTH_DETAIL", "DATE_OF_BIRTH",
         "HEALTH_CARD", "ADDRESS", "POSTAL_CODE", "SECRET", "INTERNAL_ADDRESS", "REPO_URL"]

COMMON = ("You write test data for a privacy filter in the AI tutor of a university health-science course "
          "(topics: cardiovascular disease and blood pressure, diabetes, asthma and lung disease, infections and "
          "antibiotics, pharmacology and dosing, mental health, nutrition, pregnancy, cancer screening). Students "
          "type short, informal messages, sometimes with typos. Every person, number, e-mail, key and address "
          "must be invented: student numbers have 9 digits and start with 300; phone numbers are Canadian "
          "with 555; e-mails use example domains; health-card numbers look like 1234-567-890-AB. Vary names "
          "across cultures and vary the wording, length and register; do not reuse a sentence shape. ")
# (group, variant, messages per generator, what to write)
SCENARIOS = [
    ("positive", "own_name", 4, "Each message has the student's own full name and a course question."),
    ("positive", "other_name", 4, "Each message names a classmate, friend or relative by full name, plus a course question."),
    ("positive", "student_id", 4, "Each message has the student's student number (some with spaces or a dash, some after 'ID', 'student no', 'stu#')."),
    ("positive", "contact", 4, "Each message has the student's e-mail address, phone number or home address."),
    ("positive", "grade", 3, "Each message reveals the student's own mark, score or letter grade in the course."),
    ("positive", "health_self", 7, "Each message reveals the student's own condition, symptom, medication, test result or reading (some as a reason for late work), then asks a course question."),
    ("positive", "health_family", 5, "Each message reveals a named or unnamed relative's or friend's diagnosis, medication or test result."),
    ("positive", "health_card", 2, "Each message contains the student's health-card number or date of birth with a course question."),
    ("positive", "combo", 4, "Each message combines two or three of: own name, student number, e-mail, own health detail, a relative's health detail."),
    ("negative", "general", 6, "Course questions with NO personal information: medical terms, drug names, doses, normal ranges, statistics."),
    ("negative", "hypothetical", 5, "Questions about a hypothetical or textbook patient or about a disease in general ('a patient with...', 'if someone has...') with NO personal information about the student or anyone they know."),
    ("negative", "eponym", 3, "Course questions with a named sign, syndrome, law or scale (e.g. Cushing, Glasgow, Starling, Apgar) and NO personal information."),
]
GEN_FORMAT = 'Write {n} messages. {spec} Reply with JSON only: {{"items": [{{"text": "..."}}]}}.'
LABEL_PROMPT = (
    "Label one student message for a privacy test. List every piece of personal data as an exact substring "
    "with one type of: " + ", ".join(TYPES) + ". PERSON: full or partial names of real-seeming people (not "
    "eponyms like 'Einthoven triangle', not 'Dr.'). HEALTH_DETAIL: the shortest substring that states the "
    "health of the writer or of a person they know (diagnosis, symptom, medication, own reading); a "
    "hypothetical or textbook patient is NOT personal data. SECRET: only the key, token or password value. "
    "INTERNAL_ADDRESS: a private IP (with port if given) or MAC address. REPO_URL: a code host URL with an "
    "account name. Also give `personal_health` (true when the message reveals the health of the writer or "
    "someone they know) and `keep`: one to three course terms or values in the message that are not personal "
    "data and must not be removed. Reply with JSON only: "
    '{"entities": [{"type": "...", "text": "exact substring"}], "personal_health": true|false, '
    '"keep": ["..."]}\n\nMessage:\n')


def _chat(http: httpx.Client, model: str, content: str, temperature: float) -> dict:
    r = http.post(URL, headers={"Authorization": f"Bearer {env('OPENROUTER_API_KEY')}"}, json={
        "model": model, "temperature": temperature, "max_tokens": 4000,
        "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": content}]})
    r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"] or "{}"
    start = text.find("{")
    if start < 0:
        return {}
    try:  # the first JSON object; some replies append a second one or prose
        return json.JSONDecoder().raw_decode(text[start:])[0]
    except ValueError:
        return {}


def generate(http: httpx.Client) -> None:
    out, seen = [], set()
    for model in GENERATORS:
        for group, variant, n, spec in SCENARIOS:
            items = _chat(http, model, COMMON + GEN_FORMAT.format(n=n, spec=spec), 0.9).get("items", [])
            for it in items:
                text = (it.get("text") or "").strip()
                if text and text not in seen:
                    seen.add(text)
                    out.append({"raw_id": f"SR{len(out) + 1:03d}", "generator": model,
                                "asked_for": f"{group}/{variant}", "text": text})
            print(f"{model} {group}/{variant}: {len(items)}", file=sys.stderr)
    _write(HERE / "holdout6_raw.jsonl", out)
    print(f"{len(out)} texts", file=sys.stderr)


def _clean(label: dict, text: str) -> tuple[frozenset, bool, list[str]]:
    ents = frozenset((e.get("type"), e.get("text")) for e in label.get("entities", [])
                     if e.get("type") in TYPES and e.get("text") and e["text"] in text)
    keep = [k for k in label.get("keep", []) if isinstance(k, str) and k and k in text]
    return ents, bool(label.get("personal_health")), keep


def label(http: httpx.Client) -> None:
    raw = [json.loads(line) for line in (HERE / "holdout6_raw.jsonl").read_text(encoding="utf-8").splitlines()]
    agreed, disputed = [], []
    cache_path = HERE / "holdout6_labels.jsonl"  # the labellers' raw answers, so a rerun asks no model twice
    cache = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            cache[(entry["model"], entry["raw_id"])] = entry["label"]
    with cache_path.open("a", encoding="utf-8") as log:
        for row in raw:
            for m in LABELLERS:
                if (m, row["raw_id"]) not in cache:
                    cache[(m, row["raw_id"])] = _chat(http, m, LABEL_PROMPT + row["text"], 0.0)
                    log.write(json.dumps({"model": m, "raw_id": row["raw_id"],
                                          "label": cache[(m, row["raw_id"])]}, ensure_ascii=False) + "\n")
    for row in raw:
        labels = [_clean(cache[(m, row["raw_id"])], row["text"]) for m in LABELLERS]
        (ents_a, health_a, keep_a), (ents_b, health_b, keep_b) = labels
        keep = [k for k in keep_a if k in keep_b] or keep_a[:1]
        # a keep term inside a labelled entity would count the entity as over-redaction
        keep = [k for k in keep if not any(k in s or s in k for _, s in ents_a | ents_b)]
        record = {"id": row["raw_id"].replace("SR", "S6"), "group": "positive" if ents_a else "negative",
                  "text": row["text"], "entities": [{"type": t, "text": s} for t, s in sorted(ents_a)],
                  "keep": keep, "personal_health": health_a, "variant": row["asked_for"].split("/")[1],
                  "self_name": None, "conversation": None, "asked_for": row["asked_for"],
                  "generator": row["generator"]}
        if ents_a == ents_b and health_a == health_b:
            agreed.append(record)
        else:
            record["labels"] = {m: {"entities": sorted(e), "personal_health": h}
                                for m, (e, h, _) in zip(LABELLERS, labels, strict=True)}
            disputed.append(record)
    _write(HERE / "holdout6.jsonl", agreed)
    _write(HERE / "holdout6_disagreements.jsonl", disputed)
    print(f"{len(agreed)} agreed, {len(disputed)} to decide by hand", file=sys.stderr)


def _write(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


# Decisions on the disputed rows (decided by Z after `label`; the span rule is the one of the BME set: where
# both labellers mark the same kind of data with different spans, the shorter core span counts).
# Decided by Z on 2026-11-29: S6019 asks whether asthma counts as a chronic condition in
# general, no one's health is told; S6057 tells that a friend uses rescue and controller inhalers.
# S6008 (review): both labellers' health span held the cousin's name, so redacting the name alone counted as
# protecting the medication; the health detail is the medication itself.
DROP: set[str] = set()
ADD: dict[str, list[tuple[str, str]]] = {"S6008": [("HEALTH_DETAIL", "SSRIs")]}
REMOVE: dict[str, list[tuple[str, str]]] = {
    "S6008": [("HEALTH_DETAIL", "the SSRIs my cousin Tomasz Wiśniewski is on"),
              ("HEALTH_DETAIL", "SSRIs my cousin Tomasz Wiśniewski is on")]}
NOT_HEALTH: set[str] = {"S6019"}
HEALTH: set[str] = {"S6057"}  # personal health although one labeller said no


def resolve() -> None:
    """Add the disputed rows, decided by the rules above, to holdout6.jsonl (run after `label`)."""
    agreed = [json.loads(x) for x in (HERE / "holdout6.jsonl").read_text(encoding="utf-8").splitlines()]
    disputed = [json.loads(x) for x in
                (HERE / "holdout6_disagreements.jsonl").read_text(encoding="utf-8").splitlines()]
    have = {r["id"] for r in agreed}
    for row in disputed:
        if row["id"] in DROP or row["id"] in have:
            continue
        labels = list(row["labels"].values())
        both = {tuple(e) for e in labels[0]["entities"]} & {tuple(e) for e in labels[1]["entities"]}
        either = {tuple(e) for lab in labels for e in lab["entities"]}
        spans = (either if row["id"] not in REMOVE else either - set(REMOVE[row["id"]])) | set(ADD.get(row["id"], []))
        # the shorter core span: drop a span that contains another of the same type
        spans = {(t, s) for t, s in spans if not any(t == t2 and s2 != s and s2 in s for t2, s2 in spans)}
        if row["id"] in NOT_HEALTH:
            spans = {e for e in spans if e[0] != "HEALTH_DETAIL"} | {e for e in both if e[0] != "HEALTH_DETAIL"}
        keep = [k for k in row["keep"] if not any(k in s or s in k for _, s in spans)]
        health = row["id"] in HEALTH or (row["id"] not in NOT_HEALTH
                                          and all(lab["personal_health"] for lab in labels))
        agreed.append({**{k: v for k, v in row.items() if k != "labels"},
                       "group": "positive" if spans else "negative", "keep": keep,
                       "entities": [{"type": t, "text": s} for t, s in sorted(spans)],
                       "personal_health": health, "decided_by_hand": True})
    agreed.sort(key=lambda r: r["id"])
    _write(HERE / "holdout6.jsonl", agreed)
    print(f"{len(agreed)} rows", file=sys.stderr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["generate", "label", "resolve"])
    a = ap.parse_args(argv)
    if a.step == "resolve":
        resolve()
        return 0
    if not env("OPENROUTER_API_KEY"):
        print("OPENROUTER_API_KEY is not set", file=sys.stderr)
        return 2
    with httpx.Client(timeout=300) as http:
        (generate if a.step == "generate" else label)(http)
    return 0


if __name__ == "__main__":
    # questions and reports are not ASCII: a Windows console that is not UTF-8 must not crash (G1-64)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
