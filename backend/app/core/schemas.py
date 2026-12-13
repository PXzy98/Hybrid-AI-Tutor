"""Shared data models: the contract between pipeline steps, the API and teammates' components.

Design: docs/v4-implementation-guide.md section 6. Teammates code against these models, so any change here
must be stated in the PR that makes it (guide section 6). Never rename or remove a field
without agreement.
"""

from datetime import UTC, datetime
from time import perf_counter
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

Level = Literal["basic", "intermediate", "advanced"]
Sequencing = Literal["example_first", "concept_first"]
Detail = Literal["concise", "detailed"]
Target = Literal["local", "cloud"]


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- request / privacy
class AskRequest(BaseModel):
    session_id: str = ""  # empty -> the API starts a new session
    course_id: str = "default"
    student_id: str = Field(min_length=1)  # internal pseudonymous ID, never the real student number
    topic: str = Field(min_length=1)  # must be listed in config.yaml (checked by the API)
    question: str = Field(min_length=1, max_length=4000)
    language: str = "en"
    routing_method: Literal["lr", "svm"] | None = None


class PIIEntity(BaseModel):
    type: str  # e.g. PERSON, STUDENT_ID, HEALTH_DETAIL
    text: str
    start: int
    end: int
    score: float
    placeholder: str  # e.g. <PERSON_1>


class PIIResult(BaseModel):
    entities: list[PIIEntity] = []
    is_sensitive: bool = False
    cloud_safe: bool = True  # False -> the request must stay local
    sanitized_text: str
    llm_checked: bool = False  # the local model's check (privacy.llm_check) ran once for this request


# ------------------------------------------------------------------- RAG / routing
class Chunk(BaseModel):
    text: str
    source: str
    topic: str
    score: float
    kc_ids: list[str] = []
    level: Level | None = None
    # Optional; old Retriever implementations continue to work unchanged.
    # approved=False rejects a source; verified_at/valid_until support freshness checks.
    metadata: dict[str, Any] = {}


class RouteInput(BaseModel):
    sanitized_question: str
    topic: str
    pii: PIIResult
    passage_count: int = Field(ge=0)
    level: Level | None = None
    kc_ids: list[str] = []
    passages: list[Chunk] = []
    method: Literal["lr", "svm"] | None = None
    retrieval_status: str = "unknown"
    conversation_context: str = ""
    # the course type (a privacy profile name, V19): selects its own routing heads when it has them
    course_type: str | None = None

    @property
    def contextual_question(self) -> str:
        if not self.conversation_context:
            return self.sanitized_question
        return (
            f"Previous student questions: {self.conversation_context}\n"
            f"Current question: {self.sanitized_question}"
        )


class SemanticAnalysis(BaseModel):
    method: str
    cloud_probability: float = Field(1, ge=0, le=1)
    evidence_probability: float = Field(1, ge=0, le=1)
    freshness_probability: float = Field(0, ge=0, le=1)
    nearest_similarity: float = Field(0, ge=-1, le=1)
    requires_evidence: bool = True
    requires_fresh_evidence: bool = False
    reliable: bool = False
    label_origin: str = "unavailable"
    reason: str = "semantic models unavailable"
    # v4 (task T5): course logistics (deadlines, grading) skip personalization and prefer the syllabus;
    # own_learning (Y17): about the student's own learning record, kept local
    question_kind: Literal["concept", "logistics", "own_learning"] = "concept"


class EvidenceAssessment(BaseModel):
    status: Literal["not_required", "unavailable", "empty", "insufficient", "uncertain", "sufficient"]
    retrieved_count: int = 0
    accepted_indices: list[int] = []  # best QA-supported passage per question unit: the routing decision
    # passages the relevance model judged relevant to the question: what the answer may use
    relevant_indices: list[int] = []
    checked: bool = False  # the evidence models actually ran (False: skipped, missing or failed)
    coverage: float = Field(0, ge=0, le=1)
    # A QA-support estimate, not a factual-correctness probability.
    support_scores: list[float] = []
    reason: str = ""


class RoutingProgress(BaseModel):
    stage: str
    status: Literal["running", "completed", "skipped", "failed"]
    elapsed_ms: float
    duration_ms: float | None = None
    detail: str = ""


