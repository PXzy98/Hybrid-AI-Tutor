"""v7 Y14: newer OpenAI reasoning models take `max_completion_tokens` and no `temperature` on Chat
Completions. The provider's 400 decides (never the model name); the connection test stores the shape;
DeepSeek, vLLM and Ollama keep the request they get today."""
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
from app.llm.base import LLMError
from app.llm.endpoints import create_endpoint
from app.llm.factory import build_local_client
from app.llm.openai_compat import OpenAICompatClient
from app.storage.models import ModelEndpoint

MSGS = [{"role": "user", "content": "What is a fictional quartzzyme?"}]
KEY = Fernet.generate_key().decode()
PUBLIC = "https://93.184.216.34/v1"


def shape(options: dict) -> dict:
    """The two parameters of Y14 (Y13 adds the reasoning effort to the same options)."""
    return {k: options[k] for k in ("token_param", "temperature")}


def bad_request(param: str | None, message: str) -> openai.BadRequestError:
    response = httpx.Response(400, request=httpx.Request("POST", "https://x/chat/completions"))
    return openai.BadRequestError(message, response=response,
                                  body={"message": message, "param": param, "code": "unsupported_parameter"})


MAX_TOKENS_REFUSED = bad_request("max_tokens", "Unsupported parameter: 'max_tokens' is not supported with "
                                 "this model. Use 'max_completion_tokens' instead.")
TEMPERATURE_REFUSED = bad_request("temperature", "Unsupported value: 'temperature' does not support 0.2 with "
                                  "this model. Only the default (1) value is supported.")


class ReasoningModel:
    """Stands in for openai.AsyncOpenAI with a newer OpenAI reasoning model behind it: refuses `max_tokens`
    and a temperature, as the provider does; records every request."""

    def __init__(self, reply="OK", finish_reason="stop"):
        self.requests: list[dict] = []
        self.reply, self.finish_reason = reply, finish_reason
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append(dict(kwargs))
        if "max_tokens" in kwargs:
            raise MAX_TOKENS_REFUSED
        if "temperature" in kwargs:
            raise TEMPERATURE_REFUSED
        if kwargs.get("stream"):
            return self._chunks()
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.reply),
                                                        finish_reason=self.finish_reason)],
                               usage=SimpleNamespace(prompt_tokens=9, completion_tokens=3))

    async def _chunks(self):
        for piece in ("O", "K"):
            yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=piece))])


class AnyModel(ReasoningModel):
    """A model that takes today's request (DeepSeek, vLLM)."""

    async def _create(self, **kwargs):
        self.requests.append(dict(kwargs))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="OK"),
                                                        finish_reason="stop")], usage=None)


async def test_todays_request_is_unchanged_for_a_model_that_takes_it():
    fake = AnyModel()
    client = OpenAICompatClient("https://api.deepseek.test", "k", "deepseek-chat", max_tokens=300,
                                client=fake)
    await client.complete(MSGS)
    assert len(fake.requests) == 1
    assert fake.requests[0]["max_tokens"] == 300 and fake.requests[0]["temperature"] == 0.2
    assert "max_completion_tokens" not in fake.requests[0]


async def test_a_stored_shape_is_sent_from_the_first_request():
    fake = ReasoningModel()
    shape = {"token_param": "max_completion_tokens", "temperature": False}
    client = OpenAICompatClient("https://x", "k", "any-name", max_tokens=300, client=fake,
                                request_options=shape)
    res = await client.complete(MSGS)
    assert res.text == "OK" and len(fake.requests) == 1
    assert fake.requests[0]["max_completion_tokens"] == 300
    assert "max_tokens" not in fake.requests[0] and "temperature" not in fake.requests[0]


async def test_the_shape_is_learnt_from_the_providers_400_and_kept():
    fake = ReasoningModel()
    # the name says nothing: only the provider's answer changes the request
    client = OpenAICompatClient("https://x", "k", "gpt-4o-mini", max_tokens=300, client=fake)
    assert (await client.complete(MSGS, max_tokens=50)).text == "OK"
    assert len(fake.requests) == 3  # max_tokens refused, then temperature refused, then answered
    assert fake.requests[-1]["max_completion_tokens"] == 50 and "temperature" not in fake.requests[-1]
    assert shape(client.request_options) == {"token_param": "max_completion_tokens", "temperature": False}
    await client.complete(MSGS)
    assert len(fake.requests) == 4  # right the first time from now on


async def test_requests_in_flight_together_all_adapt():
    """Both requests send max_tokens before either 400 comes back; the second must not fail because the first
    already changed the shared shape (review of #214)."""
    gate = asyncio.Event()

    class Slow(ReasoningModel):
        async def _create(self, **kwargs):
            if "max_tokens" in kwargs and len(self.requests) < 2:
                self.requests.append(dict(kwargs))
                if len(self.requests) == 2:
                    gate.set()
                await gate.wait()  # both are in flight before either is refused
                raise MAX_TOKENS_REFUSED
            return await super()._create(**kwargs)

    fake = Slow()
    client = OpenAICompatClient("https://x", "k", "m", client=fake)
    first, second = await asyncio.gather(client.complete(MSGS), client.complete(MSGS))
    assert first.text == second.text == "OK"
    assert client.request_options["token_param"] == "max_completion_tokens"


