"""X8: tier 1 drafts may write new worked examples and exercises on the material's concepts; facts (dates,
grading, requirements, citations, numbers the material does not state) still come from the material only.
The same rule for the local and the cloud model; tier 2 structure drafts keep their strict rule."""
import pytest

from app.core.schemas import DraftCloudRequest
from app.instructor_ai import structure_drafts as tier2
from app.instructor_ai.draft_cloud import render_draft
from app.instructor_ai.drafts import tier1_messages

MATERIAL = [{"number": 1, "source": "lecture3.md",
             "text": "Thevenin's theorem: V_th and R_th replace a network."}]
REQUEST = "A worked example on Thevenin equivalents with numbers"


def _system(messages: list[dict[str, str]]) -> str:
    return next(m["content"] for m in messages if m["role"] == "system")


@pytest.mark.parametrize("output", ["markdown", "json"])
@pytest.mark.parametrize("kind", ["custom", "faq", "project_ideas", "sample_proposal"])
def test_a_tier1_draft_may_write_examples_but_never_invent_facts(kind, output):
    system = _system(tier1_messages(kind, MATERIAL, REQUEST, output))
    assert "worked examples, practice questions with solutions" in system
    assert "never invent dates, deadlines, grading weights or rubrics" in system
    assert "placeholder in square brackets" in system
    assert "Use only the supplied material" not in system


def test_a_custom_request_is_no_longer_limited_to_the_passages_but_facts_are():
    user = tier1_messages("custom", MATERIAL, REQUEST, "markdown")[1]["content"]
    assert "from the passages only" not in user
    assert "say so in the draft instead of inventing it" in user


def test_the_cloud_model_gets_the_same_rule():
    req = DraftCloudRequest(kind="custom", passages=[{"number": 1, "source": "lecture3.md",
                                                      "text": MATERIAL[0]["text"]}], request=REQUEST)
    messages, _schema, _limit = render_draft(req)
    assert _system(messages) == _system(tier1_messages("custom", MATERIAL, REQUEST, "json"))


def test_structure_drafts_keep_the_strict_rule():
    system = _system(tier2.structure_messages("kcs", MATERIAL, []))
    assert "worked examples" not in system and "Do not invent unsupported facts" in system


async def test_a_local_tier1_draft_has_room_for_a_worked_example():
    """The local answer limit (2048) cut most worked examples before their last solution."""
    from app.instructor_ai.drafts import TIER1_MAX_TOKENS, generate_tier1_draft
    from tests.test_instructor_drafts_core import StubGateway, _chunk

    seen = {}

    class Gateway(StubGateway):
        async def complete(self, role, messages, **kw):
            seen.update(kw)
            return await super().complete(role, messages, **kw)

    await generate_tier1_draft(course_id=101, kind="custom", passages=[_chunk()], gateway=Gateway(),
                               settings=None, request=REQUEST)
    assert seen["max_tokens"] == TIER1_MAX_TOKENS == 4096


@pytest.mark.parametrize("kind", ["custom", "faq"])
async def test_only_a_custom_draft_may_cite_no_passage(kind):
    """A custom draft may only say that the material does not give what was asked (a due date)."""
    from app.instructor_ai.drafts import DraftError, generate_tier1_draft
    from tests.test_instructor_drafts_core import StubGateway, _chunk

    gateway = StubGateway({"title": "Announcement", "body": "The due date is not in the material: [date].",
                           "citations": []})
    call = generate_tier1_draft(course_id=101, kind=kind, passages=[_chunk()], gateway=gateway,
                                settings=None, request=REQUEST)
    if kind == "custom":
        assert (await call).cited_sources == []
    else:
        with pytest.raises(DraftError):
            await call


def test_an_empty_citations_line_parses_as_no_citation():
    from app.instructor_ai.drafts import parse_markdown_draft

    draft = parse_markdown_draft("# Announcement\n\nThe due date is not in the material: [date].\n\n"
                                 "Citations:")
    assert draft["citations"] == [] and "[date]" in draft["body"]
    assert parse_markdown_draft("# T\n\nBody.\n\n**Citations:** 1, 3.")["citations"] == [1, 3]