class RouteScore(BaseModel):
    score: float = Field(ge=0.0, le=1.0)  # >= routing.threshold -> cloud
    reasons: list[str] = []
    target: Target | None = None
    method: str | None = None
    analysis: SemanticAnalysis | None = None
    evidence: EvidenceAssessment | None = None
    # Only accepted course evidence is passed to either generator.
    accepted_indices: list[int] = []


# ------------------------------------------------------------------------------ LLM
class LLMResult(BaseModel):
    text: str
    model: str
    backend: Target
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: float
    fell_back: bool = False
    cut_off: bool = False  # the model stopped at max_tokens: the answer is incomplete
    reasoning_tokens: int | None = None  # hidden reasoning, part of completion_tokens (Responses API)


class CheckResult(BaseModel):
    name: str
    status: Literal["pass", "warn", "fail"]
    detail: str = ""


class Turn(BaseModel):
    role: Literal["student", "tutor"]
    text: str  # sanitized text only
    created_at: datetime = Field(default_factory=_now)


class StoredTurn(Turn):
    """A turn as the conversation store keeps it (V22). API v1 still declares `Turn`, so its responses keep
    their shape; API v2 conversations return these fields too. Student turns leave them empty."""
    sources: list["Source"] = []  # what the answer cited
    target: Target | None = None  # the model that answered
    cut_off: bool = False  # the answer stopped at the model's max_tokens
    notes: list[str] = []  # the fixed notes shown under the answer (V22 N6)


# -------------------------------------------------------------------------- learner
class Preferences(BaseModel):
    sequencing: Sequencing = "example_first"
    detail: Detail = "concise"
    source: Literal["default", "onboarding", "feedback"] = "default"


class KcState(BaseModel):
    kc_id: str
    p_mastery: float = Field(ge=0.0, le=1.0)
    level: Level
    n_obs: int = 0
    last_seen: datetime | None = None


class MisconceptionRef(BaseModel):
    id: str
    kc_id: str
    statement: str
    correction: str
    status: Literal["suspected", "confirmed", "resolved"]


class KcRecommendation(BaseModel):
    kc_id: str
    name: str
    reason: str


class CloudLabels(BaseModel):
    """The only learner information that may reach the cloud (design §8.1)."""

    model_config = ConfigDict(extra="forbid")

    level: Level
    sequencing: Sequencing
    detail: Detail


class RecordKc(BaseModel):
    module: str  # the module's title
    name: str  # the KC's name
    band: str  # as on My progress: basic / intermediate / advanced / mastered


class RecordQuiz(BaseModel):
    title: str
    score: int
    total: int
    wrong_kcs: list[str] = []  # names of the KCs of the wrongly answered questions


class OwnRecord(BaseModel):
    """Y18: the student's own learning record, for a question about it (question kind own_learning). Local
    prompt only, like the rest of LearnerContext."""

    kcs: list[RecordKc] = []
    more_kcs: int = 0  # KCs left out to keep the prompt short (the strongest ones)
    misconceptions: list[str] = []  # the open misconceptions, as the student sees them
    quizzes: list[RecordQuiz] = []  # the latest attempts, newest first


class LearnerContext(BaseModel):
    """Full learner view for the LOCAL model only. Never sent to the cloud."""

    kc_states: dict[str, KcState] = {}
    focus_level: Level = "intermediate"
    misconceptions: list[MisconceptionRef] = []
    preferences: Preferences = Preferences()
    next_kc: KcRecommendation | None = None
    personalized: bool = True
    # V15: the student's own presentation request (scanned at save); below the instructor's rules
    answer_instruction: str = ""
    # Y18: only for a question about the student's own learning
    record: OwnRecord | None = None

    def to_cloud_labels(self) -> CloudLabels:
        return CloudLabels(
            level=self.focus_level,
            sequencing=self.preferences.sequencing,
            detail=self.preferences.detail,
        )


class Evidence(BaseModel):
    kc_id: str
    kind: Literal["strong", "weak", "diagnostic"]
    correct: bool | None = None  # strong / diagnostic
    signal: Literal["confusion", "misconception"] | None = None  # weak
    misconception_id: str | None = None
    item_id: str | None = None
    source: Literal["check", "understand", "onboarding", "quiz"]


