"""Learner endpoints of a course (api-v2.md 3.5 and 3.6; course-structure.md 4; task S9).

Students: check answers, the course diagnostic, "What I know" in this course, the visibility choices
(acknowledge mode B, opt out, opt back in) and deleting their own data in the course.
Instructors: the class summary (aggregates, every mode), and in visibility mode B the individual overview
and the learning plan of a student who acknowledged it and did not opt out. Every individual view is
audited; a student who is not visible is answered exactly like one who does not exist (404).
"""
from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field, SerializerFunctionWrapHandler, model_serializer

from app.admin.summary import ClassSummary, class_summary
from app.api.v1.check import CheckResponse
from app.api.v1.learner_me import OpenMisconception
from app.api.v1.onboarding import (
    DiagnosticAnswer,
    KcBand,
    OnboardingResult,
    PreferenceAnswers,
    PreferenceQuestion,
)
from app.api.v2 import localize
from app.api.v2.ask import _scope
from app.api.v2.errors import ApiError, ErrorCode
from app.core.schemas import CheckItemPublic, KcState, Preferences
from app.instructor_ai.insights_source import MIN_GROUP as INSIGHTS_MIN_GROUP
from app.learner import course_views
from app.learner.checks import course_diagnostic_items, diagnostic_items, evidence_for, grade
from app.learner.facade import LearnerModel
from app.learner.instructor_view import InstructorProfileView, NotVisible, profile_for_instructor
from app.learner.preference import PreferenceSignal
from app.learner.statistics import course_statistics
from app.learner.visibility_policy import VisibilityDenied
from app.learner.weak_topics import WEAK_BELOW, weak_topics
from app.platform.access import CourseAccess, require_course_role
from app.platform.course_scope import CourseScope
from app.privacy.profiles import consent_text, privacy_profile

router = APIRouter(tags=["learner"])
CourseStudent = Annotated[CourseAccess, Depends(require_course_role("student"))]
CourseInstructor = Annotated[CourseAccess, Depends(require_course_role("instructor"))]
NOT_AVAILABLE = "This student's individual data is not available."


class CheckIn(BaseModel):
    item_id: str = Field(max_length=64)
    choice: Literal["A", "B", "C", "D"]


class OnboardingOut(BaseModel):
    module_id: int | None = None
    consent_text: str
    consent_given: bool | None  # None: never asked
    preference_questions: list[PreferenceQuestion]
    diagnostic: list[CheckItemPublic]  # empty when there are no published check items


class OnboardingIn(BaseModel):
    module_id: int | None = None
    consent: bool | None = None  # None: leave as it is
    preferences: PreferenceAnswers = PreferenceAnswers()
    answers: list[DiagnosticAnswer] = Field(default_factory=list, max_length=20)


class OnboardingModuleResult(BaseModel):
    module_id: int
    title: str
    kcs: list[KcBand]


class CourseOnboardingResult(OnboardingResult):
    modules: list[OnboardingModuleResult] | None = None


class ModuleProfile(BaseModel):
    module_id: int
    code: str
    title: str
    kcs: list[KcBand]
    misconceptions: list[OpenMisconception] = []


class VisibilityOut(BaseModel):
    """What the instructor can see of this student (course-structure.md 4.5)."""

    mode: Literal["A", "B"]  # A: aggregates only; B: individual overviews after the acknowledgement
    acknowledged: bool
    opted_out: bool
    visible_to_instructor: bool
    visible_since: datetime | None = None


class PlanOut(BaseModel):
    focus_kcs: list[str]
    goal: Literal["basic", "intermediate", "advanced"]
    notes: str
    updated_at: datetime


class CourseSummary(BaseModel):
    overall_band: str
    strongest: list[KcBand]
    weakest: list[KcBand]
    open_misconceptions: int
    assessed_kcs: int
    total_kcs: int


