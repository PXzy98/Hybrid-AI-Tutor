import logging

from app.core.registry import steps
from app.core.schemas import CloudRequest, LLMResult, RequestContext
from app.llm.base import LLMError
from app.llm.cloud_guard import build_cloud_request
from app.pipeline.base import BaseStep
from app.pipeline.settings_view import health_detail_policy, local_only
from app.pipeline.steps.analyze_route import follows_up
from app.pipeline.steps.understand import local_helper
from app.privacy.analyzer import PIIAnalyzer
from app.privacy.generalize import generalize
from app.privacy.llm_check import reveals_personal_health
from app.privacy.policy import may_reveal_health
from app.prompts import render_local
from app.verify.leaks import CloudLeakGuard

log = logging.getLogger("app.pipeline")

CLOUD_FALLBACK_WARNING = "The cloud model was unavailable, so the local model answered."
CLOUD_MISSING_WARNING = "No cloud model is connected, so the local model answered this question."
PRIVACY_BLOCK_WARNING = "A privacy check kept this question on the local model."
LOCAL_ONLY_WARNING = "This course uses the local model only."
CLOUD_LIMIT_NOTE = "Today's limit of cloud answers is reached: this answer comes from the local model."
GENERALIZED_NOTE = ("For privacy, the cloud model received a general version of your question, without your "
                    "personal health details.")
ANSWER_CUT_OFF_NOTE = "This answer reached the length limit and stops early; ask a follow-up for the rest."
LOCAL_CAPABILITY_NOTE = ("This question may be beyond what the local model does well; "
                         "please check the answer against the sources below.")
CLOUD_NO_HISTORY_NOTE = ("The cloud model answered this follow-up without seeing the earlier turns of this "
                         "conversation. If the answer misses what you meant, repeat the details in your "
                         "question.")


def mark_cut_off(ctx: RequestContext, cut_off: bool) -> None:
    """The note that the answer stops at the length limit, for the answer actually returned: the verify step
    calls it again after a regenerated answer or the safe replacement."""
    if ANSWER_CUT_OFF_NOTE in ctx.warnings:
        ctx.warnings.remove(ANSWER_CUT_OFF_NOTE)
    if cut_off:
        ctx.warnings.append(ANSWER_CUT_OFF_NOTE)  # say so instead of ending mid-sentence or mid-table


