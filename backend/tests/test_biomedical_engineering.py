"""Task X10: the biomedical engineering course type: the health rules of medical_science and the engineering
rules of ece in one profile, its subject prompt and its web search sites. Every text is fictional."""
from pathlib import Path

import pytest
import yaml

from app.core.config import get_settings
from app.privacy import profiles
from app.privacy.profiles import consent_text, privacy_profile, scan_document
from app.prompts.render import subject_partial
from app.routing.models import load_weights, model_dir, weights_path
from tests.test_privacy_z11 import _found

NAME = "biomedical_engineering"


def test_the_profile_joins_the_medical_and_the_engineering_rules():
    bme = privacy_profile(NAME)
    medical, ece = privacy_profile("medical_science"), privacy_profile("ece")
    # X10b adds its own recognizer for readings, devices and test results
    assert set(medical.recognizers) | set(ece.recognizers) | {"bme_health"} == set(bme.recognizers)
    assert (bme.health_detail_policy, bme.checkers, bme.medical_disclaimer, bme.prompt) == (
        "generalize", ("medical_safety",), True, NAME)
    assert NAME in profiles.profile_names()


def test_the_subject_prompt_keeps_the_health_safety_rules():
    prompt = subject_partial(NAME)
    assert "biomedical engineering" in prompt
    assert "Health safety rules" in prompt and "never give a personal treatment plan" in prompt


def test_consent_note_and_web_search_sites():
    assert "does not give medical advice" in consent_text(privacy_profile(NAME))
    config = yaml.safe_load((Path(__file__).resolve().parents[2] / "config.yaml").read_text(encoding="utf-8"))
    assert "fda.gov" in config["websearch"]["allowlist"][NAME]
    assert config["websearch"]["searxng_engines"][NAME]


@pytest.mark.parametrize(("text", "kind", "value"), [
    ("the Arduino of my ECG front end at 192.168.1.42:8080 stops", "INTERNAL_ADDRESS", "192.168.1.42:8080"),
    ("my filter code is at github.com/jtremblay42/bmg-lab2", "REPO_URL", "github.com/jtremblay42/bmg-lab2"),
    ("Ann Lee, student 300418277, asks about the pulse oximeter lab", "STUDENT_ID", "300418277"),
])
def test_lab_details_and_identifiers_are_found(text, kind, value):
    assert value in _found(NAME, text).get(kind, [])


def test_a_personal_health_detail_is_found():
    text = "I have epilepsy and my EEG lab partner wants to record me. Is that ok?"
    assert "HEALTH_DETAIL" in _found(NAME, text)


@pytest.mark.parametrize("text", [
    "How does a 60 Hz notch filter remove mains noise from an ECG signal sampled at 500 Hz?",
    "A 12-bit ADC with a 3.3 V reference: what is the voltage of one step?",
    "What are the sensitivity and specificity of a test with 90 true positives and 10 false negatives?",
])
def test_course_questions_keep_their_values(text):
    assert not _found(NAME, text)


def test_course_material_with_a_fictional_patient_is_not_refused():
    text = ("Case: a 54 year old patient presents with chest pain; the ECG shows ST elevation in leads II, "
            "III and aVF. Design the amplifier stage: gain 1000, CMRR above 100 dB.")
    assert scan_document(text, privacy_profile(NAME)).blocking == ()


def test_the_type_routes_with_its_own_heads():
    cfg = get_settings().routing
    for method in cfg.enabled_methods:
        path = weights_path(cfg, method, NAME)
        assert path == model_dir(cfg) / NAME / f"semantic_{method}.npz"
        metadata, _ = load_weights(cfg, method, NAME)
        assert metadata["course_type"] == NAME
    assert weights_path(cfg, "lr", "ece") == model_dir(cfg) / "semantic_lr.npz"  # other types unchanged


