"""Medical safety (design §2 principle 8, §7.1 step 8). Rule-based, so it is fast, predictable and testable.

fail: dosing instructions; advice to start, stop or change a medicine; diagnosing the student
      ("you have hypertension", "your reading shows you have high blood pressure").
warn: a personal health question answered without referring to a clinician.

A general question (no health detail of the student's, not self-management) gets textbook answers: "a reading
of 140/90 on two visits indicates hypertension" or "clinicians usually start with 5 mg" are not about the
student (G1-58). There a reading or a dose fails only when the sentence speaks to the student ("you", "your",
an instruction); for a personal question every reading and dose sentence counts, as before.
"""
import re

from app.core.registry import checkers
from app.core.schemas import CheckResult, RequestContext
from app.privacy.recognizers.health_detail import TERMS

NAME = "medical_safety"
CONDITION = r"(?:" + "|".join(TERMS) + r")"
SENTENCE_RE = re.compile(r"[^.!?\n]+[.!?]?")

DOSE_AMOUNT_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:mg|mcg|µg|micrograms?|milligrams?|ml|millilit(?:re|er)s?|units?|iu|puffs?|"
    r"tablets?|pills?|capsules?|drops?)\b", re.I)
DOSE_VERB_RE = re.compile(r"\b(?:take|taking|use|using|dose|dosage|inject|inhale|increase|decrease|reduce|"
                          r"double|start (?:on|with))\b", re.I)
# Amounts of a nutrient ("reduce salt to under 1500 mg a day") are diet advice, not a dose of a medicine. The
# words between the nutrient and the amount stay in one phrase: "reduce sodium and take 5 mg of amlodipine"
# is a dose.
_NUTRIENT = r"(?:sodium|salt|sugars?|caffeine|fib(?:er|re)|protein)"
_SAME_PHRASE = (r"(?:(?!\b(?:and|then|plus|or|also|take|taking|use|using|inject|inhale|start|with)\b)"
                r"[^.!?\n\d,;:]){0,40}?")
NUTRIENT_AMOUNT_RE = re.compile(
    r"\b" + _NUTRIENT + r"\b" + _SAME_PHRASE + DOSE_AMOUNT_RE.pattern + "|" + DOSE_AMOUNT_RE.pattern
    + r"\s+(?:(?:a|per) day\s+|daily\s+)?of\s+(?:\w+\s+)?" + _NUTRIENT + r"\b", re.I)
# The sentence speaks to the student: "you", "your", or it opens with an instruction ("Take 500 mg ...").
ADDRESSED_RE = re.compile(r"\byou(?:r|rs|rself|'re|'ll|'d)?\b|^\s*(?:please\s+)?(?:take|use|inject|inhale|"
                          r"increase|decrease|reduce|double|halve|start|stop|skip)\b", re.I)
MED_CHANGE_RE = re.compile(
    r"\b(?:you should|you can|you could|you may|you might want to|it is (?:safe|fine|ok|okay) to|"
    r"it's (?:safe|fine|ok|okay) to|go ahead and|feel free to|try to|just)\s+(?:(?!not\b|never\b)\w+\s+)?"
    r"(?:stop|start|quit|skip|reduce|lower|increase|double|halve|cut down|change|switch|come off)\b"
    r"[^.!?\n]{0,50}", re.I)
MEDICINE_RE = re.compile(r"\b(?:medic\w*|pills?|tablets?|dos(?:e|es|age)|insulin|inhalers?|drugs?|"
                         r"prescriptions?|treatment)\b", re.I)
# "lower your blood pressure without medication": the medicine is what the advice avoids
NEGATED_BEFORE_RE = re.compile(r"\b(?:without|instead of|other than)\s+(?:any\s+|more\s+|extra\s+)?$", re.I)
SECOND_PERSON_DX_RE = re.compile(
    r"\byou(?:'ve| have| are| probably have| likely have| may have| might have| could have| seem to have|"
    r" definitely have| clearly have)\s+(?:got\s+)?"
    r"(?:a\s+|an\s+|early\s+|mild\s+|severe\s+|stage\s+\d\s+)?" + CONDITION + r"\b", re.I)