class CourseProfileOut(BaseModel):
    personalized: bool  # False without consent: nothing is stored, so there is nothing to show
    preferences: Preferences | None = None
    course_summary: CourseSummary | None = None
    modules: list[ModuleProfile] = []
    visibility: VisibilityOut
    plan: PlanOut | None = None  # the instructor's plan, when the student is visible

    @model_serializer(mode="wrap")
    def serialize(self, handler: SerializerFunctionWrapHandler):
        data = handler(self)
        if self.course_summary is None:
            data.pop("course_summary", None)
        return data


class VisibilityIn(BaseModel):
    action: Literal["acknowledge", "opt_out", "opt_in"]


class PlanIn(BaseModel):
    focus_kcs: list[str] = Field(min_length=1, max_length=8)
    goal: Literal["basic", "intermediate", "advanced"]
    notes: str = Field("", max_length=500)


def _services(request: Request):
    return request.app.state.services


def _module_code(scope: CourseScope, module_id: int) -> str:
    code = next((c for c, mid in scope.modules.items() if mid == module_id), None)
    if code is None:
        raise ApiError(404, ErrorCode.not_found, "module not found")
    return code


def _kc_bands(learner: LearnerModel, code: str, states: dict[str, KcState]) -> list[KcBand]:
    """A topic with no evidence yet is "not_assessed": its prior is not something the student showed."""
    return [KcBand(kc_id=k.id, name=k.name,
                   band=learner.band(states[k.id]) if states[k.id].n_obs > 0 else "not_assessed")
            for k in learner.content.kcs(code)]


_BAND_ORDER = {"basic": 0, "intermediate": 1, "advanced": 2, "mastered": 3}


def _strongest_weakest(ranked: list[KcBand]) -> tuple[list[KcBand], list[KcBand]]:
    """Up to three topics each, from the assessed ones ranked strongest first (m-10). A topic is only
    "strongest" when its band is above the lowest band shown, and only "weakest" when it is below the highest,
    so a small profile never lists the same band under both headings; with one band for all, neither list."""
    if not ranked:
        return [], []
    order = [_BAND_ORDER.get(kc.band, 0) for kc in ranked]
    low, high = min(order), max(order)
    pairs = list(zip(ranked, order, strict=True))
    strongest = [kc for kc, o in pairs if o > low][:3]
    weakest = [kc for kc, o in reversed(pairs) if o < high and kc not in strongest][:3]
    return strongest, weakest


def _visibility(state) -> VisibilityOut:
    visible = state.mode == "B" and not state.hidden_from_instructor and state.visible_since is not None
    return VisibilityOut(mode=state.mode, acknowledged=state.acknowledged_at is not None,
                         opted_out=state.hidden_from_instructor, visible_to_instructor=visible,
                         visible_since=state.visible_since if visible else None)


def _plan_out(plan) -> PlanOut | None:
    if plan is None:
        return None
    return PlanOut(focus_kcs=list(plan.focus_kcs), goal=plan.goal, notes=plan.notes,
                   updated_at=plan.created_at)


# ------------------------------------------------------------------------------------------- students
@router.post("/courses/{course_id}/check", response_model=CheckResponse, operation_id="learner_check")
def check(body: CheckIn, access: CourseStudent, request: Request):
    """Answer a check question of this course: graded by the key, applied as strong evidence."""
    scope = _scope(_services(request), access.course.id)
    content, learner, sid = scope.content, scope.learner, access.student_id
    item = content.item(body.item_id)
    if item is None or item not in content.items(item.kc):  # unknown, another course's, or not published
        raise ApiError(404, ErrorCode.not_found, "check question not found")
    graded = grade(item, body.choice)
    state = learner.observe(sid, evidence_for(item, graded, "strong", "check"))
    learner.check_answered(sid, item, graded)
    next_kc = learner.recommender.next_kc(sid, content.topic_of(item.kc)) if state else None
    return CheckResponse(correct=graded.correct, correct_choice=graded.correct_choice,
                         explanation=item.explanation, kc_id=item.kc,
                         kc_level=state.level if state else None,
                         kc_band=learner.band(state) if state else None, next_kc=next_kc)


@router.get("/courses/{course_id}/onboarding", response_model=OnboardingOut,
            operation_id="learner_onboarding_get")
