"""v7 Y13: the `openai_responses` connection kind (OpenAI's Responses API) and the neutral reasoning setting.
A fake Responses server only: no request leaves the machine (rule 6)."""
import asyncio
from types import SimpleNamespace

import httpx
import openai
import pytest
from cryptography.fernet import Fernet
from sqlmodel import Session

from app.core.config import get_settings
from app.core.services import build_services
from app.llm import endpoints
from app.llm.base import LLMCutOffEmpty, LLMError, LLMUnavailable
from app.llm.cloud_guard import CloudClient
from app.llm.endpoints import EndpointError, create_endpoint
from app.llm.factory import build_llm_clients
from app.llm.openai_compat import OpenAICompatClient
from app.llm.openai_responses import OpenAIResponsesClient
from app.storage.models import ModelEndpoint

MSGS = [{"role": "system", "content": "You are a course tutor."},
        {"role": "user", "content": "What is a fictional quartzzyme?"}]
KEY = Fernet.generate_key().decode()
PUBLIC = "https://93.184.216.34/v1"
REQ = httpx.Request("POST", "https://x/responses")


def error(cls, status: int, param: str | None = None, message: str = "refused"):
    body = {"message": message, "param": param}
    return cls(message, response=httpx.Response(status, request=REQ), body=body)


def response(text="A fictional enzyme.", status="completed", reason=None, reasoning_tokens=40):
    return SimpleNamespace(
        status=status, output_text=text,
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        usage=SimpleNamespace(input_tokens=30, output_tokens=55,
                              output_tokens_details=SimpleNamespace(reasoning_tokens=reasoning_tokens)))


class FakeResponses:
    """Stands in for openai.AsyncOpenAI's `responses`: records every request, raises the queued errors first,
    refuses the parameters it is told to refuse, as OpenAI does."""

    def __init__(self, reply=None, errors=(), refuse=(), events=None):
        self.requests: list[dict] = []
        self.reply, self.errors, self.refuse, self.events = reply or response(), list(errors), refuse, events
        self.responses = SimpleNamespace(create=self._create)

    async def _create(self, **kwargs):
        self.requests.append(kwargs)
        if self.errors:
            raise self.errors.pop(0)
        effort = (kwargs.get("reasoning") or {}).get("effort")
        if kwargs["max_output_tokens"] < 16:
            raise error(openai.BadRequestError, 400, "max_output_tokens",
                        "Invalid 'max_output_tokens': integer below minimum value. Expected a value >= 16.")
        if "temperature" in kwargs and "temperature" in self.refuse:
            raise error(openai.BadRequestError, 400, "temperature",
                        "Unsupported parameter: 'temperature' is not supported with this model.")
        if effort and ("reasoning" in self.refuse or effort in self.refuse):
            raise error(openai.BadRequestError, 400, "reasoning.effort",
                        f"Unsupported value: 'reasoning.effort' does not support '{effort}' with this model.")
        if kwargs.get("stream"):
            return self._stream()
        return self.reply

    async def _stream(self):
        for event in self.events:
            yield event


def client(fake, **kw) -> OpenAIResponsesClient:
    return OpenAIResponsesClient("https://api.openai.test/v1", "k", "gpt-test", max_tokens=300, client=fake,
                                 **kw)


# ------------------------------------------------------------------------------------------------ requests
async def test_the_request_has_store_false_no_tools_and_the_chat_messages_as_input():
    fake = FakeResponses()
    res = await client(fake).complete(MSGS)
    sent = fake.requests[0]
    assert sent["store"] is False and "tools" not in sent
    assert sent["input"] == MSGS and sent["model"] == "gpt-test"
    assert sent["max_output_tokens"] == 300 and sent["temperature"] == 0.2
    assert "reasoning" not in sent and "max_tokens" not in sent  # `default`: the model decides
    assert (res.text, res.backend, res.prompt_tokens, res.completion_tokens, res.reasoning_tokens) == \
        ("A fictional enzyme.", "cloud", 30, 55, 40)


async def test_a_json_schema_becomes_the_text_format():
    fake = FakeResponses(reply=response('{"answer": "x"}'))
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    await client(fake).complete(MSGS, json_schema=schema, max_tokens=900)
    sent = fake.requests[0]
    fmt = {"type": "json_schema", "name": "answer", "schema": schema, "strict": False}
    assert sent["text"] == {"format": fmt}
    assert sent["max_output_tokens"] == 900 and sent["input"] == MSGS  # the schema is not added to the text


