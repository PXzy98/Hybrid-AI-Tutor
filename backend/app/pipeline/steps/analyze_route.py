"""Semantic pre-screen; runs before RAG, with no answering-LLM judge."""

import asyncio
from time import perf_counter

from app.core.registry import steps
from app.core.schemas import RequestContext, RouteInput, SemanticAnalysis
from app.pipeline.base import BaseStep
from app.pipeline.settings_view import course_type, default_routing_method, router_of
from app.routing.follow_up import about_conversation, is_follow_up
from app.routing.question_type import own_learning


def earlier_questions(ctx: RequestContext) -> list[str]:
    """The last student questions of the conversation (sanitized, as stored)."""
    return [t.text for t in ctx.history[-4:] if t.role == "student"]


def follows_up(ctx: RequestContext) -> bool:
    """Y19/Y23: the current question needs the earlier turns to be understood."""
    sanitized = ctx.pii.sanitized_text if ctx.pii else ctx.request.question
    return is_follow_up(sanitized, earlier_questions(ctx))


def asks_about_conversation(ctx: RequestContext) -> bool:
    """Y19: "summarize what we discussed": needs the earlier answers, which only the local model sees."""
    sanitized = ctx.pii.sanitized_text if ctx.pii else ctx.request.question
    return bool(earlier_questions(ctx)) and about_conversation(sanitized)


def route_input(ctx: RequestContext) -> RouteInput:
    return RouteInput(
        sanitized_question=ctx.pii.sanitized_text if ctx.pii else ctx.request.question,
        topic=ctx.request.topic,
        pii=ctx.pii,
        passage_count=len(ctx.passages),
        passages=ctx.passages,
        method=ctx.request.routing_method,
        retrieval_status=ctx.retrieval_status,
        # Y23: the earlier questions help to read a follow-up ("explain it again"), but a self-contained
        # question is routed, retrieved and evidence-checked on its own words
        conversation_context="\n".join(earlier_questions(ctx)) if follows_up(ctx) else "",
        level=ctx.learner.focus_level if ctx.learner and ctx.learner.personalized else None,
        kc_ids=ctx.understanding.kc_ids if ctx.understanding else [],
        course_type=course_type(ctx),
    )


def asks_own_learning(ctx: RequestContext) -> bool:
    """Y17 on the sanitized question, and on the original one in this process: a redacted grade ("my quiz
    score was 60%" -> "<GRADE_1>") removes the words the rule needs. The original never leaves the step."""
    sanitized = ctx.pii.sanitized_text if ctx.pii else ctx.request.question
    return own_learning(sanitized) or own_learning(ctx.request.question)


def question_kind_of(router, ctx: RequestContext, vector) -> str:
    """The student's own learning (Y17, a rule), course logistics or concept (T5), from the current question
    alone; "concept" when the router has no question type head."""
    if asks_own_learning(ctx):
        return "own_learning"
    kind = getattr(router, "question_kind", None)
    if kind is None:
        return "concept"
    try:
        x = route_input(ctx)
        if x.conversation_context:  # `vector` also holds the earlier questions: embed this one by itself
            vector = router.embed(x.sanitized_question)
        return kind(vector, course_type=x.course_type)
    except Exception:  # noqa: BLE001 - a failing head must not stop the request
        return "concept"


@steps.register("analyze_route")
class AnalyzeRouteStep(BaseStep):
    name = "analyze_route"
    on_error = "stop"

    async def run(self, ctx):
        impl, router = router_of(ctx, self.services)
        if impl != "semantic":
            return ctx
        method = ctx.request.routing_method or default_routing_method(ctx, self.services)
        t0 = perf_counter()
        await ctx.report("embedding", "running", "Encoding the question locally.")
        try:
            vector = await asyncio.to_thread(router.embed, route_input(ctx).contextual_question)
            await ctx.report(
                "embedding", "completed", "Local semantic vector ready.", (perf_counter() - t0) * 1000
            )
        except Exception:
            ctx.semantic_analysis = SemanticAnalysis(
                method=method, reason="Semantic encoder unavailable or input too long."
            )
            await ctx.report(
                "embedding", "failed", "Encoder unavailable; selecting Cloud.", (perf_counter() - t0) * 1000
            )
            await ctx.report("classification", "skipped", "No usable semantic vector.")
            return ctx
        t0 = perf_counter()
        await ctx.report(
            "classification", "running", f"Applying {method.upper()} capability and evidence heads."
        )
        try:
            ctx.semantic_analysis = await asyncio.to_thread(router.classify, vector, method, course_type(ctx))
            a = ctx.semantic_analysis
            await ctx.report(
                "classification",
                "completed",
                f"Cloud need {a.cloud_probability:.1%}; evidence required: {a.requires_evidence}.",
                (perf_counter() - t0) * 1000,
            )
            a.question_kind = await asyncio.to_thread(question_kind_of, router, ctx, vector)
        except Exception:
            ctx.semantic_analysis = SemanticAnalysis(
                method=method, reason="Classifier weights unavailable or incompatible."
            )
            await ctx.report(
                "classification",
                "failed",
                "Classifier unavailable; selecting Cloud.",
                (perf_counter() - t0) * 1000,
            )
        return ctx