async def test_streaming_learns_the_shape_too():
    fake = ReasoningModel()
    client = OpenAICompatClient("https://x", "k", "m", client=fake)
    assert "".join([p async for p in client.stream(MSGS)]) == "OK"
    assert fake.requests[-1]["stream"] is True and "max_completion_tokens" in fake.requests[-1]


async def test_another_400_is_not_retried_and_its_text_is_not_shown():
    class Refuses(ReasoningModel):
        async def _create(self, **kwargs):
            self.requests.append(kwargs)
            raise bad_request("messages", "Invalid 'messages[0].content': the text What is a fictional ...")

    fake = Refuses()
    client = OpenAICompatClient("https://x", "k", "m", client=fake)
    with pytest.raises(LLMError) as caught:
        await client.complete(MSGS)
    assert len(fake.requests) == 1 and "fictional" not in str(caught.value)
    assert shape(client.request_options) == {"token_param": "max_tokens", "temperature": True}


async def test_the_local_vllm_request_is_unchanged(monkeypatch):
    monkeypatch.setenv("VLLM_BASE_URL", "http://10.0.0.5:8000/v1")
    get_settings.cache_clear()
    s = get_settings()
    client = build_local_client(s, s.llm.local.model, temperature=0.0, timeout_s=60, max_tokens=64)
    fake = AnyModel()
    client._injected = fake
    await client.complete(MSGS)
    sent = fake.requests[0]
    assert sent["max_tokens"] == 64 and sent["temperature"] == 0.0
    assert sent["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}


# --------------------------------------------------------------------------- the connection test stores it
@pytest.fixture
def services(use_config, monkeypatch):
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", KEY)
    return build_services(use_config())


def _with_fake(monkeypatch, fake):
    real = endpoints.build_client

    def build(row, key, **kw):
        client = real(row, key, **kw)
        client._injected = fake
        return client

    monkeypatch.setattr(endpoints, "build_client", build)


def _create(services, **kw):
    args = dict(course_id=None, name="Cloud", kind="openai_compat", base_url=PUBLIC, model="m",
                trust="external", api_key="sk-test-0123456789", confirm_controlled=False, account_id=1,
                encryption_key=KEY)
    args.update(kw)
    return asyncio.run(create_endpoint(services.engine, **args))


def _options(services, endpoint_id):
    with Session(services.engine) as db:
        return db.get(ModelEndpoint, endpoint_id).options


def test_the_connection_test_stores_the_shape_the_provider_accepted(services, monkeypatch):
    fake = ReasoningModel()
    _with_fake(monkeypatch, fake)
    v = _create(services)
    assert shape(_options(services, v.id)) == {"token_param": "max_completion_tokens", "temperature": False}
    fixed = [{"role": "user", "content": "Reply with the word OK."}]  # never course text
    assert all(r["messages"] == fixed for r in fake.requests)
    with Session(services.engine) as db:  # every later client starts with it
        client = endpoints.build_client(db.get(ModelEndpoint, v.id), KEY)
    assert client.request_options["token_param"] == "max_completion_tokens"


def test_a_changed_model_is_tested_from_todays_request_again(services, monkeypatch):
    _with_fake(monkeypatch, ReasoningModel())
    v = _create(services)
    _with_fake(monkeypatch, AnyModel())
    asyncio.run(endpoints.update_endpoint(services.engine, v.id, course_id=None,
                                          changes={"model": "deepseek-chat"}, confirm_controlled=False,
                                          account_id=1, encryption_key=KEY))
    assert shape(_options(services, v.id)) == {"token_param": "max_tokens", "temperature": True}


def test_a_reasoning_model_that_spends_the_test_tokens_thinking_passes(services, monkeypatch):
    _with_fake(monkeypatch, ReasoningModel(reply="", finish_reason="length"))
    v = _create(services)
    assert _options(services, v.id)["token_param"] == "max_completion_tokens"


def test_an_empty_answer_that_was_not_cut_off_still_fails(services, monkeypatch):
    _with_fake(monkeypatch, ReasoningModel(reply=""))
    with pytest.raises(endpoints.EndpointError, match="connection test failed"):
        _create(services)


def test_an_ollama_connection_keeps_no_shape(services, monkeypatch):
    async def ok(self, messages, **kw):
        return None

    monkeypatch.setattr("app.llm.ollama_client.OllamaClient.complete", ok)
    v = _create(services, kind="ollama", trust="trusted_local", base_url="http://10.0.0.5:11434",
                api_key=None, confirm_controlled=True)
    assert "token_param" not in _options(services, v.id)  # no request shape: Ollama has its own API