@steps.register("generate")
class GenerateStep(BaseStep):
    """Local route: full context to the local model. Cloud route: only a CloudRequest, built by the guard.

    Before anything is sent, the leak guard re-checks the CloudRequest (PII, student_id, item IDs,
    misconception text); a finding blocks the request and the local model answers instead. If the cloud
    model is not configured or fails, the local model answers too (llm.cloud.fallback_to_local).
    """

    name = "generate"
    on_error = "stop"

    def __init__(self, services) -> None:
        super().__init__(services)
        self.leaks = CloudLeakGuard(PIIAnalyzer(services.settings.privacy), lambda: services.content)

    async def run(self, ctx: RequestContext) -> RequestContext:
        result = await self.produce(ctx)
        ctx.llm = result
        ctx.answer = result.text
        mark_cut_off(ctx, result.cut_off)
        if ctx.generalized_question and result.backend == "cloud" and GENERALIZED_NOTE not in ctx.warnings:
            ctx.warnings.append(GENERALIZED_NOTE)  # tell the student what the cloud actually saw
        if result.backend == "cloud" and CLOUD_NO_HISTORY_NOTE not in ctx.warnings and follows_up(ctx):
            # Y19 (c): the cloud gets no earlier turns (CloudRequest has no history), so say so
            ctx.warnings.append(CLOUD_NO_HISTORY_NOTE)
        return ctx

    async def produce(self, ctx: RequestContext, *, safety_retry: bool = False) -> LLMResult:
        """One answer on the chosen route. Also used by `verify` to regenerate after a safety failure."""
        if ctx.target == "cloud" and local_only(ctx):  # the hard boundary: never call the cloud model
            ctx.target = "local"
            if LOCAL_ONLY_WARNING not in ctx.warnings:
                ctx.warnings.append(LOCAL_ONLY_WARNING)
        if ctx.target == "cloud":
            return await self._cloud(ctx, safety_retry)
        return await self._local(ctx, safety_retry)

    async def _local(self, ctx: RequestContext, safety_retry: bool = False) -> LLMResult:
        """Original text: only a trusted local connection may receive it (the gateway enforces it)."""
        messages = render_local(ctx, safety_retry=safety_retry)
        if self.services.gateway is None or ctx.settings is None:  # contexts built by unit tests
            return await self.services.local_llm.complete(messages)
        return await self.services.gateway.complete("local", messages, settings=ctx.settings,
                                                    trust_required="trusted_local")

    async def _cloud(self, ctx: RequestContext, safety_retry: bool) -> LLMResult:
        """The cloud gate. The same privacy rules apply whichever router chose the cloud route:

        1. a personal health detail (not cloud_safe): `local_only` answers locally; `generalize` sends only a
           checked hypothetical rewrite of the question, or answers locally if the rewrite fails its checks;
        2. the leak guard re-checks the CloudRequest; a finding blocks it;
        3. a missing or failing cloud model falls back to the local model (llm.cloud.fallback_to_local).
        Every fallback tells the student why, and that the router expected the cloud model to do better.
        """
        req = await self._cloud_request(ctx)
        if req is None:
            return await self._fallback(ctx, safety_retry, PRIVACY_BLOCK_WARNING)
        found = self.leaks.problems(req, ctx)
        if found:  # never send; kinds only in the log, never the text
            log.error("cloud request blocked by the leak guard (%s), request=%s",
                      ", ".join(found), ctx.request_id)
            return await self._fallback(ctx, safety_retry, PRIVACY_BLOCK_WARNING)
        gateway = self.services.gateway
        cloud = gateway.cloud_client(ctx.settings) if gateway is not None else self.services.cloud_llm
        if not cloud.available:
            if not self.services.settings.llm.cloud.fallback_to_local:
                raise LLMError("cloud route chosen but no cloud model is configured")
            return await self._fallback(ctx, safety_retry, CLOUD_MISSING_WARNING)
        if not ctx.reserve_cloud_call():  # every invocation counts, safety retries included
            return await self._fallback(ctx, safety_retry, CLOUD_LIMIT_NOTE)
        ctx.cloud_request = req  # what was actually sent: audited by the leak checkers and E4
        try:
            result = await cloud.complete(req, safety_retry=safety_retry)
            ctx.cloud_call_done((result.prompt_tokens or 0) + (result.completion_tokens or 0))
            return result
        except LLMError as e:
            # LLMError messages never hold prompt text (llm/base.py): the reason is safe to log
            log.warning("cloud model failed (%s: %s), request=%s", type(e).__name__, str(e)[:160],
                        ctx.request_id)
            if not self.services.settings.llm.cloud.fallback_to_local:
                raise
            return await self._fallback(ctx, safety_retry, CLOUD_FALLBACK_WARNING)

    async def _cloud_request(self, ctx: RequestContext) -> CloudRequest | None:
        """The CloudRequest to send, or None if the question must stay local (personal health detail)."""
        req = build_cloud_request(ctx)
        if ctx.pii.cloud_safe and await self._llm_flags_health(ctx):
            ctx.pii = ctx.pii.model_copy(update={"cloud_safe": False})
        if ctx.pii.cloud_safe:
            return req
        if health_detail_policy(ctx, self.services) != "generalize":
            return None
        rewrite = ctx.generalized_question  # a safety retry reuses the rewrite of the first attempt
        if rewrite is None:
            names, usernames = self.services.accounts.identity_terms(ctx.request.student_id)
            local_only = set(self.services.settings.privacy.local_only_types)
            known = [e.text for e in ctx.pii.entities if e.type not in local_only]
            llm = local_helper(self.services, ctx, self.services.local_llm)
            rewrite = await generalize(ctx.request.question, llm, self.leaks.analyzer, names, usernames,
                                       known)
        if rewrite is None:
            return None
        ctx.generalized_question = rewrite
        return req.model_copy(update={"sanitized_question": rewrite})

    async def _llm_flags_health(self, ctx: RequestContext) -> bool:
        return await llm_flags_health(ctx, self.services)

    async def _fallback(self, ctx: RequestContext, safety_retry: bool, reason: str) -> LLMResult:
        log.info("routed to cloud, answered locally (%s), request=%s", reason, ctx.request_id)
        for w in (reason, LOCAL_CAPABILITY_NOTE):
            if w not in ctx.warnings:
                ctx.warnings.append(w)
        result = await self._local(ctx, safety_retry)
        return result.model_copy(update={"fell_back": True})


async def llm_flags_health(ctx: RequestContext, services) -> bool:
    """privacy.llm_check: the local model double-checks a cloud-bound question that may reveal health
    (`may_reveal_health`: a health topic, or a first-person wording the rules may not know; task Z22d).

    Here rather than in the privacy filter, so only questions really going to the cloud pay the latency; once
    per request (a safety retry and the generate step after web search reuse the answer). Also run by the
    web_search step before anything is sent to a search service (task T13).
    """
    if (not services.settings.privacy.llm_check or ctx.pii.llm_checked
            or not may_reveal_health(ctx.request.question)):
        return False
    ctx.pii = ctx.pii.model_copy(update={"llm_checked": True})
    flagged = await reveals_personal_health(local_helper(services, ctx, services.understand_llm),
                                            ctx.pii.sanitized_text)
    if flagged:
        log.info("local model check kept a question off the cloud, request=%s", ctx.request_id)
    return flagged
