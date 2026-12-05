"""Question type head (T5): course logistics (deadlines, grading, schedule, policies) vs concept.

A small logistic-regression head on the same local sentence embedding the router already computes. It lives in
its own weight file next to the routing models and never changes a route decision: it only sets
`SemanticAnalysis.question_kind`, which later steps use (logistics skips personalization and prefers the
course-level files). Without the file, or with weights of another encoder, every question is a concept
question. Train it with `python -m app.routing.question_type_train`.

A third kind, `own_learning` (Y17), is a rule, not a head, and comes first: a question about the student's own
progress, level, mistakes, quiz results or earlier questions, or for a plan "for me". Its answer is in the
student's learning record, which only the local model may see (rule 2), so the route step keeps it local for
every course type. "my circuit", "my project" or "my code" are course questions: the rule needs a word of the
learning record ("my progress", "my level", "did I pass", "for me" next to a plan), not "my" alone.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

import numpy as np

from app.core.config import RoutingConfig
from app.routing.models import model_dir, type_dir

QuestionKind = Literal["concept", "logistics", "own_learning"]
# "my level shifter", "my level of the signal": a circuit, not the student's level
_LEVEL_NOT_RECORD = (r"(?!\s+(?:shifters?|detectors?|meters?|sensors?|sets?|triggered|"
                     r"of\s+(?:the\s+)?(?:signal|voltage|noise)))")
OWN_LEARNING_RE = re.compile("|".join([
    # the record itself: "my progress", "my learning profile", "my weakest topics", "my quiz score"
    r"\bmy\s+(?:(?:learning|student|course)\s+)?(?:profile|progress|mastery|misconceptions?|strengths?|"
    r"weakness(?:es)?|weakest\s+\w+|weak\s+(?:areas?|points?|spots?|topics?))\b",
    r"\bmy\s+(?:current\s+|overall\s+|mastery\s+)?(?:level|standing|performance)\b" + _LEVEL_NOT_RECORD,
    # not the grading rules: "how is my grade weighted", "before my grade drops" are logistics
    r"(?<!how\sis\s)\bmy\s+(?:(?:quiz|test|exam|midterm|final|practice(?:\s+quiz)?)\s+)?(?:grades?|marks|scores?)\b"
    r"(?!\s+(?:is\s+)?(?:weighted|split|made\s+up|calculated|computed|counted|drops?|dropping))",
    r"\bmy\s+(?:quiz|test|exam|midterm|practice(?:\s+quiz)?)\s+results?\b",
    r"\bmy\s+(?:knowledge\s+(?:gaps?|level)|learning\s+(?:record|history|gaps?)|(?:question|chat|conversation)\s+"
    r"history|(?:common|usual|recurring|typical|frequent)\s+mistakes)\b",
    # questions about oneself: "am I weakest", "did I pass", "how well do I understand", "what did I ask"
    r"\b(?:misconceptions?|mistakes|gaps|weak(?:nesses|\s+spots|\s+points))\s+(?:do|did)\s+I\b",
    r"\b(?:am\s+I|I\s+am|I'm)\s+(?:the\s+)?(?:weakest|strongest|weak|strong|behind|doing)\b",
    r"\b(?:did|have)\s+I\s+(?:pass(?:ed)?|fail(?:ed)?|score|do\s+(?:well|badly|on))\b",
    r"\bdid\s+I\s+(?:get|answer)\b[^?.!]{0,30}\b(?:wrong|right|correct|incorrect)\b",
    r"\bhow\s+well\s+do\s+I\s+(?:understand|know)\b",
    r"\bwhat\s+(?:did|have)\s+I\s+(?:ask(?:ed)?|get\s+wrong|miss(?:ed)?)\b",
    r"\b(?:the\s+)?questions\s+I(?:'ve|\s+have)?\s+asked\b",
    # content at the student's own level
    r"\b(?:given|based\s+on|considering|from)\s+what\s+I\s+(?:already\s+)?know\b",
    r"\bhow\s+much\s+I\s+(?:already\s+)?know\b",
    r"\b(?:parts|topics|things)\s+I\s+(?:already\s+)?(?:know|understand)\s+well\b",
    r"\bwhat\s+I(?:'m|\s+am)\s+(?:weakest|weak|worst)\s+(?:at|in)\b",
    r"\bwhat\s+should\s+I\s+(?:study|review|work\s+on|focus\s+on)\s+next\b",
    # a plan for me
    r"\b(?:plan|schedule|review\s+session|study\s+session|study\s+guide|revision)\b[^?.!]{0,60}\bfor\s+me\b",
    r"\b(?:make|create|build|design|give|write)\s+me\s+(?:a|an)\b[^?.!]{0,40}\b(?:plan|schedule|session)\b",
    r"\bplan\s+my\s+(?:study|studying|revision|review|week)\b",
    r"\bcompared\s+(?:to|with)\s+(?:the\s+rest\s+of\s+)?(?:the\s+class|my\s+classmates|other\s+students)\b",
]), re.I)


def own_learning(question: str) -> bool:
    """A question about the student's own learning (Y17), from the current question alone."""
    return bool(OWN_LEARNING_RE.search(question))
WEIGHTS_NAME = "question_type.npz"
SCHEMA_VERSION = 1


def weights_path(cfg: RoutingConfig, course_type: str | None = None) -> Path:
    """The course type's own head when it has one (V19, `<model_dir>/<type>/`), otherwise the shared one."""
    folder = type_dir(cfg, course_type)
    if folder is not None and (folder / WEIGHTS_NAME).is_file():
        return folder / WEIGHTS_NAME
    return model_dir(cfg) / WEIGHTS_NAME


@lru_cache(maxsize=4)
def _load(path: str, modified_ns: int, size: int):
    del modified_ns, size  # part of the cache key so retraining takes effect
    with np.load(path, allow_pickle=False) as file:
        arrays = {k: file[k].copy() for k in file.files if k != "metadata"}
        metadata = json.loads(str(file["metadata"]))
    return metadata, arrays


def load_weights(cfg: RoutingConfig, course_type: str | None = None):
    path = weights_path(cfg, course_type)
    stat = path.stat()
    metadata, arrays = _load(str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    if (metadata.get("schema_version") != SCHEMA_VERSION
            or metadata.get("embedding_model") != cfg.embedding_model):
        raise ValueError("question type weights and configured encoder do not match")
    return metadata, arrays


def logistics_probability(vector: np.ndarray, metadata: dict, arrays: dict) -> float:
    if vector.shape != (metadata["dimension"],) or not np.isfinite(vector).all():
        raise ValueError("invalid semantic embedding")
    z = float(arrays["coef"] @ vector + arrays["intercept"][0])
    return float(1 / (1 + np.exp(-np.clip(z, -50, 50))))


def classify(vector: np.ndarray, cfg: RoutingConfig, course_type: str | None = None) -> QuestionKind:
    """The kind of the question with this embedding; "concept" whenever the head is missing or unusable."""
    try:
        metadata, arrays = load_weights(cfg, course_type)
        p = logistics_probability(vector, metadata, arrays)
    except (OSError, ValueError, KeyError, TypeError):
        return "concept"
    return "logistics" if p >= metadata.get("threshold", 0.5) else "concept"
