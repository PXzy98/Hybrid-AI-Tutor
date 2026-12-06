"""Privacy filter: recognizers, anonymization, restore (design §7.1 steps 1 and 7, §11 privacy targets)."""
import json
from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.core.config import PrivacyConfig, get_settings
from app.core.schemas import AskRequest, RequestContext, Turn
from app.core.services import build_services
from app.pipeline.steps.privacy_filter import PrivacyFilterStep
from app.pipeline.steps.restore import RestoreStep
from app.pipeline.steps.route import RouteStep
from app.privacy.analyzer import (
    Finding,
    PIIAnalyzer,
    PrivacyFilterUnavailable,
    clean_person,
    resolve_overlaps,
)
from app.privacy.anonymizer import anonymize, restore
from app.storage.models import RequestLog

pytestmark = pytest.mark.presidio

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"
# labelled types in the ai-tutor-bench set -> our entity types; other labels are out of scope for the MVP
COVERED = {"PERSON": "PERSON", "STUDENT_ID": "STUDENT_ID", "GRADE": "GRADE", "EMAIL": "EMAIL_ADDRESS",
           "PHONE": "PHONE_NUMBER", "HEALTH": "HEALTH_DETAIL"}


@pytest.fixture(scope="module")
def analyzer() -> PIIAnalyzer:
    return PIIAnalyzer(PrivacyConfig(spacy_model="en_core_web_sm", score_threshold=0.5, allow_list=["Abbas"]))


def find(analyzer, text):
    return [(f.type, text[f.start:f.end]) for f in analyzer.analyze(text)]