@pytest.mark.parametrize("setting,effort", [("low", "low"), ("medium", "medium"), ("high", "high"),
                                            ("off", "none")])
async def test_the_reasoning_setting_becomes_reasoning_effort(setting, effort):
    fake = FakeResponses()
    await client(fake, request_options={"reasoning": setting}).complete(MSGS)
    assert fake.requests[0]["reasoning"] == {"effort": effort}


async def test_off_falls_back_to_minimal_on_an_older_reasoning_model():
    fake = FakeResponses(refuse=("none",))
    c = client(fake, request_options={"reasoning": "off"})
    await c.complete(MSGS)
    assert [r["reasoning"] for r in fake.requests] == [{"effort": "none"}, {"effort": "minimal"}]
    assert c.request_options["effort_off"] == "minimal"


async def test_a_model_without_reasoning_and_a_fixed_temperature_learns_both():
    fake = FakeResponses(refuse=("reasoning", "temperature"))
    c = client(fake, request_options={"reasoning": "medium"})
    assert (await c.complete(MSGS)).text
    last = fake.requests[-1]
    assert "reasoning" not in last and "temperature" not in last
    assert c.request_options["effort_param"] is False and c.request_options["temperature"] is False
    await c.complete(MSGS)
    assert len(fake.requests) == 4  # three for the first answer, then right the first time


# ------------------------------------------------------------------------------------------------- results
async def test_an_incomplete_answer_at_the_limit_is_cut_off():
    fake = FakeResponses(reply=response("Half an ans", status="incomplete", reason="max_output_tokens"))
    assert (await client(fake).complete(MSGS)).cut_off is True


async def test_a_limit_spent_on_hidden_reasoning_and_a_failed_response():
    fake = FakeResponses(reply=response("", status="incomplete", reason="max_output_tokens"))
    with pytest.raises(LLMCutOffEmpty):
        await client(fake).complete(MSGS)
    with pytest.raises(LLMError, match="returned an error"):
        await client(FakeResponses(reply=response("", status="failed"))).complete(MSGS)
    with pytest.raises(LLMError, match="empty answer"):
        await client(FakeResponses(reply=response(""))).complete(MSGS)


async def test_errors_give_the_status_only_never_the_question(monkeypatch):
    monkeypatch.setattr("app.llm.openai_compat.RETRY_DELAY_S", 0)
    quoting = "Invalid input: 'What is a fictional quartzzyme?'"
    with pytest.raises(LLMError) as caught:
        refused = FakeResponses(errors=[error(openai.BadRequestError, 400, "input", quoting)])
        await client(refused).complete(MSGS)
    assert "quartzzyme" not in str(caught.value) and "HTTP 400" in str(caught.value)
    with pytest.raises(LLMUnavailable, match="refused the key"):
        await client(FakeResponses(errors=[error(openai.AuthenticationError, 401)])).complete(MSGS)
    busy = FakeResponses(errors=[error(openai.InternalServerError, 500)])
    assert (await client(busy).complete(MSGS)).text and len(busy.requests) == 2  # one retry, as on Chat


# --------------------------------------------------------------------------------------------- streaming
def ev(kind, **kw):
    return SimpleNamespace(type=kind, **kw)


async def test_the_stream_yields_only_the_answer_text():
    events = [ev("response.created"), ev("response.reasoning_summary_text.delta", delta="HIDDEN THOUGHT"),
              ev("response.output_text.delta", delta="A fictional "),
              ev("response.output_text.delta", delta="enzyme."),
              ev("response.completed")]
    fake = FakeResponses(events=events)
    text = "".join([p async for p in client(fake).stream(MSGS)])
    assert text == "A fictional enzyme." and "HIDDEN" not in text
    assert fake.requests[0]["stream"] is True and fake.requests[0]["store"] is False


async def test_a_failed_stream_raises():
    fake = FakeResponses(events=[ev("response.output_text.delta", delta="A"), ev("error", message="boom")])
    with pytest.raises(LLMError, match="returned an error"):
        _ = [p async for p in client(fake).stream(MSGS)]


