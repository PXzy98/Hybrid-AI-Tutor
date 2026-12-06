"""Semantic routing: independent capability, evidence-need and evidence-support gates."""

import numpy as np

from app.core.config import get_settings
from app.core.registry import routers
from app.core.schemas import EvidenceAssessment, RouteInput, RouteScore, SemanticAnalysis
from app.routing import course_question, question_type
from app.routing.evidence import assess_evidence
from app.routing.models import encode, encode_passages, load_weights, predict_heads

# Course-agnostic routing. A course logistics question (deadlines, grading, the course's name; question type
# head) is a lookup in the course's own files: when the relevance check finds a course-level passage for it,
# the local model answers, whatever the capability heads say about unfamiliar wording. The question must
# still be inside the training support: course material does not relax the out-of-distribution gate
# (decision of 2026-11-13, guide task T17).
LOGISTICS_LOCAL = True
# Off for the same decision. When on, a question outside the training support (nearest training question
# below ood_similarity_threshold) counts as inside it when one of this course's retrieved passages is this
# close (cosine, same encoder); it then needs QA-supported evidence to go local. Turn on only when the
# decision is revised. Not calibrated on graded local answers yet.
COURSE_SUPPORT = False
COURSE_SUPPORT_SIMILARITY = 0.5


@routers.register("semantic")
class SemanticRouter:
    def __init__(self):
        self.cfg = get_settings().routing

    def embed(self, question: str):
        return encode([question], self.cfg)[0]

    def question_kind(self, vector, course_type: str | None = None) -> str:
        """Course logistics or concept (T5); independent of the route decision."""
        return question_type.classify(vector, self.cfg, course_type)

    def classify(self, vector, method: str, course_type: str | None = None) -> SemanticAnalysis:
        """The heads of the course type when it has its own (V19), otherwise the shared heads."""
        if method not in self.cfg.enabled_methods:
            raise ValueError("routing method disabled")
        metadata, arrays = load_weights(self.cfg, method, course_type)
        values = predict_heads(vector, metadata, arrays)
        fresh = values["requires_fresh_evidence"] >= self.cfg.freshness_required_threshold
        reliable = values["nearest_similarity"] >= self.cfg.ood_similarity_threshold
        return SemanticAnalysis(
            method=method,
            cloud_probability=values["cloud_required"],
            evidence_probability=values["requires_evidence"],
            freshness_probability=values["requires_fresh_evidence"],
            nearest_similarity=values["nearest_similarity"],
            requires_evidence=fresh or values["requires_evidence"] >= self.cfg.evidence_required_threshold,
            requires_fresh_evidence=fresh,
            reliable=reliable,
            label_origin=metadata.get("label_origin", "unspecified"),
            reason="Calibrated semantic classification."
            if reliable
            else "Outside the semantic training support.",
        )

    def analyze(self, x: RouteInput) -> SemanticAnalysis:
        method = x.method or self.cfg.default_method
        if not x.sanitized_question.strip():
            return SemanticAnalysis(method=method, reason="Empty semantic input.")
        try:
            return self.classify(self.embed(x.contextual_question), method, x.course_type)
        except Exception:
            return SemanticAnalysis(
                method=method, reason="Semantic assets unavailable, invalid, or input too long."
            )

    def with_course_support(self, analysis: SemanticAnalysis, x: RouteInput) -> SemanticAnalysis:
        """The analysis, counted as inside the support when the question is outside the training questions but
        close to the course's own retrieved material (the heads were trained on a few subjects; the course
        index is what this course teaches). Evidence then becomes required: the passages have to answer it."""
        if not COURSE_SUPPORT or analysis.reliable or not x.passages or not x.sanitized_question.strip():
            return analysis
        try:
            question = self.embed(x.sanitized_question)
            passages = encode_passages([c.text for c in x.passages], self.cfg)
            closest = float(np.max(passages @ question))
        except Exception:  # noqa: BLE001 - no encoder or bad input: the analysis stays as it was
            return analysis
        if closest < COURSE_SUPPORT_SIMILARITY:
            return analysis
        return analysis.model_copy(update={
            "reliable": True,
            "requires_evidence": True,
            "reason": "Outside the training questions, but close to this course's material.",
        })

    def capable(self, analysis: SemanticAnalysis, threshold: float) -> bool:
        return analysis.reliable and analysis.cloud_probability < max(
            0, threshold - self.cfg.uncertainty_margin
        )

    @staticmethod
    def logistics(analysis: SemanticAnalysis) -> bool:
        return LOGISTICS_LOCAL and analysis.question_kind == "logistics"

    @staticmethod
    def course_question(x: RouteInput, analysis: SemanticAnalysis) -> bool:
        """Y21: a question about the course itself: logistics (T5), or a lecture or the course as a whole."""
        return (analysis.question_kind == "logistics"
                or course_question.is_course_question(x.sanitized_question))

    def course_local(self, x: RouteInput, analysis: SemanticAnalysis, threshold: float) -> bool:
        """Y21: a capable question about the course itself goes local without the passage-by-passage evidence
        check: its answer is in the course's own files, and a summary or a calendar row is rarely "the" answer
        of one passage. The capability gate (the cloud head, the training support) still applies, and a
        question that needs current information keeps the evidence check."""
        return (LOGISTICS_LOCAL and self.capable(analysis, threshold) and not analysis.requires_fresh_evidence
                and self.course_question(x, analysis))

    def wants_evidence(self, analysis: SemanticAnalysis, threshold: float) -> bool:
        """Run the evidence models: for a capable question, and for a logistics question (it may go local on
        course-level evidence alone)."""
        return self.capable(analysis, threshold) or self.logistics(analysis)

    def logistics_local(self, x: RouteInput, analysis: SemanticAnalysis,
                        evidence: EvidenceAssessment) -> bool:
        """A logistics question inside the training support whose evidence was checked: QA-supported, or (when
        it does not ask for current information) a course-level passage was judged relevant."""
        if not self.logistics(analysis) or not analysis.reliable or not evidence.checked:
            return False
        if evidence.status == "sufficient":
            return True
        if analysis.requires_fresh_evidence:
            return False
        return any(0 <= i < len(x.passages) and x.passages[i].metadata.get("module_id", 0) is None
                   for i in evidence.relevant_indices)

    def decide(
        self,
        x: RouteInput,
        analysis: SemanticAnalysis,
        threshold: float,
        evidence: EvidenceAssessment | None = None,
    ) -> RouteScore:
        capable = self.capable(analysis, threshold)
        if evidence is None:
            evidence = (
                assess_evidence(x, analysis, self.cfg)
                if self.wants_evidence(analysis, threshold)
                else EvidenceAssessment(status="unavailable", reason="Skipped: capability gate did not pass.")
            )
        allowed = capable and (not analysis.requires_evidence or evidence.status == "sufficient")
        by_course = not allowed and self.course_local(x, analysis, threshold)
        by_logistics = not allowed and not by_course and self.logistics_local(x, analysis, evidence)
        allowed = allowed or by_course or by_logistics
        # Final score is a POLICY SCORE. cloud_probability remains a separate classifier output.
        score = analysis.cloud_probability if allowed else max(threshold, analysis.cloud_probability)
        reasons = [
            analysis.reason,
            evidence.reason,
            "Local: a question about the course itself, answered from the course's own files."
            if by_course
            else "Local: a course logistics question answered from the course's own files."
            if by_logistics
            else "Local capability and evidence conditions passed."
            if allowed
            else "Cloud selected: capability, uncertainty, or evidence condition did not pass.",
        ]
        return RouteScore(
            score=score,
            target="local" if allowed else "cloud",
            method=analysis.method,
            reasons=reasons,
            analysis=analysis,
            evidence=evidence,
            accepted_indices=evidence.accepted_indices,
        )

    def route_score(self, x: RouteInput) -> RouteScore:
        return self.decide(x, self.analyze(x), self.cfg.threshold)
