"""Y17: questions about the student's own learning stay local, for every router and course type."""
import pytest

from app.core.schemas import AskRequest, PIIResult, RequestContext, Turn
from app.core.services import build_services
from app.pipeline.steps.route import OWN_LEARNING_REASON, RouteStep
from app.routing.question_type import own_learning
from tests.test_question_type import KindRouter, make_ctx, run_route_step

OWN = [
    "make a study plan based on my learning profile for lecture 3",
    "Make me a one-week plan for week 2 that focuses on what I'm weakest at.",
    "Based on my progress so far, what should I review before the final?",
    "I have an hour tonight. What should I go over from lecture 5, given what I already know?",
    "Design a review session for me on Fourier series that starts from my current level.",
    "Which knowledge components am I weakest in?",
    "How well do I understand recursion right now?",
    "What misconceptions do I still have about lecture 4?",
    "What is my mastery level in this course?",
    "Did I pass the practice quiz? Which questions did I get wrong?",
    "Give me three practice problems on op-amps at my level.",
    "Explain pointers in a way that matches how much I already know.",
    "Quiz me on week 3, but skip the parts I already know well.",
    "What did I ask you last time?",
    "Based on the questions I asked here, what topic should I study next?",
    "How am I doing compared to the rest of the class?",
    "What was my quiz score?",
]
COURSE = [
    "Create a lesson plan for lecture 2.",
    "Give me three practice questions on binary search.",
    "What topics should a student review before the final exam?",
    "I keep mixing up potency and efficacy. Explain the difference simply, I'm a beginner.",
    "Why does my circuit oscillate when I add the capacitor?",
    "Is my code for the linked list correct?",
    "My level shifter output is stuck at 3.3 V, why?",
    "How is my grade weighted between quizzes and the final?",
    "How many labs can I miss before my grade drops?",
    "What does my project need for the proposal?",
    "Summarize what we discussed in this conversation as three bullet points.",
    "I still don't get it. Can you explain it again more simply?",
]


@pytest.mark.parametrize("question", OWN)
def test_questions_about_the_own_learning_record(question):
    assert own_learning(question)


@pytest.mark.parametrize("question", COURSE)
def test_course_questions_with_my_or_me_are_not_caught(question):
    assert not own_learning(question)


async def test_the_question_type_is_own_learning_before_any_head(use_config):
    router = KindRouter("logistics")
    ctx = await run_route_step(use_config, router, make_ctx("Which topics am I weakest in?"))
    assert ctx.question_type == "own_learning"
    ctx = await run_route_step(use_config, router, make_ctx("Did I pass the quiz?", history=[
        Turn(role="student", text="what is a capacitor?")]))
    assert ctx.question_type == "own_learning"


def route_ctx(question: str) -> RequestContext:
    ctx = RequestContext(request_id="r", request=AskRequest(student_id="s", topic="t", question=question))
    ctx.pii = PIIResult(sanitized_text=question)
    return ctx


async def test_an_own_learning_question_routed_to_the_cloud_goes_local(use_config):
    services = build_services(use_config({"routing": {"stub_score": 0.9}}))
    ctx = await RouteStep(services).run(route_ctx("Make me a study plan for lecture 2 based on my progress."))
    assert ctx.target == "local"
    assert ctx.route.target == "local" and OWN_LEARNING_REASON in ctx.route.reasons
    ctx = await RouteStep(services).run(route_ctx("Create a lesson plan for lecture 2."))
    assert ctx.target == "cloud"  # the same request without "me" and "my" keeps its route


async def test_the_rule_reads_the_sanitized_question(use_config):
    """The rule sees what the privacy filter left: a placeholder does not hide "my progress"."""
    services = build_services(use_config({"routing": {"stub_score": 0.9}}))
    ctx = route_ctx("I'm Maya Chen, how is my progress?")
    ctx.pii = PIIResult(sanitized_text="I'm <PERSON_1>, how is my progress?")
    assert (await RouteStep(services).run(ctx)).target == "local"


async def test_a_redacted_grade_still_counts_as_own_learning(use_config):
    """The grade filter removes the words the rule needs ("my quiz score was 60%" -> "<GRADE_1>"): the rule
    also reads the original question, in this process only."""
    services = build_services(use_config({"routing": {"stub_score": 0.9}}))
    ctx = route_ctx("My quiz score was 60%, how should I improve?")
    ctx.pii = PIIResult(sanitized_text="<GRADE_1>, how should I improve?")
    ctx = await RouteStep(services).run(ctx)
    assert ctx.target == "local" and OWN_LEARNING_REASON in ctx.route.reasons
    ctx = route_ctx("My quiz score was 60%, how should I improve?")
    ctx.pii = PIIResult(sanitized_text="<GRADE_1>, how should I improve?")
    ctx = await run_route_step(use_config, KindRouter("concept"), ctx)
    assert ctx.question_type == "own_learning"