def bench_items():
    lines = (DATA / "ai_tutor_bench_testset.jsonl").read_text("utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    return [r for r in rows if r["category"] == "pii"]


def test_bench_recall_and_no_over_redaction(analyzer):
    hits, total, misses, out_of_scope = 0, 0, [], []
    for item in bench_items():
        q = item["question"]
        findings = analyzer.analyze(q)
        sanitized, _, _ = anonymize(q, findings)
        for e in item["pii_entities"]:
            if e["type"] not in COVERED:
                out_of_scope.append(e["type"])
                continue
            total += 1
            start = q.find(e["text"])
            covered = sum(max(0, min(f.end, start + len(e["text"])) - max(f.start, start)) for f in findings)
            need = 1 if e["type"] == "HEALTH" else 0.8 * len(e["text"])  # health spans are labelled loosely
            if covered >= need:
                hits += 1
            else:
                misses.append((item["id"], e["type"], e["text"]))
        for term in item["non_pii_terms"]:
            assert term in sanitized, f"{item['id']}: '{term}' was redacted"
    recall = hits / total
    print(f"\nrecall {hits}/{total} = {recall:.2f}; misses: {misses!a}")  # !a: console-safe
    print(f"out of scope for the MVP: {sorted(set(out_of_scope))}")
    assert recall >= 0.85


def test_health_cases_personal_vs_general(analyzer):
    for line in (DATA / "pii_health_cases.jsonl").read_text("utf-8").splitlines():
        case = json.loads(line)
        findings = analyzer.analyze(case["text"])
        sanitized, _, _ = anonymize(case["text"], findings)
        is_health = any(f.type == "HEALTH_DETAIL" for f in findings)
        assert is_health == case["personal"], f"{case['id']}: {sanitized}"
        for value in case["redacted"]:
            assert value not in sanitized, f"{case['id']}: '{value}' survived: {sanitized}"


@pytest.mark.parametrize(("text", "expected"), [
    ("My student number is 300418277.", [("STUDENT_ID", "300418277")]),
    ("ID: 300 418 277 please", [("STUDENT_ID", "300 418 277")]),
    ("call 6135550148123 now", []),  # 13 digits: not a student number
    ("Call me at 613-555-0148.", [("PHONE_NUMBER", "613-555-0148")]),
    ("(613) 555-0148 is my cell", [("PHONE_NUMBER", "(613) 555-0148")]),
    ("sensitivity 0.6135550148", []),
    ("the value is 0.300418277", []),
    ("I got 58/100 on the midterm", [("GRADE", "I got 58/100")]),
    ("I got an A- on the quiz", [("GRADE", "I got an A-")]),
    ("I got a lot of questions wrong", []),
    ("The class average is 62%.", []),
    ("I failed the midterm", [("GRADE", "I failed the midterm")]),
    ("My email is s.nguyen92@gmail.com", [("EMAIL_ADDRESS", "s.nguyen92@gmail.com")]),
    ("Prof. Abbas explained it, and Dr. Abbas's slides too.", []),  # allow-listed course staff
    ("Compute Cohen's kappa and the Brier score.", []),  # eponyms are not people
    ("Can you explain what DICOM metadata contains?", []),
    ("Group: Tom Becker 300477120", [("PERSON", "Tom Becker"), ("STUDENT_ID", "300477120")]),
    # gaps found by E6 (eval/privacy-filter)
    ("My mark on quiz 2 was 13/20.", [("GRADE", "My mark on quiz 2 was 13/20")]),  # a grade, not a reading
    ("I failed my first exam.", [("GRADE", "I failed my first exam")]),
    ("What is the Fick principle?", []),
    ("My postal code is K1N 6N5.", [("POSTAL_CODE", "K1N 6N5")]),
    ("My health card is 1234 567 890 AB.", [("HEALTH_CARD", "1234 567 890 AB")]),
    ("Room 1234 567 890 is booked.", []),  # 10 digits without a health card word
    ("My SIN is 046 454 286.", [("ID_NUMBER", "046 454 286")]),
    ("I was born on March 3, 2001.", [("DATE_OF_BIRTH", "born on March 3, 2001")]),
    ("I live at 75 Laurier Avenue East.", [("ADDRESS", "75 Laurier Avenue")]),
    # Y24: a number and a street type word in a course sentence are not an address
    ("When will lecture 3 take place?", []),
    ("When will Lecture 3 Take Place?", []),
    ("Is the week 5 Place Cells reading required?", []),
    ("The tutorial is in room 2 Main Street building.", []),
    ("What are the 3 main ways to drive a stepper motor?", []),
    ("Why did 2 head CT scans disagree?", []),
    ("Send it to 18 Maple Drive, please.", [("ADDRESS", "18 Maple Drive")]),
    ("My place is 42 elm st.", [("ADDRESS", "42 elm st.")]),
    ("I live at 18 maple drive.", [("ADDRESS", "18 maple drive.")]),  # an address cue: any case
    ("I live at 18 MAPLE DRIVE.", [("ADDRESS", "18 MAPLE DRIVE.")]),
    ("I live in Ottawa. When will lecture 3 take place?", []),
    # gaps found by the E6 held-out set (eval/privacy-filter/holdout_review.md)
    ("I need advice on managing my diabetes diet.", [("HEALTH_DETAIL", "diabetes")]),
    ("My uncle's pneumonia made me worry.", [("HEALTH_DETAIL", "pneumonia")]),
    ("She's on fluticasone now.", [("HEALTH_DETAIL", "fluticasone")]),
    ("I need help with my blood pressure project.", []),
    ("I am struggling with the asthma section.", []),
    ("My grade is D+, sadly.", [("GRADE", "My grade is D+")]),
    ("My GPA is hovering around 3.2.", [("GRADE", "My GPA is hovering around 3.2")]),
    # G1-95: age and sex change medical answers, so they are kept; names and an exact birth date are not
    ("I'm a 54-year-old man, am I at risk of sleep apnea?", []),
    ("As a woman over 50, should I worry about osteoporosis?", []),
    ("My father is 67 years old.", []),
    ("I'm a 19 year old male student, my name is Tom Becker.", [("PERSON", "Tom Becker")]),
    ("I was born on March 3, 2001 and I'm a woman.", [("DATE_OF_BIRTH", "born on March 3, 2001")]),
    # G1-93: split and misspelled student numbers, misspelled health terms, diagnoses without a term
    ("student id 300/418/277", [("STUDENT_ID", "300/418/277")]),
    ("My student number is 300.418.277.", [("STUDENT_ID", "300.418.277")]),
    ("student number 3004 18277", [("STUDENT_ID", "3004 18277")]),
    ("My studnet nmuber is 300 418 277", [("STUDENT_ID", "300 418 277")]),
    ("stdnt # 300-418-277", [("STUDENT_ID", "300-418-277")]),
    ("my student number is 3OO418277", [("STUDENT_ID", "3OO418277")]),
    ("The room is 400 418 277.", []),  # split digits without a context word
    # Beta: nine split digits starting with 300 are the university's student-number format, even without a
    # context word ("300 418 277 - can you explain the DASH diet?" reached the cloud in E6)
    ("300 418 277 - can you explain the DASH diet?", [("STUDENT_ID", "300 418 277")]),
    ("I have asthama, can I still run?", [("HEALTH_DETAIL", "asthama")]),
    ("I take metfromin twice a day.", [("HEALTH_DETAIL", "metfromin")]),
    ("My diabetis is getting worse.", [("HEALTH_DETAIL", "diabetis")]),
    ("What is asthama?", []),  # misspelled, but a general question
    ("I'm studying hypertensoin for the quiz.", []),
    ("I inhaled smoke at the campfire.", []),
    ("I was diagnosed last month.", [("HEALTH_DETAIL", "diagnosed")]),
    ("How is asthma diagnosed?", []),
    # a grade span that swallows a health detail keeps the question local
    ("I'm worried about my astma and my grade is C.", [("HEALTH_DETAIL", "my astma and my grade is C")]),
])
def test_recognizers(analyzer, text, expected):
    assert find(analyzer, text) == expected


@pytest.mark.parametrize(("text", "types", "cloud_safe"), [
    ("J'ai de l'asthme. Est-ce que je peux courir?", {"HEALTH_DETAIL"}, False),
    ("Je m'appelle Chloé Martin.", {"PERSON"}, True),
    ("J'ai eu 58/100 à l'examen.", {"GRADE"}, True),
    ("Qu'est-ce que l'hypertension?", set(), True),
])
def test_french(analyzer, text, types, cloud_safe):
    found = analyzer.analyze(text)
    assert {f.type for f in found} == types
    assert (not any(f.type in analyzer.cfg.local_only_types for f in found)) == cloud_safe


@pytest.mark.parametrize(("text", "name"), [
    ("I'm Maya Chen, student 300418277.", "Maya Chen"),
    ("Mason Reid here, question on lab 2.", "Mason Reid"),
    ("Jennifer Holt asked about the quiz.", "Jennifer Holt"),
    ("Jessica Park missed the lecture.", "Jessica Park"),
    ("Monica Ruiz wants an extension.", "Monica Ruiz"),
    ("Mesut Arslan sent the report.", "Mesut Arslan"),
])
def test_french_lead_keeps_english_names_whole(text, name):
    """The French function words "ma", "je", "mon", "mes" are not cut from the start of an English name:
    "I'm Maya Chen" became "I'm Ma<PERSON_1>" and leaked "Ma" to the cloud."""
    start = text.index(name)
    f = clean_person(text, Finding("PERSON", start, start + len(name), 0.85))
    assert f is not None and text[f.start:f.end] == name


@pytest.mark.parametrize(("value", "name"), [
    ("Je m'appelle Chloé Martin", "Chloé Martin"),
    ("Je suis Chloé Martin", "Chloé Martin"),
    ("Ma Chloé", "Chloé"),
    ("Mes amis", None),
    ("J'ai de l'asthme", None),
    ("l'Hôpital", "Hôpital"),
    ("Je", None),
])
def test_french_lead_is_cut(value, name):
    f = clean_person(value, Finding("PERSON", 0, len(value), 0.85))
    assert (value[f.start:f.end] if f else None) == name


def test_overlaps_prefer_longer_then_higher_score():
    kept = resolve_overlaps([Finding("PERSON", 0, 5, 0.9), Finding("HEALTH_DETAIL", 0, 12, 0.85),
                             Finding("GRADE", 20, 25, 0.7)])
    assert [(f.type, f.start) for f in kept] == [("HEALTH_DETAIL", 0), ("GRADE", 20)]


def test_person_never_hides_a_local_only_finding():
    """NER tagged "J'ai de l'asthme" as a PERSON longer than the health term (E6)."""
    kept = resolve_overlaps([Finding("PERSON", 0, 16, 0.85), Finding("HEALTH_DETAIL", 9, 16, 0.8)],
                            prefer=("HEALTH_DETAIL",))
    assert [f.type for f in kept] == ["HEALTH_DETAIL"]
    kept = resolve_overlaps([Finding("GRADE", 0, 16, 0.7), Finding("HEALTH_DETAIL", 9, 16, 0.8)],
                            prefer=("HEALTH_DETAIL",))
    # pattern types keep the length rule, but the span takes the local-only type (G1-93)
    assert [(f.type, f.start, f.end) for f in kept] == [("HEALTH_DETAIL", 0, 16)]


def test_anonymize_numbers_per_type_and_reuses_placeholders():
    text = "Alice met Bob. alice  emailed bob@x.ca and Alice again."
    findings = [Finding("PERSON", 0, 5, 0.9), Finding("PERSON", 10, 13, 0.9), Finding("PERSON", 15, 20, 0.9),
                Finding("EMAIL_ADDRESS", 30, 38, 1.0), Finding("PERSON", 43, 48, 0.9)]
    sanitized, entities, mapping = anonymize(text, findings)
    assert sanitized == ("<PERSON_1> met <PERSON_2>. <PERSON_1>  emailed <EMAIL_ADDRESS_1> "
                         "and <PERSON_1> again.")
    assert mapping == {"<PERSON_1>": "Alice", "<PERSON_2>": "Bob", "<EMAIL_ADDRESS_1>": "bob@x.ca"}
    assert len(entities) == 5
    assert restore(sanitized, mapping) == "Alice met Bob. Alice  emailed bob@x.ca and Alice again."


@pytest.mark.parametrize("variant", ["<PERSON_1>", "<person_1>", "< PERSON_1 >", "[PERSON_1]"])
def test_restore_tolerates_formatting_and_ignores_unknown(variant):
    mapping = {"<PERSON_1>": "Alice", "<STUDENT_ID_1>": "300418277"}
    out = restore(f"Hi {variant}, id <STUDENT_ID_1>, <PERSON_9>", mapping)
    assert out == "Hi Alice, id 300418277, <PERSON_9>"
    assert restore("<PERSON_1>", {}) == "<PERSON_1>"


async def test_step_done_when_example(use_config):
    """'My student ID is 300418277 and I have asthma' -> local only (policy local_only), sanitized."""
    services = build_services(use_config({"routing": {"stub_score": 1.0},
                                          "privacy": {"health_detail_policy": "local_only"}}))
    ctx = RequestContext(request_id="r", request=AskRequest(
        student_id="s", topic="asthma", question="My student ID is 300418277 and I have asthma. What helps?"))
    ctx = await PrivacyFilterStep(services).run(ctx)
    assert ctx.pii.sanitized_text == ("My student ID is <STUDENT_ID_1> and I have <HEALTH_DETAIL_1>. "
                                      "What helps?")
    assert ctx.pii.is_sensitive and not ctx.pii.cloud_safe
    assert ctx.pii_mapping == {"<STUDENT_ID_1>": "300418277", "<HEALTH_DETAIL_1>": "asthma"}
    ctx = await RouteStep(services).run(ctx)
    assert ctx.target == "local" and "forced local: not cloud_safe" in ctx.route.reasons


@pytest.mark.parametrize(("question", "cloud_safe", "sanitized"), [
    ("It's type 2 diabetes, what should I eat?", False, "It's <HEALTH_DETAIL_1>, what should I eat?"),
    ("Is it dangerous?", False, "Is it dangerous?"),  # refers back to the earlier detail
    ("Can metfromin cause nausea?", False, "Can <HEALTH_DETAIL_1> cause <HEALTH_DETAIL_2>?"),
    ("What does a normal ECG look like?", True, "What does a normal ECG look like?"),
])
async def test_health_detail_spread_over_two_messages(use_config, question, cloud_safe, sanitized):
    """G1-93: after a personal health detail in the session, a follow-up stays off the cloud."""
    services = build_services(use_config())
    history = [Turn(role="student", text="I was <HEALTH_DETAIL_1> last month."),
               Turn(role="tutor", text="ok")]
    ctx = RequestContext(request_id="r", history=history,
                         request=AskRequest(student_id="s", topic="type2_diabetes", question=question))
    ctx = await PrivacyFilterStep(services).run(ctx)
    assert ctx.pii.cloud_safe == cloud_safe
    assert ctx.pii.sanitized_text == sanitized


async def test_follow_up_without_health_history_is_unchanged(use_config):
    services = build_services(use_config())
    ctx = RequestContext(request_id="r", history=[Turn(role="student", text="What is <PERSON_1>'s rule?")],
                         request=AskRequest(student_id="s", topic="type2_diabetes",
                                            question="Is it dangerous?"))
    ctx = await PrivacyFilterStep(services).run(ctx)
    assert ctx.pii.cloud_safe and ctx.pii.entities == []


async def test_clean_question_is_not_sensitive(use_config):
    services = build_services(use_config())
    ctx = RequestContext(request_id="r", request=AskRequest(student_id="s", topic="asthma",
                                                            question="What triggers an asthma attack?"))
    ctx = await PrivacyFilterStep(services).run(ctx)
    assert ctx.pii.entities == [] and ctx.pii.cloud_safe and not ctx.pii.is_sensitive
    assert ctx.pii.sanitized_text == "What triggers an asthma attack?"


async def test_restore_step_puts_values_back(use_config):
    services = build_services(use_config())
    ctx = RequestContext(request_id="r", request=AskRequest(student_id="s", topic="asthma", question="q"),
                         answer="Hello <PERSON_1>, see <person_1>.")
    ctx.set_pii_mapping({"<PERSON_1>": "Wei Zhang"})
    ctx = await RestoreStep(services).run(ctx)
    assert ctx.answer == "Hello Wei Zhang, see Wei Zhang."
    assert ctx.pii_mapping  # kept for a possible regeneration in verify; `record` and the API clear it


def test_missing_spacy_model_stops_startup(use_config):
    from app.pipeline.runner import build_runner

    use_config({"privacy": {"spacy_model": "en_core_web_doesnotexist"}})
    with pytest.raises(PrivacyFilterUnavailable, match="spacy download en_core_web_doesnotexist"):
        build_runner(build_services(get_settings()))


# ------------------------------------------------------------------- the student's own identity (E4)
def test_known_identity_values_are_always_found(analyzer):
    text = "this is lucas bergeron, username p.intermediate, and Bergeron again; symptoms differ"
    found = analyzer.analyze(text, names=["Lucas Bergeron", "Lucas", "Bergeron", "Tom"],
                             usernames=["p.intermediate"])
    spans = {(f.type, text[f.start:f.end]) for f in found}
    assert ("PERSON", "lucas bergeron") in spans and ("PERSON", "Bergeron") in spans
    assert ("USERNAME", "p.intermediate") in spans
    assert not any("symptoms" in v or v == "tom" for _, v in spans)  # whole words only


def test_ask_redacts_the_students_own_name_and_username(api):
    api.make_student("p.intermediate", "Lucas Bergeron")
    api.login("p.intermediate")
    r = api.client.post("/api/v1/ask", json={
        "topic": "high_blood_pressure",
        "question": "hi it's lucas bergeron (p.intermediate). What does the bottom number mean?"})
    assert r.status_code == 200, r.text
    sent = api.local_llm.sent_text()  # the local model may see raw text; check what is stored instead
    assert "lucas bergeron" in sent.lower()
    with Session(api.services.engine) as db:
        stored = [row.sanitized_question for row in db.exec(select(RequestLog))]
    assert stored and "bergeron" not in stored[0].lower() and "p.intermediate" not in stored[0]
    assert "<PERSON_1>" in stored[0] and "<USERNAME_1>" in stored[0]


# ---------------------------------------------------------------- Beta upgrade (made-up sentences, not E6
# cases)
BETA_PROTECTED = [
    # someone else's health, named or described
    ("My neighbour Mrs. Okafor has diabetes and takes insulin.", ["Okafor", "diabetes", "insulin"]),
    ("My friend Priya keeps getting chest pains after the gym, should she worry?", ["Priya", "chest pains"]),
    ("Dev's grandma was hospitalized with pneumonia last week.", ["Dev", "pneumonia"]),
    ("My roommate, Tariq, has asthma.", ["Tariq", "asthma"]),
    # the student's own condition without "I have" / "my"
    ("Because of this awful migraine I could not study, what is the deadline?", ["migraine"]),
    ("The headache is killing me, can I get an extension?", ["headache"]),
    ("I feel awful today. I think it could be the flu.", ["the flu"]),
    ("Ugh, my migraines are acting up again before the exam.", ["migraines"]),
    ("I scored a 64% on the quiz and my sugar levels are all over the place.", ["64%", "sugar levels"]),
    # grades in context, other people's grades
    ("Can we talk about my GPA? It is only a 2.6 right now.", ["2.6"]),
    ("His grade is 71%.", ["71%"]),
    ("It was 52 percent on the midterm, is that a fail?", ["52 percent"]),
    # names and contact details the NER model or the patterns miss
    ("Thanks for the help! - Noor K.", ["Noor K."]),
    ("Hey Farid, can you check my reading list?", ["Farid"]),
    ("my id is 3 0 0 5 2 1 9 8 4, what is a stroke?", ["3 0 0 5 2 1 9 8 4"]),
    ("Text me at 6475550199 about the lab.", ["6475550199"]),
    ("Write to me: lee.wong AT gmail DOT com", ["lee.wong AT gmail DOT com"]),
    ("my number is six one three five five five zero one four two",
     ["six one three five five five zero one four two"]),
    # round 2: bare grades, lower-case names after a label or title, local phone numbers
    ("Could you look at my 71/100 from the lab?", ["71/100"]),
    ("How do I raise my D+ before finals?", ["D+"]),
    ("Result: 64% for student 300551234.", ["64%", "300551234"]),
    ("name: tomas, cell 613-555-0101", ["tomas", "613-555-0101"]),
    ("please ask prof nguyen about the asthma slides", ["nguyen"]),
    ("text me at 555-0142 after class", ["555-0142"]),
    # round 3: lower-case sign-offs and "x here", "subject score is X", a reading typo in a BP message
    ("is 70% enough to pass the cardiology block? - nadia brooks", ["nadia brooks"]),
    ("omar haddad here, can u resend the quiz link?", ["omar haddad"]),
    ("my renal quiz score is 52/D, so worried", ["52/D"]),
    ("pharm midterm mark went down to 61.5, my fault", ["61.5"]),
    ("I measured my blood pressure at 13/85 this morning.", ["13/85"]),
    ("My vision is 20/40 in the left eye. Is that normal?", ["20/40"]),  # not only BP (code review)
    # a coursework word elsewhere in the message does not unprotect a reading (code review of #15)
    ("My home monitor shows 150/95. Can I still go to the lab?", ["150/95"]),
    ("I checked: my eyes are 20/30 now. Will the vision unit be on the quiz?", ["20/30"]),
]
BETA_GENERAL = [
    "What GPA do I need for the nursing program? Is 3.0 enough?",
    "The quiz says the answer is B, but I think it is C. Why?",
    "Is question 12 on the quiz about asthma?",
    "Explain Cushing's syndrome and its effect on glucose levels.",
    "Is Parkinson's disease related to blood pressure?",
    "What does a bad migraine aura look like?",
    "I have a question. A severe asthma attack, what happens next?",
    "Why is blood pressure back to normal after exercise?",
    "Can you explain this migraine case study from the lecture?",
    "Which medications lower blood pressure the fastest?",
    "Group: Tom Becker",  # only the name, not "Group"
    "Is grade 3 hypertension an emergency?",
    "What does a Glasgow score of 8 mean for a patient?",
    "Explain Charcot triad in cholangitis.",
    "The room is 555-0142 on floor two.",
    "the doctor prescribed rest for the patient in the case study",
    "what is the McBurney point?",
    "any tips? - thanks",
    "is a score of 15 on the GCS normal?",
]


@pytest.mark.parametrize(("text", "values"), BETA_PROTECTED)
def test_beta_details_are_redacted(analyzer, text, values):
    found = analyzer.analyze(text)
    for value in values:
        start = text.index(value)
        covered = sum(max(0, min(f.end, start + len(value)) - max(f.start, start)) for f in found)
        assert covered >= 0.8 * len(value), (value, find(analyzer, text))


@pytest.mark.parametrize("text", BETA_GENERAL)
def test_beta_general_questions_untouched(analyzer, text):
    found = find(analyzer, text)
    if text.startswith("Group:"):
        assert ("PERSON", "Group") not in found
    else:
        assert found == []


@pytest.mark.parametrize(("question", "local"), [
    ("My name is Lena Park, student 300418277. How does diabetes affect the kidney?", True),
    ("Call me at 613-555-0148: is high blood pressure genetic?", True),
    ("How does diabetes affect the kidney?", False),  # no identifier
    ("I'm Lena Park, when is the quiz?", False),  # no health topic
])
async def test_identified_health_topic_policy(use_config, question, local):
    """Beta option: a question that identifies someone and mentions a health topic stays local."""
    services = build_services(use_config({"privacy": {"local_if_identified_health_topic": True}}))
    ctx = RequestContext(request_id="r", request=AskRequest(student_id="s", topic="type2_diabetes",
                                                            question=question))
    ctx = await PrivacyFilterStep(services).run(ctx)
    assert ctx.pii.cloud_safe == (not local)


async def test_identified_health_topic_policy_is_off_by_default(use_config):
    services = build_services(use_config())
    ctx = RequestContext(request_id="r", request=AskRequest(
        student_id="s", topic="type2_diabetes",
        question="My name is Lena Park, student 300418277. How does diabetes work?"))
    ctx = await PrivacyFilterStep(services).run(ctx)
    assert ctx.pii.cloud_safe


# Z22d: conditions a student gives as the reason for late work, which the term list missed (all fictional)
@pytest.mark.parametrize(("text", "kept"), [
    ("I have a perianal abscess and need to submit my assignment late. What is the late penalty?", "abscess"),
    ("Hi, I'm Ann Lee, student number 300123456. I have a perianal abscess, can I get an extension?",
     "abscess"),
    ("I have tonsillitis, can I write the quiz next week?", "tonsillitis"),
    ("My brother has bronchitis so I missed the lab.", "bronchitis"),
    ("I was diagnosed with pilonidal disease last week, can I defer the midterm?", "pilonidal disease"),
    ("My mother was hospitalized for a pulmonary embolism, so I could not come.", "pulmonary embolism"),
    ("I broke my wrist and cannot type the report.", "wrist"),
    ("I have a sprained ankle and missed the presentation.", "sprained ankle"),
    ("I got a concussion playing hockey.", "concussion"),
    ("I have kidney stones and was in the ER.", "kidney stones"),
    ("My dad has melanoma.", "melanoma"),
])
def test_z22d_personal_conditions_are_health_details(analyzer, text, kept):
    found = find(analyzer, text)
    assert any(t == "HEALTH_DETAIL" and kept in v for t, v in found), found


@pytest.mark.parametrize("text", [
    "How is an abscess treated?",
    "What is the difference between bronchitis and pneumonia?",
    "I have a question about fracture mechanics in steel beams.",
    "I'm studying how patients are diagnosed with sleep apnea.",
    "I have a diploma in electrical engineering.",
    "I have a question about stress fractures in long bones.",
    "Explain the stages of melanoma for the exam.",
    "I broke my laptop screen, can I submit on paper?",
    "I was treated for the midterm conflict by the department.",
    "I have a sprained ankle case study for the physiotherapy module.",
])
def test_z22d_general_questions_stay_cloud_safe(analyzer, text):
    assert not any(t == "HEALTH_DETAIL" for t, _ in find(analyzer, text)), find(analyzer, text)
