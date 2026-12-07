"""Y19 (option c, chosen by Z) and Y23: follow-ups in a conversation. A self-contained question is routed on
its own words; a cloud answer to a follow-up says that the cloud model did not see the earlier turns;
questions about the conversation itself stay local. Fictional data; the models are fakes."""
import numpy as np
import pytest

from app.core.schemas import AskRequest, PIIResult, RequestContext, SemanticAnalysis, Turn
from app.llm.cloud_guard import CloudClient
from app.llm.fake import FakeLLMClient
from app.pipeline.steps.analyze_route import route_input
from app.pipeline.steps.generate import CLOUD_NO_HISTORY_NOTE
from app.pipeline.steps.route import CONVERSATION_REASON
from app.routing.follow_up import about_conversation, is_follow_up
from app.routing.semantic import SemanticRouter
from tests.test_ask_v2 import World, _login

EARLIER = ["What is a Thevenin equivalent circuit?"]

# ------------------------------------------------------------------ the rule


@pytest.mark.parametrize("question", [
    "Explain it again more simply.", "Why is that?", "Can you give me a practice problem on this?",
    "Why?", "And then?", "Can you elaborate on that?", "Please clarify that.",
    "Now give me a question to check if I understood what you just explained.",
    "Explain the Thevenin equivalent again with an example.", "Can you summarize what we discussed?",
    "How does this relate to superposition?",  # acceptance M-6: relating words are not content
    "Based on the questions I asked here, what topic should I study next?",
])
def test_follow_ups(question):
    assert is_follow_up(question, EARLIER)


@pytest.mark.parametrize("question", [
    "What is a Norton equivalent?",  # no pointer back
    "How does this relate to superposition, Norton sources and mesh analysis?",  # too much new content
    "Is that the same as the maximum power transfer theorem?",
    "What is hashing?",
    "What is AI?", "What is AC?", "What is C?",  # short technical terms are content (review of #226)
])
def test_self_contained_questions(question):
    assert not is_follow_up(question, EARLIER)


SEARCH = ["What is the difference between binary search and linear search?"]


@pytest.mark.parametrize("question", [
    "Can you explain that more simply, with a small example?", "Can you give a real-world example of that?",
    "Explain it with an analogy.", "Why is that faster?", "Can you show that in code?",
    "What is its time complexity?", "Can you explain it in Python?", "Is that always true?",
    "Why is it faster?", "Is it always true?",
])
def test_a_pronoun_follow_up_may_add_a_few_words(question):
    """Acceptance M-6: a follow-up that points back with a pronoun may add up to two words of its own."""
    assert is_follow_up(question, SEARCH)


@pytest.mark.parametrize("question", [
    "What is that formula for Norton current sources?",  # a determiner, not a pointer back
    "Can you compare it with merge sort, quicksort and heapsort?",  # more than two new words
])
def test_new_content_after_a_pointer_stays_self_contained(question):
    assert not is_follow_up(question, SEARCH)


@pytest.mark.parametrize("question", [
    "What is a list?", "What is code?", "What is a table?",  # presentation words are content on their own
    "What is this theorem?", "Explain that algorithm.",  # a demonstrative before a new noun is a determiner
    "Why is it dark at night?", "Is it true that current flows?",  # "it" that stands for nothing
])
def test_review_of_249_these_stay_self_contained(question):
    assert not is_follow_up(question, ["What is binary search?"])


def test_the_first_question_is_never_a_follow_up():
    assert not is_follow_up("Explain it again more simply.", [])
    assert about_conversation("Summarize what we discussed so far.")
    assert not about_conversation("What did the lecture discuss about filters?")


# ------------------------------------------------------------------ Y23: context only for follow-ups


def _ctx(question, earlier=EARLIER):
    request = AskRequest(student_id="s1", topic="general", question=question)
    ctx = RequestContext(request_id="r1", request=request)
    ctx.pii = PIIResult(sanitized_text=question)
    ctx.history = [Turn(role="student", text=q) for q in earlier]
    return ctx


def test_a_self_contained_question_is_routed_on_its_own_words():
    alone = route_input(_ctx("What is a Norton equivalent?", earlier=[]))
    fourth = route_input(_ctx("What is a Norton equivalent?", earlier=EARLIER * 3))
    assert fourth.conversation_context == "" and fourth.contextual_question == alone.contextual_question