def get_onboarding(access: CourseStudent, request: Request, module_id: int | None = None,
                   language: str = Query("en", max_length=8)):
    """The consent text and the preference questions come in `language` (the UI's language)."""
    services = _services(request)
    scope = _scope(services, access.course.id)
    items = (course_diagnostic_items(scope.content) if module_id is None
             else diagnostic_items(scope.content, _module_code(scope, module_id)))
    statistics_only = not services.settings.learner.instructor_individual_view
    profile = privacy_profile(access.course.course_type)
    english = consent_text(profile, statistics_only=statistics_only)
    return OnboardingOut(module_id=module_id,
                         consent_text=localize.consent_text(profile.name, english, language,
                                                            statistics_only=statistics_only),
                         consent_given=scope.learner.repo.consent(access.student_id),
                         preference_questions=localize.preference_questions(language),
                         diagnostic=[i.public() for i in items])


@router.post("/courses/{course_id}/onboarding", response_model=CourseOnboardingResult,
             response_model_exclude_none=True,
             operation_id="learner_onboarding_submit")
def post_onboarding(body: OnboardingIn, access: CourseStudent, request: Request):
    """Consent and preferences are global; the diagnostic answers count in this course only."""
    scope = _scope(_services(request), access.course.id)
    code = _module_code(scope, body.module_id) if body.module_id is not None else None
    learner, sid = scope.learner, access.student_id
    if body.consent is not None:
        learner.set_consent(sid, body.consent)
    if not learner.has_consent(sid):
        return CourseOnboardingResult(personalized=False)  # nothing else is stored without consent
    for dimension in ("sequencing", "detail"):
        value = getattr(body.preferences, dimension)
        if value:
            learner.update_preferences(sid, PreferenceSignal(dimension=dimension, value=value, explicit=True,
                                                             source="onboarding"))
    answers = [(a.item_id, a.choice) for a in body.answers]
    try:
        if code is None:
            return _submit_course_diagnostic(scope, sid, answers)
        assessed, skipped = learner.apply_diagnostic(sid, code, answers)
    except ValueError as exc:
        raise ApiError(422, ErrorCode.invalid, str(exc)) from None
    ctx = learner.context(sid, code)
    kcs = _kc_bands(learner, code, ctx.kc_states)
    return CourseOnboardingResult(personalized=True, assessed=assessed, skipped=skipped, kcs=kcs)


def _submit_course_diagnostic(scope: CourseScope, sid: str,
                              answers: list[tuple[str, str]]) -> CourseOnboardingResult:
    content, learner = scope.content, scope.learner
    grouped: dict[str, list[tuple[str, str]]] = {}
    for item_id, choice in answers:
        item = content.item(item_id)
        code = content.topic_of(item.kc) if item is not None else None
        if item is None or not item.active or code is None:
            raise ValueError("unknown or unapproved item for this course")
        grouped.setdefault(code, []).append((item_id, choice))

    assessed: dict[str, bool] = {}
    skipped: list[str] = []
    codes = [code for code in content.topics() if code in grouped]
    for code in codes:
        module_assessed, module_skipped = learner.apply_diagnostic(sid, code, grouped[code])
        assessed.update(module_assessed)
        skipped.extend(module_skipped)
    states = learner.knowledge.state(sid, [k.id for code in codes for k in content.kcs(code)])
    modules = [OnboardingModuleResult(module_id=scope.modules[code], title=content.topic(code).name,
                                      kcs=_kc_bands(learner, code, states)) for code in codes]
    return CourseOnboardingResult(personalized=True, assessed=assessed, skipped=skipped, modules=modules,
                                  kcs=[kc for module in modules for kc in module.kcs])


@router.get("/courses/{course_id}/me/profile", response_model=CourseProfileOut,
            operation_id="learner_profile")