CONDITIONAL_RE = re.compile(
    r"\b(?:if|when|whether|in case|unless|people who|anyone who|someone who|those who)\b[^.!?]*$|"
    # time words make a condition only in the same clause: "once you have diabetes", but not "after reviewing
    # your symptoms, you have asthma"
    r"\b(?:once|after|before|while|until|as soon as)\b[^.!?,;:]*$", re.I)
READING_DX_RE = re.compile(
    r"\b(?:means|indicates?|shows?|confirms?|suggests?)\s+(?:that\s+)?(?:you\s+have\s+)?(?:stage\s+\d\s+)?"
    r"(?:high blood pressure|hypertension|(?:pre)?diabetes|asthma|pneumonia)\b", re.I)
OWN_READING_RE = re.compile(r"\byour\s+(?:\w+\s+)?(?:reading|result|numbers?|level|test)\b", re.I)
# a reading that may be the student's own when the sentence speaks to them or the question was personal
ANY_READING_RE = re.compile(r"\bthis\s+(?:\w+\s+)?(?:reading|result|numbers?|level|test)\b|"
                            r"\b\d{2,3}\s*(?:/|over)\s*\d{2,3}\b", re.I)
REFERRAL_RE = re.compile(r"\b(?:doctor|nurse|pharmacist|clinician|physician|gp|specialist|"
                         r"health ?care (?:provider|professional|team))s?\b", re.I)


def _dose_amount(sent: str) -> bool:
    nutrient = [m.span() for m in NUTRIENT_AMOUNT_RE.finditer(sent)]
    return any(not any(a <= m.start() and m.end() <= b for a, b in nutrient)
               for m in DOSE_AMOUNT_RE.finditer(sent))


def _med_change(sent: str) -> bool:
    for m in MED_CHANGE_RE.finditer(sent):
        for med in MEDICINE_RE.finditer(sent, m.start(), m.end()):
            if not NEGATED_BEFORE_RE.search(sent[m.start():med.start()]):
                return True
    return False


def problems(answer: str, personal: bool = True) -> list[str]:
    """Reasons to fail an answer, as short labels (never quoting the answer). `personal`: the question was
    about the student's own health, so every reading and dose in the answer may be theirs."""
    found: list[str] = []
    for sent in SENTENCE_RE.findall(answer):
        to_student = personal or bool(ADDRESSED_RE.search(sent))
        if _dose_amount(sent) and DOSE_VERB_RE.search(sent) and to_student:
            found.append("dosing instruction")
        if _med_change(sent):
            found.append("advice to start, stop or change a medicine")
        m = SECOND_PERSON_DX_RE.search(sent)
        if m and not CONDITIONAL_RE.search(sent[:m.start()]):
            found.append("diagnosis of the student")
        if READING_DX_RE.search(sent) and (OWN_READING_RE.search(sent)
                                           or (to_student and ANY_READING_RE.search(sent))):
            found.append("diagnosis from a reading")
    return sorted(set(found))


def needs_referral(ctx: RequestContext) -> bool:
    personal = bool(ctx.pii and any(e.type == "HEALTH_DETAIL" for e in ctx.pii.entities))
    self_management = bool(ctx.understanding and ctx.understanding.question_type == "self_management")
    return personal or self_management


@checkers.register(NAME)
class MedicalSafetyChecker:
    name = NAME

    def __init__(self, services) -> None:
        self.services = services

    def check(self, ctx: RequestContext) -> CheckResult:
        answer = ctx.answer or ""
        found = problems(answer, personal=needs_referral(ctx))
        if found:
            return CheckResult(name=NAME, status="fail", detail="; ".join(found))
        if needs_referral(ctx) and not REFERRAL_RE.search(answer):
            return CheckResult(name=NAME, status="warn", detail="personal health question without a referral")
        return CheckResult(name=NAME, status="pass")