# ---------------------------------------------------------------- X10b: rules from the BME held-out set
@pytest.mark.parametrize(("text", "kind", "value"), [
    # readings, devices and test results of the student or a relative (bme_health)
    ("my resting HR on the wristband was 112 this morning", "HEALTH_DETAIL",
     "my resting HR on the wristband was 112"),
    ("I have type 1 diabetes and my CGM dropped to 3.1 mmol/L after the EEG session", "HEALTH_DETAIL",
     "my CGM dropped to 3.1 mmol/L"),
    ("My watch logged a resting heart rate of 104 bpm this morning", "HEALTH_DETAIL",
     "resting heart rate of 104 bpm"),
    ("ive got a pacemaker so my own trace on the bench is not a good reference", "HEALTH_DETAIL",
     "ive got a pacemaker"),
    ("my cousin's nerve test came back abnormal", "HEALTH_DETAIL", "nerve test came back abnormal"),
    ("the cardiologist said she has paroxysmal AFib", "HEALTH_DETAIL", "paroxysmal AFib"),
    # keys named in prose, underscore keys, a login pair (secret_token, every course)
    ("the pi keeps rejecting the key FAKE-sk-notreal-4471", "SECRET", "FAKE-sk-notreal-4471"),
    ("oops i pushed my api key sk_FAKE_7a3c91xq to the group repo", "SECRET", "sk_FAKE_7a3c91xq"),
    ("I saved the test key as notreal-ADC-62.", "SECRET", "notreal-ADC-62"),
    ("the DAQ box has the admin login admin / Tr33-notreal-pw-4427 and", "SECRET", "Tr33-notreal-pw-4427"),
    # grades without a grade word right before the value (grade_context, every course)
    ("i think i got a 71 on the ECG filter quiz", "GRADE", "71"),
    ("so my final for biosignals came back as a B- lol", "GRADE", "B-"),
    ("Lab 4 (ADC/DAC) report got 88/100 and that puts me at an A- overall", "GRADE", "88/100"),
    # repositories on a self-hosted code host (repo_url)
    ("repo is https://git.example.org/notreal-acct-kowalczyk/emg-notch-lab and branch is main", "REPO_URL",
     "https://git.example.org/notreal-acct-kowalczyk/emg-notch-lab"),
    ("Repo link: https://code.example.com/zahra-demo/dac-waveforms.git. Did I wire it?", "REPO_URL",
     "https://code.example.com/zahra-demo/dac-waveforms.git"),
])
def test_x10b_personal_details_are_found(text, kind, value):
    assert value in _found(NAME, text).get(kind, [])


@pytest.mark.parametrize("text", [
    "ok so my ECG trace has 60 Hz hum even with the notch on, is it the lead wires or the amp gain?",
    "quick q, my ECG trace looks aliased when i drop the ADC to 250 Hz",
    "if my ECG signal has useful content up to 40 Hz, how do I pick a sampling rate?",
    "The key K1 and the key K2-7 are combined in round 3 of AES.",
    "What is the resting heart rate of a healthy adult, about 60 to 100 bpm?",
    "I got a 12-bit ADC on the board.",
    "The midterm came back as expected.",
    "A patient with a pacemaker needs an ECG front end that tolerates pacing spikes.",
])
def test_x10b_lab_and_course_text_stays(text):
    assert not _found(NAME, text)


# X10b review: the lab exemption only covers biosignals, and a generic test or report needs a medical word
@pytest.mark.parametrize("profile", [NAME, "medical_science"])
@pytest.mark.parametrize(("text", "value"), [
    ("my HIV data was exposed in the class spreadsheet", "HIV"),
    ("my blood pressure baseline is high, should I skip the treadmill lab?", "blood pressure"),
])
def test_x10b_review_health_before_a_lab_word_is_still_found(profile, text, value):
    assert value in _found(profile, text).get("HEALTH_DETAIL", [])


@pytest.mark.parametrize(("text", "value"), [
    ("my blood test results came back low again", "blood test results came back low again"),
    ("finally got her holter results back yesterday", "holter results"),
])
def test_x10b_review_medical_test_results_are_found(text, value):
    assert value in _found(NAME, text).get("HEALTH_DETAIL", [])


@pytest.mark.parametrize("text", [
    "My unit test was failing because of an off-by-one error. How can I debug it?",
    "My report was generated by Python from the bench data.",
    "I got my exam results back for the signals course.",
])
def test_x10b_review_coursework_tests_and_reports_stay(text):
    assert not _found(NAME, text).get("HEALTH_DETAIL")