# ----------------------------------------------------------------------------- Chat Completions reasoning
class FakeChat:
    def __init__(self, refuse_effort=False):
        self.requests: list[dict] = []
        self.refuse_effort = refuse_effort
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append(kwargs)
        if self.refuse_effort and "reasoning_effort" in kwargs:
            raise error(openai.BadRequestError, 400, None,
                        "Unsupported parameter: 'reasoning_effort' is not supported with this model.")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="OK"),
                                                        finish_reason="stop")], usage=None)


async def test_chat_completions_send_reasoning_effort_and_drop_it_where_refused():
    fake = FakeChat()
    await OpenAICompatClient("https://x", "k", "m", client=fake,
                             request_options={"reasoning": "high"}).complete(MSGS)
    assert fake.requests[0]["reasoning_effort"] == "high"
    deepseek = FakeChat(refuse_effort=True)
    c = OpenAICompatClient("https://x", "k", "deepseek-chat", client=deepseek,
                           request_options={"reasoning": "low"})
    await c.complete(MSGS)
    assert "reasoning_effort" not in deepseek.requests[-1] and c.request_options["effort_param"] is False
    plain = FakeChat()
    await OpenAICompatClient("https://x", "k", "m", client=plain).complete(MSGS)
    assert "reasoning_effort" not in plain.requests[0]  # `default`: today's request


# ------------------------------------------------------------------------------- connections and .env cloud
@pytest.fixture
def services(use_config, monkeypatch):
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", KEY)
    return build_services(use_config())


def _create(services, **kw):
    args = dict(course_id=None, name="OpenAI", kind="openai_responses", base_url=PUBLIC, model="gpt-test",
                trust="external", api_key="sk-test-0123456789", confirm_controlled=False, account_id=1,
                encryption_key=KEY)
    args.update(kw)
    return asyncio.run(create_endpoint(services.engine, **args))


def test_a_responses_connection_is_external_only(services):
    async def passes(row, key):
        return None

    with pytest.raises(EndpointError, match="trust must be external"):
        _create(services, trust="trusted_local", confirm_controlled=True, tester=passes)


def test_the_connection_test_learns_the_shape_and_keeps_the_reasoning_setting(services, monkeypatch):
    fake = FakeResponses(refuse=("temperature", "none"))
    real = endpoints.build_client

    def build(row, key, **kw):
        c = real(row, key, **kw)
        assert isinstance(c, OpenAIResponsesClient)
        c._injected = fake
        return c

    monkeypatch.setattr(endpoints, "build_client", build)
    v = _create(services)
    with Session(services.engine) as db:
        row = db.get(ModelEndpoint, v.id)
        row.options = {**row.options, "reasoning": "off"}  # Y15 sets it from the page
        db.add(row)
        db.commit()
    asyncio.run(endpoints.test_endpoint(services.engine, v.id, course_id=None, account_id=1,
                                        encryption_key=KEY))
    with Session(services.engine) as db:
        options = db.get(ModelEndpoint, v.id).options
    assert options["reasoning"] == "off" and options["effort_off"] == "minimal"
    assert options["temperature"] is False
    assert all(r["input"] == [{"role": "user", "content": "Reply with the word OK."}] and r["store"] is False
               for r in fake.requests)
    assert all(r["max_output_tokens"] == 16 for r in fake.requests)  # the API's minimum, not the test's 5


async def test_a_limit_below_the_apis_minimum_is_raised_to_it():
    fake = FakeResponses()
    r = await client(fake).complete(MSGS, max_tokens=5)
    assert r.text and fake.requests[0]["max_output_tokens"] == 16 and len(fake.requests) == 1


def test_the_env_cloud_model_uses_cloud_kind_and_cloud_reasoning(monkeypatch):
    monkeypatch.setenv("CLOUD_API_KEY", "sk-fake-for-tests")
    monkeypatch.setenv("CLOUD_MODEL", "gpt-test")
    monkeypatch.setenv("CLOUD_KIND", "openai_responses")
    monkeypatch.setenv("CLOUD_REASONING", "medium")
    get_settings.cache_clear()
    _, cloud, _ = build_llm_clients(get_settings())
    assert isinstance(cloud, CloudClient)
    transport = cloud._transport
    assert isinstance(transport, OpenAIResponsesClient)
    assert transport.request_options["reasoning"] == "medium"
    monkeypatch.delenv("CLOUD_KIND")
    get_settings.cache_clear()
    _, cloud, _ = build_llm_clients(get_settings())
    assert type(cloud._transport) is OpenAICompatClient  # the default stays Chat Completions
