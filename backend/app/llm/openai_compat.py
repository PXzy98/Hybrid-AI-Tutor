"""Any OpenAI-compatible chat API: hosted ones (OpenAI, Groq, Kimi, DeepSeek, ...) behind CloudClient, and a
course's own server (vLLM) through a trusted local model connection."""
import asyncio
import json
import logging
from collections.abc import AsyncIterator
from time import perf_counter

import openai

from app.core.schemas import LLMResult
from app.llm.base import LLMCutOffEmpty, LLMError, LLMUnavailable, Message, strip_think

log = logging.getLogger("app.llm")
RETRY_DELAY_S = 0.5  # before the one retry of a failed connection or a 429/5xx answer
# the neutral reasoning setting of a connection (`options.reasoning`; CLOUD_REASONING for the .env cloud
# model): `default` sends nothing, so the model decides; the others become the protocol's own parameter
REASONING = ("default", "off", "low", "medium", "high")
# what the client learns from the provider's 400s (Y14, Y13); the connection test finds it again from these
LEARNT_DEFAULTS = {"token_param": "max_tokens", "temperature": True, "effort_param": True,
                   "effort_off": "none"}


def _status(e) -> str:
    """The HTTP status of a provider error, for the log (never the body: it may quote the request)."""
    code = getattr(e, "status_code", None)
    return f" (HTTP {code})" if code else ""


def _rejected_param(e: openai.BadRequestError) -> str | None:
    """`max_tokens`, `temperature` or `reasoning` when the provider refused that request parameter (newer
    OpenAI reasoning models: "Unsupported parameter: 'max_tokens' ... Use 'max_completion_tokens' instead",
    "'temperature' does not support 0.2 with this model"; "'reasoning_effort' does not support 'none'"; a
    model without reasoning: "Unsupported parameter: 'reasoning.effort'"). The provider's own answer decides,
    never the model name (Y14)."""
    param = getattr(e, "param", None)
    message = str(getattr(e, "message", "") or e)
    refused = "nsupported" in message or "not support" in message
    names = {"max_tokens": ("max_tokens",), "temperature": ("temperature",),
             "reasoning": ("reasoning_effort", "reasoning.effort", "reasoning")}
    for canonical, spellings in names.items():
        if param in spellings or (refused and any(f"'{n}'" in message for n in spellings)):
            return canonical
    return None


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
                 thinking_off: bool = False, schema_output: bool = False, backend: str = "cloud",
                 request_options: dict | None = None) -> None:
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
        # the request shape this model accepts (Y14): `token_param` max_tokens (default) or
        # max_completion_tokens, `temperature` False when the model only takes its default, `effort_param`
        # False when it takes no reasoning effort, `effort_off` the effort that turns reasoning off (`none`,
        # or `minimal` on older reasoning models). Stored on a model connection by its connection test; learnt
        # from the provider's 400 otherwise (the .env cloud model). `reasoning` is the setting (REASONING).
        self.request_options = {**LEARNT_DEFAULTS, "reasoning": "default", **(request_options or {})}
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

    def _effort(self) -> str | None:
        """The reasoning effort to send, or None (the setting is `default`, or the model takes none)."""
        opts = self.request_options
        if not opts["effort_param"] or opts["reasoning"] not in REASONING[1:]:
            return None
        return opts["effort_off"] if opts["reasoning"] == "off" else opts["reasoning"]

    def _set_effort(self, kwargs: dict, effort: str | None) -> None:
        """Chat Completions: `reasoning_effort` (OpenAI, and Gemini's OpenAI-compatible API)."""
        kwargs.pop("reasoning_effort", None)
        if effort:
            kwargs["reasoning_effort"] = effort

    def _sent_effort(self, kwargs: dict) -> str | None:
        return kwargs.get("reasoning_effort")

    def _shape(self, max_tokens: int) -> dict:
        """The length limit, temperature and reasoning effort as this model takes them."""
        shape = {self.request_options["token_param"]: max_tokens}
        if self.request_options["temperature"]:
            shape["temperature"] = self.temperature
        self._set_effort(shape, self._effort())
        return shape

    def _adapt(self, kwargs: dict, e: openai.BadRequestError) -> bool:
        """Change the request the provider refused (`_rejected_param`) and remember it; False if it cannot."""
        # decided from what this request sent, not from the shared shape: requests in flight at the same time
        # all get the 400, and the first one to come back has already changed the shape
        param = _rejected_param(e)
        opts = self.request_options
        if param == "max_tokens" and "max_tokens" in kwargs:
            opts["token_param"] = "max_completion_tokens"
            kwargs["max_completion_tokens"] = kwargs.pop("max_tokens")
        elif param == "temperature" and "temperature" in kwargs:
            opts["temperature"] = False
            kwargs.pop("temperature")
        elif param == "reasoning" and self._sent_effort(kwargs) == "none":  # older model: `minimal` is lowest
            opts["effort_off"] = "minimal"
            self._set_effort(kwargs, "minimal")
        elif param == "reasoning" and self._sent_effort(kwargs):  # the model takes no reasoning effort at all
            opts["effort_param"] = False
            self._set_effort(kwargs, None)
        else:
            return False
        log.info("%s model %s: request changed after HTTP 400 on %s", self._who, self.model, param)
        return True

    async def _send(self, **kwargs):
        return await self._client().chat.completions.create(**kwargs)

    async def _create(self, max_tokens: int, **kwargs):
        """One retry on a connection error or a busy or failing server (429, 5xx), as the SDK did; never after
        a timeout: the model may still be working, and a second wait doubles it (Q6: a stalled local server
        kept a student waiting 240 s instead of 120 s). A 400 that refuses `max_tokens`, `temperature` or the
        reasoning effort is retried with the request changed (`_adapt`: a few times at most, since every
        change is made once)."""
        kwargs.update(self._shape(max_tokens))
        attempt = 1
        while True:
            try:
                return await self._send(**kwargs)
            except openai.APITimeoutError:
                raise
            except openai.BadRequestError as e:
                if not self._adapt(kwargs, e):
                    raise
            except (openai.APIConnectionError, openai.RateLimitError, openai.InternalServerError):
                if attempt == 2:
                    raise
                attempt += 1
                await asyncio.sleep(RETRY_DELAY_S)

    async def complete(self, messages: list[Message], *, json_schema: dict | None = None,
                       max_tokens: int | None = None) -> LLMResult:
        kwargs: dict = dict(self._extra)
        if json_schema is not None:
            kwargs["response_format"] = self._response_format(json_schema)
            if not self.schema_output:
                messages = _with_schema(messages, json_schema)
        t0 = perf_counter()
        try:
            resp = await self._create(max_tokens or self.max_tokens, model=self.model, messages=messages,
                                      **kwargs)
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
            if cut_off:
                raise LLMCutOffEmpty(
                    f"the {self._who} model's answer was cut off at max_tokens before any text")
            raise LLMError(f"the {self._who} model returned an empty answer")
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
            chunks = await self._create(max_tokens or self.max_tokens, model=self.model, messages=messages,
                                        stream=True, **kwargs)
            async for chunk in chunks:
                piece = chunk.choices[0].delta.content if chunk.choices else None
                if piece:
                    yield piece
        except (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError,
                openai.AuthenticationError) as e:
            raise LLMUnavailable(self._unavailable(e)) from e
        except openai.APIError as e:
            raise LLMError(f"the {self._who} model returned an error{_status(e)}") from e
