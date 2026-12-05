"""Any OpenAI-compatible chat API: hosted ones (OpenAI, Groq, Kimi, DeepSeek, ...) behind CloudClient, and a
course's own server (vLLM) through a trusted local model connection."""
import asyncio
import json
import logging
from collections.abc import AsyncIterator
from time import perf_counter

import openai

from app.core.schemas import LLMResult
from app.llm.base import LLMError, LLMUnavailable, Message, strip_think

log = logging.getLogger("app.llm")
RETRY_DELAY_S = 0.5  # before the one retry of a failed connection or a 429/5xx answer



def _status(e) -> str:
    """The HTTP status of a provider error, for the log (never the body: it may quote the request)."""
    code = getattr(e, "status_code", None)
    return f" (HTTP {code})" if code else ""


def _with_schema(messages: list[Message], json_schema: dict) -> list[Message]:
    """The messages with the answer's JSON schema added to the instructions, for a server that only knows
    "json_object": the schema is the server's own (built from the answer model), never caller text."""
    note = ("Answer with one JSON object that follows this JSON schema exactly, with these field names "
            "and no other fields:\n" + json.dumps(json_schema, ensure_ascii=False, separators=(",", ":")))
    if messages and messages[0]["role"] == "system":
        return [{**messages[0], "content": f"{messages[0]['content']}\n\n{note}"}, *messages[1:]]
    return [{"role": "system", "content": note}, *messages]

class OpenAICompatClient:
    def __init__(self, base_url: str, api_key: str, model: str, *, timeout_s: float = 30,
                 max_tokens: int = 800, temperature: float = 0.2,
                 client: openai.AsyncOpenAI | None = None, transport=None,
                 thinking_off: bool = False, schema_output: bool = False, backend: str = "cloud") -> None:
        self.model = model
        self.backend = backend  # "local" for the deployment's or a course's trusted local server (vLLM)
        # a self-hosted server (vLLM) constrains the answer to the JSON schema; with only "json_object" the
        # model makes up its own field names unless the instructions carry the schema (`_with_schema`)
        self.schema_output = schema_output
        # a self-hosted server (vLLM) runs Qwen3.5 with thinking on by default: hundreds of hidden tokens
        # before the answer (7x slower on the test host, and cut off at max_tokens). Hosted APIs reject it.
        off = {"chat_template_kwargs": {"enable_thinking": False}}
        self._extra = {"extra_body": off} if thinking_off else {}
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._injected = client
        # retries are ours (`_create`): the SDK would also retry a timeout and double the wait
        self._args = {"base_url": base_url, "api_key": api_key, "timeout": timeout_s, "max_retries": 0}
        self._transport = transport  # e.g. ssrf.PinnedTransport for instructor-added connections
        self._clients: dict[int, openai.AsyncOpenAI] = {}

    def _response_format(self, json_schema: dict) -> dict:
        if self.schema_output:
            return {"type": "json_schema", "json_schema": {"name": "answer", "schema": json_schema}}
        return {"type": "json_object"}

    def _client(self) -> openai.AsyncOpenAI:
        """One SDK client per event loop: its connection pool belongs to the loop that opened it, and a
        test client or a worker thread may run each request on a new loop ("Event loop is closed")."""
        if self._injected is not None:
            return self._injected
        loop = id(asyncio.get_running_loop())
        if loop not in self._clients:
            extra = {}
            if self._transport is not None:
                import httpx

                extra["http_client"] = httpx.AsyncClient(transport=self._transport,
                                                         timeout=self._args["timeout"])
            # drop the clients of finished loops
            self._clients = {loop: openai.AsyncOpenAI(**self._args, **extra)}
        return self._clients[loop]

    @property
    def _who(self) -> str:
        return "local" if self.backend == "local" else "cloud"

    def _unavailable(self, e: Exception) -> str:
        """Shown to instructors (a failed draft): which model, and what to check; no class names."""
        if isinstance(e, openai.RateLimitError):
            return f"the {self._who} model is busy; try again in a moment"
        if isinstance(e, openai.AuthenticationError):
            return f"the {self._who} model refused the key; check the model connection"
        if isinstance(e, openai.APITimeoutError):
            return f"the {self._who} model did not answer in time; try again or check the model connection"
        return f"the {self._who} model cannot be reached; check the model connection"

    async def _create(self, **kwargs):
        """One retry on a connection error or a busy or failing server (429, 5xx), as the SDK did; never after
        a timeout: the model may still be working, and a second wait doubles it (Q6: a stalled local server
        kept a student waiting 240 s instead of 120 s)."""
        for attempt in (1, 2):
            try:
                return await self._client().chat.completions.create(**kwargs)
            except openai.APITimeoutError:
                raise
            except (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError):
                if attempt == 2:
                    raise
                await asyncio.sleep(RETRY_DELAY_S)
        raise AssertionError("unreachable")

    async def complete(self, messages: list[Message], *, json_schema: dict | None = None,
                       max_tokens: int | None = None) -> LLMResult:
        kwargs: dict = dict(self._extra)
        if json_schema is not None:
            kwargs["response_format"] = self._response_format(json_schema)
            if not self.schema_output:
                messages = _with_schema(messages, json_schema)
        t0 = perf_counter()
        try:
            resp = await self._create(
                model=self.model, messages=messages, temperature=self.temperature,
                max_tokens=max_tokens or self.max_tokens, **kwargs,
            )
        except (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError,
                openai.AuthenticationError) as e:
            raise LLMUnavailable(self._unavailable(e)) from e
        except openai.APIError as e:
            raise LLMError(f"the {self._who} model returned an error{_status(e)}") from e
        choice = resp.choices[0] if resp.choices else None
        text = strip_think(choice.message.content if choice else "")
        cut_off = getattr(choice, "finish_reason", None) == "length"
        if not text:
            # reasoning models (e.g. deepseek-flash) count their hidden reasoning against max_tokens
            raise LLMError(f"the {self._who} model's answer was cut off at max_tokens before any text"
                           if cut_off else f"the {self._who} model returned an empty answer")
        if cut_off:
            log.warning("%s answer cut off at max_tokens=%s (raise llm.%s.max_tokens)", self._who,
                        max_tokens or self.max_tokens, self.backend)
        usage = resp.usage
        return LLMResult(
            text=text,
            model=self.model,
            backend=self.backend,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            latency_ms=round((perf_counter() - t0) * 1000, 1),
            cut_off=cut_off,
        )

    async def stream(self, messages: list[Message], *, json_schema: dict | None = None,
                     max_tokens: int | None = None) -> AsyncIterator[str]:
        """The answer as it is generated (task Z6: token streaming)."""
        kwargs: dict = dict(self._extra)
        if json_schema is not None:
            kwargs["response_format"] = self._response_format(json_schema)
            if not self.schema_output:
                messages = _with_schema(messages, json_schema)
        try:
            chunks = await self._create(
                model=self.model, messages=messages, temperature=self.temperature,
                max_tokens=max_tokens or self.max_tokens, stream=True, **kwargs,
            )
            async for chunk in chunks:
                piece = chunk.choices[0].delta.content if chunk.choices else None
                if piece:
                    yield piece
        except (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError,
                openai.AuthenticationError) as e:
            raise LLMUnavailable(self._unavailable(e)) from e
        except openai.APIError as e:
            raise LLMError(f"the {self._who} model returned an error{_status(e)}") from e
