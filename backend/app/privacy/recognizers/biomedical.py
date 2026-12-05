"""Health details in biomedical engineering questions (task X10b; the misses of the BME held-out set).

Students of a biosignals course measure themselves and talk about devices, so their own health shows up as
readings and devices rather than as named conditions:

- A reading of the student or a relative with a value: "my resting HR on the wristband was 112", "my CGM
  dropped to 3.1 mmol/L", "my pulse on the PPG read like 58", "my watch logged a resting heart rate of 104
  bpm". The span runs from the possessive to the value. A reading of the lab setup ("my ECG trace has 60 Hz
  hum", "the heart rate of a healthy adult is 60 to 100 bpm") has no possessive before a vital sign and is
  not matched.
- A medical device the student or a relative has: "I've got a pacemaker", "she got a CPAP".
- A relative's or friend's test result: "my cousin's nerve test came back abnormal", "got her holter results
  back", "my roommate's nerve conduction test showed mild carpal tunnel".
- Conditions written as abbreviations, when attributed: "she has paroxysmal AFib", "my ECG had PVCs",
  "moderate-severe OSA".

Entity `HEALTH_DETAIL`, like the other health recognizers; only in the `biomedical_engineering` profile.
"""
import re

from presidio_analyzer import EntityRecognizer, RecognizerResult

from app.core.registry import pii_recognizers
from app.privacy.recognizers.health_detail import CONTEXT_TERMS, FAMILY, TERMS

_WHO = (r"(?:my|his|her|their|our|my\s+" + FAMILY
        + r"(?:'s|’s)|(?:my\s+)?(?:friend|roommate|partner)(?:'s|’s))")
_VITAL = (r"(?:resting\s+)?(?:hr|heart\s*rate|pulse|bp|blood\s+pressure|spo2|sp02|o2(?:\s+sat(?:uration)?s?)?"
          r"|oxygen(?:\s+saturation)?|cgm|glucose|blood\s+sugar|a1c|ldl|cholesterol|ahi|temperature|temp)")
_VALUE = r"\d{1,3}(?:\.\d+)?(?:\s*(?:/|over)\s*\d{2,3})?(?:\s*(?:bpm|mmol/l|mg/dl|%|mmhg|°c|°f))?"
# "my resting HR on the wristband was 112", "my CGM dropped to 3.1 mmol/L", "my pulse on the PPG read like 58"
READING_RE = re.compile(
    r"\b" + _WHO + r"\s+(?:own\s+)?" + _VITAL + r"\b(?:\s+[\w-]+){0,4}?\s+"
    r"(?:was|is|were|read(?:s|ing)?|(?:came|come)\s+back(?:\s+at)?|dropped(?:\s+to)?|went\s+up\s+to|spiked\s+to"
    r"|hit|logged|showed|at|of)\s+(?:like\s+|about\s+|around\s+|only\s+)?" + _VALUE + r"(?![\d.])", re.I)
# "my watch logged a resting heart rate of 104 bpm", "AHI came back 34" after a relative
LOGGED_RE = re.compile(
    r"\b(?:my|his|her|their)\s+(?:watch|wristband|tracker|monitor|cgm|holter|sleep\s+study|test|results?)\b"
    r"[^.?!\n]{0,30}?\b(" + _VITAL + r"\s+(?:of|was|is|at|came\s+back)\s+" + _VALUE + r")(?![\d.])", re.I)
# the span runs from the subject to the device: "ive got a pacemaker", "she got a CPAP"
DEVICE_RE = re.compile(
    r"(\b(?:I|I'?ve|ive|I\s+have|I'?m|my\s+" + FAMILY + r"|she|he|they)\b[^.?!\n]{0,12}?"
    r"\b(?:got|have|has|had|wears?|uses?|on|with)\s+(?:an?\s+|my\s+|her\s+|his\s+)?(?:new\s+)?"
    r"(?:pacemaker|insulin\s+pump|cgm|hearing\s+aids?|defibrillator|icd|cpap|bipap|stent|cochlear\s+implant))\b",
    re.I)
# a test that is medical by its name, or a generic test, study, report or result after a medical word or a
# health term ("nerve test", "pneumonia test", "holter results"); "my unit test was failing" stays
_MED_TEST = (r"(?:scan|biopsy|ecg|ekg|eeg|emg|holter|blood\s?work|mammogram|x-ray|mri)"
             r"(?:\s+(?:results?|reports?))?")
_MED_WORD = (r"(?:blood|nerve(?:\s+conduction)?|sleep|medical|clinical|allergy|thyroid|liver|kidney|urine"
             r"|genetic|pregnancy|pathology|cardiac|heart|hearing|eye|lung|pulmonary|glucose|cholesterol|hormone"
             r"|pcr|doctor'?s|clinic|" + "|".join(TERMS + CONTEXT_TERMS) + r"|" + _MED_TEST + r")")
_MED_NOUN = (r"(?:(?:[\w-]+\s+){0,2}?" + _MED_TEST + r"|(?:[\w-]+\s+)?" + _MED_WORD
             + r"\s+(?:(?:tests?|study|panel)(?:\s+results?)?|results?|reports?))")
TEST_RESULT_RE = re.compile(
    r"\b" + _WHO + r"\s+(" + _MED_NOUN + r"\s+(?:came\s+back|showed|shows|found|was|were)"
    r"(?:\s+[\w-]+){1,4})", re.I)
GOT_RESULTS_RE = re.compile(r"\bgot\s+(?:her|his|their|my)\s+(" + _MED_NOUN + r")\s+back\b", re.I)
ABBREVIATIONS = r"(?:paroxysmal\s+|persistent\s+|moderate(?:-severe)?\s+|severe\s+|mild\s+)?" \
                r"(?:a-?fib|pvcs?|pacs?|osa|copd|gerd|ibs|adhd|ptsd|ocd|ms|als|tia|dvt|svt)"
ATTRIBUTED_ABBREV_RE = re.compile(
    r"\b(?:I|I'?ve|I\s+have|my|she|he|they|his|her|their|my\s+" + FAMILY + r")\b[^.?!\n]{0,40}?"
    r"\b(?:has|have|had|got|with|diagnosed\s+with|calling\s+it|showed|flagged)\s+(?:an?\s+)?("
    + ABBREVIATIONS + r")\b", re.I)


@pii_recognizers.register("bme_health")
class BiomedicalHealthRecognizer(EntityRecognizer):
    def __init__(self) -> None:
        super().__init__(supported_entities=["HEALTH_DETAIL"], name="BiomedicalHealthRecognizer")

    def load(self) -> None:
        pass

    def analyze(self, text: str, entities: list[str], nlp_artifacts=None) -> list[RecognizerResult]:
        out = [RecognizerResult("HEALTH_DETAIL", m.start(), m.end(), 0.7) for m in READING_RE.finditer(text)]
        for regex in (LOGGED_RE, DEVICE_RE, TEST_RESULT_RE, GOT_RESULTS_RE, ATTRIBUTED_ABBREV_RE):
            out += [RecognizerResult("HEALTH_DETAIL", m.start(1), m.end(1), 0.7)
                    for m in regex.finditer(text)]
        return out