def my_profile(access: CourseStudent, request: Request):
    """"What I know" in this course (bands, never probabilities), what the instructor can see, and the
    instructor's plan when there is one."""
    services = _services(request)
    scope = _scope(services, access.course.id)
    content, learner, sid = scope.content, scope.learner, access.student_id
    state = course_views.visibility_state(services.engine, access.course.id, sid)
    out = CourseProfileOut(personalized=learner.has_consent(sid), visibility=_visibility(state),
                           plan=_plan_out(course_views.shown_plan(services.engine, access.course.id, sid)))
    if not out.personalized:
        return out
    out.preferences = learner.preferences.get(sid)
    states = learner.knowledge.state(sid, [k.id for code in content.topics() for k in content.kcs(code)])
    for code in content.topics():
        kc_ids = [k.id for k in content.kcs(code)]
        out.modules.append(ModuleProfile(
            module_id=scope.modules[code], code=code, title=content.topic(code).name,
            kcs=_kc_bands(learner, code, states),
            misconceptions=[OpenMisconception.of(m) for m in learner.open_misconceptions(sid, kc_ids)]))
    assessed = [kc for module in out.modules for kc in module.kcs if states[kc.kc_id].n_obs > 0]
    ranked = sorted(assessed, key=lambda kc: (-states[kc.kc_id].p_mastery, kc.kc_id))
    strongest, weakest = _strongest_weakest(ranked)
    # the overall band counts assessed topics only: a prior is not something the student showed
    overall = learner.course_band([states[kc.kc_id] for kc in assessed])
    out.course_summary = CourseSummary(overall_band=overall,
                                       strongest=strongest, weakest=weakest,
                                       open_misconceptions=sum(len(m.misconceptions) for m in out.modules),
                                       assessed_kcs=len(assessed), total_kcs=len(states))
    return out


@router.post("/courses/{course_id}/me/visibility", response_model=VisibilityOut,
             operation_id="learner_visibility", responses={409: {"description": "not possible in this mode"}})
def my_visibility(body: VisibilityIn, access: CourseStudent, request: Request):
    """Acknowledge visibility mode B (from then on the instructor can see new data), opt out, or opt back in
    (a new start: earlier data stays hidden)."""
    try:
        state = course_views.change_student_visibility(
            _services(request).engine, access.course.id, access.student_id, body.action, access.account_id)
    except VisibilityDenied as exc:
        raise ApiError(409, ErrorCode.conflict, str(exc)) from None
    return _visibility(state)


@router.delete("/courses/{course_id}/me/learning-data", status_code=status.HTTP_204_NO_CONTENT,
               operation_id="learner_delete_course_data")
