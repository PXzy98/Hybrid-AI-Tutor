import asyncio
import re
from time import perf_counter

from app.core.registry import steps
from app.core.schemas import RequestContext, RouteInput
from app.pipeline.base import BaseStep
from app.pipeline.settings_view import (
    course_type,
    health_detail_policy,
    local_only,
    router_of,
    routing_threshold,
)
from app.pipeline.steps.analyze_route import asks_about_conversation, asks_own_learning, route_input
from app.routing.course_info import with_course_info
from app.routing.evidence import assess_evidence, select_passages

UNVERIFIED_SOURCES_NOTE = "The course sources below were found by search but not checked for relevance."
# the relevance check ran but confirmed none of the passages (X2 keeps them): a different note, so the answer
# does not say "not checked" under a routing panel that says the material was checked (Q1-02)
UNCONFIRMED_SOURCES_NOTE = ("The course sources below were found by search, but the relevance check could "
                            "not confirm that they answer this question.")

OWN_LEARNING_REASON = "Local: the question is about the student's own learning record."
CONVERSATION_REASON = "Local: the question is about this conversation, which only the local model sees."


def keep_local(ctx: RequestContext, reason: str) -> None:
    ctx.target = "local"
    if ctx.route is not None:
        ctx.route = ctx.route.model_copy(update={"target": "local", "reasons": [*ctx.route.reasons, reason]})


def sources_note(passages, evidence_ran: bool, checked: bool) -> str | None:
    """The note under an answer whose course passages were not confirmed relevant, or None.

    Not checked (evidence skipped or failed): UNVERIFIED_SOURCES_NOTE. Checked, but the passages are the
    retriever's fallback because the relevance model accepted none: UNCONFIRMED_SOURCES_NOTE."""
    if not passages or not evidence_ran:
        return None
    if not checked:
        return UNVERIFIED_SOURCES_NOTE
    if any(c.metadata.get("evidence_check") == "unverified" for c in passages):
        return UNCONFIRMED_SOURCES_NOTE
    return None


CITATION = re.compile(r"\[(\d{1,3})\]")


def settle_unconfirmed_sources(ctx: RequestContext, keep_for: str | None = None) -> None:
    """After the answer is written (m-4, m-5): when every passage is the retriever's unconfirmed fallback, the
    answer's own citations decide what the student sees. An answer that cites none of them (typically "the
    material does not cover this") gets neither the sources nor UNCONFIRMED_SOURCES_NOTE: they would be listed
    under an answer that does not use them. An answer that cites them keeps every source (its [n] numbers stay
    valid) without the note, since the answer itself is built on them. Passages that are relevant, web
    passages or a mix are left alone, so no citation number moves. `keep_for`: a warning under which the
    sources stay as they are (the safe replacement answer points to them)."""
    if UNCONFIRMED_SOURCES_NOTE not in ctx.warnings or not ctx.answer:
        return
    if keep_for and keep_for in ctx.warnings:
        return
    if not ctx.passages or any(c.metadata.get("evidence_check") != "unverified" or c.metadata.get("web")
                               for c in ctx.passages):
        return
    cited = {int(n) for n in CITATION.findall(ctx.answer)}
    if not cited & set(range(1, len(ctx.passages) + 1)):
        ctx.passages = []
    ctx.warnings = [w for w in ctx.warnings if w != UNCONFIRMED_SOURCES_NOTE]