class Understanding(BaseModel):
    kc_ids: list[str] = []
    question_type: Literal["definition", "how_why", "self_management", "check_my_answer", "other"] = "other"
    confusion: bool = False
    misconception_ids: list[str] = []


class CheckItemPublic(BaseModel):
    """A check question as sent to the student: deliberately has no answer key."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kc_id: str
    stem: str
    options: dict[str, str]


# ---------------------------------------------------------------------------- cloud
class CloudRequest(BaseModel):
    """The ONLY type the cloud client accepts (privacy invariants 2 and 3)."""

    model_config = ConfigDict(extra="forbid")

    sanitized_question: str
    topic: str
    passages: list[str] = []  # course material, not student data
    labels: CloudLabels
    language: str = "en"
    # the course's subject prompt (prompts/subjects/<name>.md, task Z16): a fixed name, never free text
    subject: str = Field("general", pattern=r"^[a-z_]{1,40}$")
    # the instructor's rules for the tutor (course, then module; Z26): instructor text, not student data
    guidelines: list[str] = Field([], max_length=2)


class DraftCloudPassage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: int = Field(ge=1, le=24)
    source: str = Field(max_length=300)
    text: str = Field(max_length=60_000)


class DraftCloudRequest(BaseModel):
    """V16: the ONLY thing an instructor draft may send to the cloud model: public course material the caller
    scanned, the instructor's own request and the course's accepted KC names, for one fixed draft kind. No
    learner data, no student question and no free field beyond these can be attached."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["project_ideas", "sample_proposal", "faq", "custom", "kcs", "check_items",
                  "misconceptions"]
    passages: list[DraftCloudPassage] = Field(min_length=1, max_length=24)
    request: str = Field("", max_length=1000)  # the instructor's request of a custom draft
    kc_names: list[str] = Field([], max_length=1000)  # the course's accepted KCs (tier 2)


# --------------------------------------------------------------------------- answer
class Source(BaseModel):
    title: str
    source: str
    kc_ids: list[str] = []


StoredTurn.model_rebuild()


class AskResponse(BaseModel):
    session_id: str
    answer: str
    sources: list[Source] = []
    model_used: str
    route_target: Target
    route_score: float | None = None
    check_item: CheckItemPublic | None = None
    kc_level: Level | None = None
    next_kc: KcRecommendation | None = None
    checks: list[CheckResult] = []
    warnings: list[str] = []
    timings_ms: dict[str, float] = {}
    routing_method: str | None = None
    routing_details: RouteScore | None = None
    routing_progress: list[RoutingProgress] = []


# ---------------------------------------------------------------- v4 course scope (course-structure.md)
CourseType = str  # a privacy profile name: app/privacy/profiles/<name>.yaml (task Z7)
VisibilityMode = Literal["A", "B"]


class CourseRef(BaseModel):
    """The course of a request: what pipeline steps may know about it (no member or identity data)."""

    model_config = ConfigDict(frozen=True)

    id: int
    code: str
    title: str
    course_type: CourseType = "general"


class EffectiveSettings(BaseModel):
    """Settings of one course for one request, after merging course, system and config values
    (course-structure.md section 6). Built once per request and never changed during it."""

    model_config = ConfigDict(frozen=True)

    course_id: int
    course_version: int = 0
    system_version: int = 0
    # values
    course_type: CourseType = "general"
    visibility_mode: VisibilityMode = "A"
    local_only: bool = False
    routing_preference: Literal["default", "prefer_local", "prefer_cloud"] = "default"
    routing_threshold: float = Field(0.6, ge=0, le=1)
    show_routing_progress: bool = True
    weak_evidence: bool = False
    level_basic_below: float = 0.40
    level_advanced_above: float = 0.70
    level_hysteresis: float = 0.05
    usage_questions_per_minute: int | None = None
    usage_questions_per_day: int | None = None
    usage_cloud_calls_per_day: int | None = None
    # components (switched live in every process, course-structure.md section 6.5)
    knowledge_model: str = "bkt"
    default_routing_method: Literal["lr", "svm"] = "lr"
    checkers: tuple[str, ...] = ("grounding", "medical_safety", "pii_leak", "profile_leak")
    local_endpoint_id: int | None = None
    cloud_endpoint_id: int | None = None