def delete_my_course_data(access: CourseStudent, request: Request):
    """Forget what the tutor learned about the caller in this course, with the conversations and the plan.
    Other courses, the preferences, the consent and the membership stay."""
    services = _services(request)
    scope = _scope(services, access.course.id)
    course_views.delete_own_course_data(services.engine, scope.learner, access.course.id, access.student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------------------- instructors
@router.get("/courses/{course_id}/class-summary", response_model=ClassSummary,
            operation_id="learner_class_summary")
def get_class_summary(module_id: int, access: CourseInstructor, request: Request):
    """Aggregates of one module over the course's consenting students; small groups are suppressed."""
    services = _services(request)
    scope = _scope(services, access.course.id)
    code = _module_code(scope, module_id)
    return class_summary(services.engine, scope.learner, scope.content, code,
                         services.settings.learner.class_summary_min_group,
                         members=course_views.course_student_ids(services.engine, access.course.id))


class WeekCountOut(BaseModel):
    week_start: date
    questions: int | None  # null: fewer than the minimum group asked that week
    students: int | None


class ModuleCountOut(BaseModel):
    module_id: int | None  # null: questions about the whole course
    title: str
    questions: int | None


class QuizStatOut(BaseModel):
    quiz_id: int
    title: str
    attempts: int | None  # null below the minimum group
    mean_score: float | None  # steps of 0.1; null below the minimum group


class CourseStatisticsOut(BaseModel):
    """Counts only (v5 V2); a count that some but fewer than `min_group` students contributed is null (0 is
    shown), `min_group` is at least 5, and a row that would give a hidden one by subtraction is hidden too."""
    min_group: int
    students_enrolled: int
    active_students: int | None
    active_students_7d: int | None
    questions_total: int | None
    questions_7d: int | None
    local_share: float | None
    weeks: list[WeekCountOut]
    modules: list[ModuleCountOut]
    quizzes: list[QuizStatOut]


@router.get("/courses/{course_id}/statistics", response_model=CourseStatisticsOut,
            operation_id="learner_course_statistics")
def get_course_statistics(access: CourseInstructor, request: Request):
    """How many students use the tutor, questions per week and per module, quiz averages (v5 V2)."""
    services = _services(request)
    min_group = services.settings.learner.class_summary_min_group
    stats = course_statistics(services.engine, access.course.id, min_group)
    return CourseStatisticsOut(**{k: v for k, v in asdict(stats).items() if k != "course_id"})


class WeakTopicOut(BaseModel):
    kc_code: str
    name: str
    module_id: int | None
    students: int
    correct_rate: float


class WeakTopicsOut(BaseModel):
    """KCs the class answers badly in quizzes (v5 V8): only with at least `min_group` students each."""
    min_group: int
    weak_below: float
    topics: list[WeakTopicOut]


@router.get("/courses/{course_id}/weak-topics", response_model=WeakTopicsOut,
            operation_id="learner_weak_topics")
def get_weak_topics(access: CourseInstructor, request: Request):
    """Topics the class finds hard, from quiz answers; counts and shares only, never a student."""
    services = _services(request)
    # the core's lower bound of 5, as for insights: the setting may raise it, never lower it
    min_group = max(INSIGHTS_MIN_GROUP, services.settings.learner.class_summary_min_group)
    found = weak_topics(services.engine, access.course.id, min_group)
    return WeakTopicsOut(min_group=min_group, weak_below=WEAK_BELOW, topics=[asdict(w) for w in found])


@router.get("/courses/{course_id}/students/{student_id}/overview", response_model=InstructorProfileView,
            operation_id="learner_student_overview")
def student_overview(student_id: str, access: CourseInstructor, request: Request):
    """One student's overview: only in mode B, after the student's acknowledgement, without an opt-out, and
    only data from after the acknowledgement. Each view is written to the audit log."""
    services = _services(request)
    scope = _scope(services, access.course.id)
    store = course_views.DbLearnerViewStore(services.engine, services.settings, scope.content)
    try:
        return profile_for_instructor(access, student_id, store=store)
    except NotVisible:
        raise ApiError(404, ErrorCode.not_found, NOT_AVAILABLE) from None


@router.get("/courses/{course_id}/students/{student_id}/plan", response_model=PlanOut,
            operation_id="learner_plan_get")
def get_plan(student_id: str, access: CourseInstructor, request: Request):
    plan = course_views.shown_plan(_services(request).engine, access.course.id, student_id,
                                   viewer_account_id=access.account_id)  # audited
    if plan is None:
        raise ApiError(404, ErrorCode.not_found, "no learning plan is available for this student")
    return _plan_out(plan)


@router.put("/courses/{course_id}/students/{student_id}/plan", response_model=PlanOut,
            operation_id="learner_plan_update")
def put_plan(student_id: str, body: PlanIn, access: CourseInstructor, request: Request):
    """Set the learning plan of a visible student: KCs of this course to focus on, a goal level, a note."""
    services = _services(request)
    scope = _scope(services, access.course.id)
    known = {k.id for code in scope.content.topics() for k in scope.content.kcs(code)}
    if not set(body.focus_kcs) <= known or len(set(body.focus_kcs)) != len(body.focus_kcs):
        raise ApiError(422, ErrorCode.invalid, "focus_kcs must be distinct KC codes of this course")
    try:
        plan = course_views.save_plan(services.engine, access.course.id, student_id,
                                      focus_kcs=body.focus_kcs, goal=body.goal, notes=body.notes,
                                      known_kcs=known, account_id=access.account_id)
    except (LookupError, VisibilityDenied):
        raise ApiError(404, ErrorCode.not_found, NOT_AVAILABLE) from None
    return _plan_out(plan)