@steps.register("route")
class RouteStep(BaseStep):
    """Calls the configured router (Tongkai's black box) and compares the score with the threshold."""

    name = "route"
    on_error = "skip"  # target stays "local"

    async def run(self, ctx: RequestContext) -> RequestContext:
        ctx = await self._decide(ctx)
        if local_only(ctx) and ctx.target == "cloud":  # course setting: never the cloud model
            ctx.target = "local"
        if ctx.target == "cloud" and asks_own_learning(ctx):
            # Y17: the answer is in the student's learning record, which only the local model may see; the
            # same rule for every router and course type, before the cloud gate of the generate step
            keep_local(ctx, OWN_LEARNING_REASON)
        elif ctx.target == "cloud" and asks_about_conversation(ctx):
            # Y19: "summarize what we discussed" needs the earlier answers, which never go to the cloud
            keep_local(ctx, CONVERSATION_REASON)
        return ctx

    async def _decide(self, ctx: RequestContext) -> RequestContext:
        impl, router = router_of(ctx, self.services)
        if impl == "semantic":
            return await self._semantic(ctx, router)
        ctx.target = "local"  # safe default if anything below fails
        if ctx.pii is None:
            raise RuntimeError("route needs the privacy filter result")
        cfg = self.services.settings.routing
        threshold = routing_threshold(ctx, self.services)
        learner = ctx.learner if ctx.learner and ctx.learner.personalized else None
        x = RouteInput(
            sanitized_question=ctx.pii.sanitized_text,
            topic=ctx.request.topic,
            pii=ctx.pii,
            passage_count=len(ctx.passages),
            level=learner.focus_level if learner else None,
            kc_ids=ctx.understanding.kc_ids if ctx.understanding else [],
            course_type=course_type(ctx),
        )
        score = await asyncio.to_thread(router.route_score, x)
        if score.score >= threshold:
            generalize = health_detail_policy(ctx, self.services) == "generalize"
            if cfg.force_local_if_not_cloud_safe and not ctx.pii.cloud_safe and not generalize:
                score = score.model_copy(update={"reasons": [*score.reasons, "forced local: not cloud_safe"]})
            else:
                ctx.target = "cloud"
        ctx.route = score
        return ctx

    async def _semantic(self, ctx, router):
        # No pii/cloud_safe condition here: the privacy rules (personal health, leak guard) apply at the cloud
        # gate in the generate step, for every router.
        ctx.target = "cloud"  # failures must never silently admit a question to Local
        x = route_input(ctx)
        analysis = ctx.semantic_analysis or await asyncio.to_thread(router.analyze, x)
        # course-agnostic routing: the course's own facts as evidence, and (when semantic.COURSE_SUPPORT is
        # on) its material as training support
        ctx.passages = with_course_info(ctx.passages, ctx.course, x.sanitized_question)
        x = route_input(ctx)
        analysis = await asyncio.to_thread(router.with_course_support, analysis, x)
        threshold = routing_threshold(ctx, self.services)
        if router.wants_evidence(analysis, threshold):
            t0 = perf_counter()
            await ctx.report("evidence", "running", "Checking relevance and question support.")
            evidence = await asyncio.to_thread(assess_evidence, x, analysis, router.cfg)
            await ctx.report(
                "evidence", "completed", f"{evidence.status}: {evidence.reason}", (perf_counter() - t0) * 1000
            )
        else:
            evidence = None
            await ctx.report("evidence", "skipped", "Capability/uncertainty gate did not pass.")
        t0 = perf_counter()
        await ctx.report("decision", "running", "Applying independent capability and evidence conditions.")
        score = router.decide(x, analysis, threshold, evidence)
        ctx.route = score
        ctx.target = score.target
        # Preserve original indices in diagnostics. Which passages the answer may use is decided separately
        # from the routing decision: relevant ones if the evidence models ran, otherwise unverified ones.
        ctx.passages = select_passages(x, score.evidence, self.services.settings.routing,
                                       logistics=ctx.question_type == "logistics",
                                       fresh=analysis.requires_fresh_evidence,
                                       course=score.target == "local" and router.course_question(x, analysis))
        note = sources_note(ctx.passages, evidence is not None, score.evidence.checked)
        if note:
            ctx.warnings.append(note)
        await ctx.report(
            "decision",
            "completed",
            f"{ctx.target.upper()} selected using {score.method.upper()}.",
            (perf_counter() - t0) * 1000,
        )
        return ctx