class PrivacyProfile(BaseModel):
    """What the privacy filter does for one course type (guide section 4.7)."""

    model_config = ConfigDict(frozen=True)

    name: CourseType
    recognizers: tuple[str, ...] = ()  # every custom recognizer of the profile (base layer + its own)
    health_detail_policy: Literal["local_only", "generalize"] = "local_only"
    checkers: tuple[str, ...] = ()  # extra checkers this profile turns on, e.g. medical_safety
    medical_disclaimer: bool = False
    prompt: str = "general"  # the subject prompt, app/prompts/subjects/<prompt>.md (task Z16)


class RequestContext(BaseModel):
    """The one object every pipeline step reads and writes."""

    request_id: str
    request: AskRequest
    learner: LearnerContext | None = None
    understanding: Understanding | None = None
    pii: PIIResult | None = None
    history: list[Turn] = []
    passages: list[Chunk] = []
    route: RouteScore | None = None
    target: Target | None = None
    cloud_request: CloudRequest | None = None
    generalized_question: str | None = None  # privacy.health_detail_policy=generalize: the checked rewrite
    llm: LLMResult | None = None
    answer: str | None = None
    check_item: CheckItemPublic | None = None
    checks: list[CheckResult] = []
    warnings: list[str] = []
    timings_ms: dict[str, float] = {}
    semantic_analysis: SemanticAnalysis | None = None
    retrieval_status: str = "unknown"
    routing_progress: list[RoutingProgress] = []
    show_routing_progress: bool = False
    # v4 course scope; set by the API layer (task Z1). None while the v1 API serves the request.
    course: CourseRef | None = None
    module_id: int | None = None
    settings: EffectiveSettings | None = None
    profile: PrivacyProfile | None = None
    # the instructor's rules for the tutor: the course's, then the module's (Z26); set by the API layer
    guidelines: list[str] = []
    _progress_sink: Any = PrivateAttr(default=None)
    _request_started: float = PrivateAttr(default_factory=perf_counter)

    @property
    def question_type(self) -> Literal["concept", "logistics", "own_learning"]:
        """Course logistics, the student's own learning (Y17) or concept (T5), set by the analyze_route step;
        concept until it ran."""
        return self.semantic_analysis.question_kind if self.semantic_analysis else "concept"

    def set_progress_sink(self, sink) -> None:
        self._progress_sink = sink

    # counts each actual cloud invocation (API v2 usage limits); None: not metered (API v1, unit tests)
    _cloud_meter: Any = PrivateAttr(default=None)

    def set_cloud_meter(self, meter) -> None:
        """`meter.reserve() -> bool` before a cloud call (False: the limit is reached), `meter.used(tokens)`
        after it."""
        self._cloud_meter = meter

    def reserve_cloud_call(self) -> bool:
        return self._cloud_meter is None or self._cloud_meter.reserve()

    def cloud_call_done(self, tokens: int) -> None:
        if self._cloud_meter is not None:
            self._cloud_meter.used(tokens)

    async def report(self, stage: str, status: str, detail: str = "", duration_ms: float | None = None):
        if not self.show_routing_progress:
            return
        event = RoutingProgress(
            stage=stage,
            status=status,
            detail=detail,
            duration_ms=duration_ms,
            elapsed_ms=round((perf_counter() - self._request_started) * 1000, 2),
        )
        self.routing_progress.append(event)
        if self._progress_sink is not None:
            await self._progress_sink(event)

    # placeholder -> original value. Private: never serialized, logged or shown in repr.
    _pii_mapping: dict[str, str] = PrivateAttr(default_factory=dict)

    @property
    def pii_mapping(self) -> dict[str, str]:
        return self._pii_mapping

    def set_pii_mapping(self, mapping: dict[str, str]) -> None:
        self._pii_mapping = dict(mapping)

    def clear_pii_mapping(self) -> None:
        self._pii_mapping = {}