def test_a_follow_up_keeps_the_earlier_questions():
    x = route_input(_ctx("Explain it again more simply."))
    assert x.conversation_context == EARLIER[0] and EARLIER[0] in x.contextual_question
    assert route_input(_ctx("Can you elaborate on that?")).conversation_context == EARLIER[0]
    assert route_input(_ctx("What is AI?")).conversation_context == ""


# ------------------------------------------------------------------ the conversation, end to end


@pytest.fixture
def cloud_world(make_client, monkeypatch):
    """Every question is outside the local model's support, so the router chooses the cloud."""
    embedded = []
    monkeypatch.setattr(SemanticRouter, "embed", lambda self, text: embedded.append(text) or np.zeros(3))
    monkeypatch.setattr(SemanticRouter, "classify", lambda self, vector, method, course_type=None:
                        SemanticAnalysis(method=method, reliable=False, cloud_probability=0.99,
                                         requires_evidence=True, nearest_similarity=0.2))
    monkeypatch.setattr(SemanticRouter, "question_kind", lambda self, vector, course_type=None: "concept",
                        raising=False)
    pipeline = ["privacy_filter", "understand", "learner_context", "analyze_route", "retrieve", "route",
                "generate", "restore", "verify", "attach_check", "record"]
    with make_client({"routing": {"impl": "semantic"}, "pipeline": pipeline}) as client:
        world = World(client)
        world.transport = FakeLLMClient("Cloud answer.", model="fake-cloud", backend="cloud")
        world.services.cloud_llm = CloudClient(world.transport)
        world.embedded = embedded
        yield world


def _ask(world, client, question, conversation=None):
    body = {"question": question, **({"conversation_id": conversation} if conversation else {})}
    r = client.post(f"{world.url}/ask", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_a_cloud_answer_to_a_follow_up_says_it_did_not_see_the_conversation(cloud_world):
    alice = _login(cloud_world.app, "alice")
    first = _ask(cloud_world, alice, "What is a Thevenin equivalent circuit?")
    assert first["route_target"] == "cloud" and CLOUD_NO_HISTORY_NOTE not in first["warnings"]
    again = _ask(cloud_world, alice, "Explain it again more simply.", first["conversation_id"])
    assert again["route_target"] == "cloud" and again["answer"] == "Cloud answer."
    assert CLOUD_NO_HISTORY_NOTE in again["warnings"]
    clarify = _ask(cloud_world, alice, "Please clarify that.", first["conversation_id"])
    assert CLOUD_NO_HISTORY_NOTE in clarify["warnings"]
    # the cloud still gets no earlier turn (CloudRequest has no history)
    assert "Thevenin" not in cloud_world.transport.calls[-1]["messages"][-1]["content"]


def test_a_self_contained_question_in_a_conversation_gets_no_note_and_is_embedded_alone(cloud_world):
    alice = _login(cloud_world.app, "alice")
    first = _ask(cloud_world, alice, "What is a Thevenin equivalent circuit?")
    cloud_world.embedded.clear()
    second = _ask(cloud_world, alice, "What is a Norton equivalent?", first["conversation_id"])
    assert second["route_target"] == "cloud" and CLOUD_NO_HISTORY_NOTE not in second["warnings"]
    assert cloud_world.embedded and all("Thevenin" not in text for text in cloud_world.embedded)


def test_a_question_about_the_conversation_stays_local(cloud_world):
    alice = _login(cloud_world.app, "alice")
    first = _ask(cloud_world, alice, "What is a Thevenin equivalent circuit?")
    calls = len(cloud_world.transport.calls)
    summary = _ask(cloud_world, alice, "Can you summarize what we discussed?", first["conversation_id"])
    assert summary["route_target"] == "local" and summary["answer"] == "Fake local answer."
    assert CONVERSATION_REASON in summary["routing_details"]["reasons"]
    assert len(cloud_world.transport.calls) == calls  # nothing of it reached the cloud
    # the local model sees the earlier turn
    assert "Thevenin" in str(cloud_world.services.local_llm.calls[-1]["messages"])


def test_without_earlier_turns_the_same_words_follow_the_router(cloud_world):
    alice = _login(cloud_world.app, "alice")
    assert _ask(cloud_world, alice, "Can you summarize what we discussed?")["route_target"] == "cloud"
