"""Dates of birth and street addresses (E6 gaps).

A date counts only next to "born", "DOB", "date of birth" or "birthday": dates in general ("since March",
"the 2017 guideline") are course content, not personal data. Ages are deliberately NOT redacted: age is
relevant to many health-education answers (blood pressure targets, screening) and is a weak identifier alone.
"""
import re

from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult

from app.core.registry import pii_recognizers

_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
          r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|janvier|février|mars|avril|mai|juin|juillet|août|septembre|"
          r"octobre|novembre|décembre)")
_DATE = (r"(?:\d{1,2}\s+" + _MONTH + r"\s+\d{4}|" + _MONTH + r"\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}|"
         r"\d{1,2}/\d{1,2}/\d{2,4})")
# Street types that are rarely anything else, and those that are also everyday words ("take place", "the main
# way", "drive a motor", "a head CT"): the latter and the name words before them must be capitalized or in
# capitals ("18 Maple Drive", "18 MAPLE DRIVE"), or follow an address cue ("I live at 18 maple drive").
# Presidio matches case-insensitively, so "(?-i:...)" turns case back on for them.
_STREET = r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Parkway|Pkwy|rue|chemin)"
_WORDS = "Drive Lane Ln Crescent Cres Way Court Ct Place Pl Terrace Circle".split()
_STREET_WORD = "(?:" + "|".join(_WORDS) + ")"
_STREET_WORD_CASED = "(?:" + "|".join(f"{w}|{w.upper()}" for w in _WORDS) + ")"
# A number right after one of these words numbers a part of the course, not a house: "lecture 3 take place",
# "week 5 Place", "room 2 Main Street".
_COURSE_UNITS = ("lecture lec week wk room rm chapter ch module unit lab slide slides section sec part page "
                 "question exercise problem figure fig table tutorial assignment quiz class session step day "
                 "lesson topic test midterm exam homework hw case level year term phase stage group team "
                 "version equation eq item task").split()
_NOT_COURSE_UNIT = "".join(rf"(?<!\b{w}\s)" for w in _COURSE_UNITS)
_ADDRESS_CUE_RE = re.compile(
    r"\b(?:I\s+live|lives?\s+(?:at|on)|living\s+(?:at|on)|(?:my|home|mailing|street)\s+address|address\s+is|"
    r"send\s+(?:it|this|them)\s+to|(?:my|our)\s+(?:house|apartment|place|home)\s+is|moved\s+to|"
    r"located\s+at|staying\s+at)\b", re.I)
_ANY_CASE_RE = re.compile(_NOT_COURSE_UNIT + r"\b\d{1,5}\s+(?:[A-Za-z][\w'.-]*\s+){1,3}" + _STREET_WORD
                          + r"\b\.?", re.I)


@pii_recognizers.register("date_of_birth")
class DateOfBirthRecognizer(PatternRecognizer):
    def __init__(self) -> None:
        super().__init__(
            supported_entity="DATE_OF_BIRTH",
            patterns=[Pattern("dob", r"(?i)\b(?:born(?:\s+on)?|DOB|date of birth|birthday(?:\s+is)?|"
                                     r"né(?:e)?\s+le)\s*[:\-]?\s*" + _DATE, 0.75)],
        )


@pii_recognizers.register("address")
class StreetAddressRecognizer(PatternRecognizer):
    """“75 Laurier Ave E”, “1200 Bank Street, unit 4”, “12 rue Rideau”."""

    def __init__(self) -> None:
        super().__init__(
            supported_entity="ADDRESS",
            patterns=[
                Pattern("number street type",
                        _NOT_COURSE_UNIT + r"\b\d{1,5}\s+(?:(?:[A-Z][\w'.-]*\s+){1,3}" + _STREET
                        + r"|(?-i:(?:[A-Z][\w'.-]*\s+){1,3}" + _STREET_WORD_CASED + r"))\b\.?(?:\s+[NSEW]\b)?"
                        r"(?:,?\s*(?:unit|apt\.?|apartment|suite)\s*\d+)?", 0.6),
                Pattern("french street",
                        r"(?i)\b\d{1,5},?\s+(?:rue|avenue|boulevard|chemin)\s+(?:[\w'-]+\s?){1,3}", 0.6),
            ],
        )

    def analyze(self, text, entities, nlp_artifacts=None, regex_flags=None):
        results = super().analyze(text, entities, nlp_artifacts, regex_flags) or []
        if "ADDRESS" in entities and _ADDRESS_CUE_RE.search(text):  # "I live at 18 maple drive"
            for m in _ANY_CASE_RE.finditer(text):
                if not any(r.start <= m.start() < r.end for r in results):
                    results.append(RecognizerResult("ADDRESS", m.start(), m.end(), 0.6))
        return results
