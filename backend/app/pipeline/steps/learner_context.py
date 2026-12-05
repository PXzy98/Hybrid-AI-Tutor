from app.core.registry import steps
from app.core.schemas import LearnerContext, RequestContext
from app.learner.own_record import NO_CONSENT_NOTE, build_record
from app.pipeline.base import BaseStep
from app.routing.question_type import own_learning


@steps.register("learner_context")
class LearnerContextStep(BaseStep):
    """Step 2: load the learner's knowledge state and preferences into ctx.learner.

    On error the step is skipped and the answer is simply unpersonalized (design §2: degrade, don't fail).
    KC IDs come from the understand step once it exists (Step 11); until then the topic level is used.
    A question about the student's own learning (Y17) also gets the learning record (Y18), or, without
    consent, a note that the answer cannot use it.
    """

    name = "learner_context"
    on_error = "skip"

    async def run(self, ctx: RequestContext) -> RequestContext:
        if not self.services.settings.learner.personalize:  # E3 "off" condition
            ctx.learner = LearnerContext(personalized=False)
            return ctx
        kc_ids = ctx.understanding.kc_ids if ctx.understanding else None
        learner = self.services.learner
        sid = ctx.request.student_id
        ctx.learner = learner.context(sid, ctx.request.topic, kc_ids)
        if own_learning(ctx.pii.sanitized_text if ctx.pii else ctx.request.question):
            record = build_record(learner, self.services.content, sid, ctx.request.topic,
                                  engine=getattr(self.services, "engine", None),
                                  course_id=ctx.course.id if ctx.course else None)
            if record is None:
                if NO_CONSENT_NOTE not in ctx.warnings:
                    ctx.warnings.append(NO_CONSENT_NOTE)
            else:
                ctx.learner.record = record
        return ctx
