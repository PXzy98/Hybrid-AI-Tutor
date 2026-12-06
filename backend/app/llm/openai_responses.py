"""OpenAI's Responses API (v7 Y13): the connection kind `openai_responses`, for hosted models only (an
external connection or the .env cloud model, always behind CloudClient and the cloud gate; never trusted
local).

Same interface as the other clients (`complete`, `stream`, JSON schema, `LLMResult` with `cut_off`), so the
gateway, the cloud gate and every caller stay unchanged. The request shape is learnt as on Chat Completions
(OpenAICompatClient): `temperature` is left out once the model refuses it, `reasoning.effort` follows the
connection's reasoning setting. Every request carries `store: false`, so OpenAI does not keep the
conversation; no tools are sent. Only the answer text is read: the model's hidden reasoning never reaches the
student or the logs.
"""
import logging
from collections.abc import AsyncIterator
from time import perf_counter

import openai

from app.core.schemas import LLMResult
from app.llm.base import LLMCutOffEmpty, LLMError, LLMUnavailable, Message, strip_think
from app.llm.openai_compat import OpenAICompatClient, _status

log = logging.getLogger("app.llm")

MIN_OUTPUT_TOKENS = 16  # the Responses API refuses a smaller max_output_tokens (the connection test: 5)


class OpenAIResponsesClient(OpenAICompatClient):
    def __init__(self, base_url: str, api_key: str, model: str, *, timeout_s: float = 30,
                 max_tokens: int = 800, temperature: float = 0.2, client: openai.AsyncOpenAI | None = None,
                 transport=None, request_options: dict | None = None) -> None:
        super().__init__(base_url, api_key, model, timeout_s=timeout_s, max_tokens=max_tokens,
                         temperature=temperature, client=client, transport=transport, backend="cloud",
                         request_options=request_options)

    async def _send(self, **kwargs):
        return await self._client().responses.create(**kwargs)

    def _set_effort(self, kwargs: dict, effort: str | None) -> None:
        kwargs.pop("reasoning", None)
        if effort:
            kwargs["reasoning"] = {"effort": effort}

    def _sent_effort(self, kwargs: dict) -> str | None:
        return (kwargs.get("reasoning") or {}).get("effort")

    def _shape(self, max_tokens: int) -> dict:
        # one name on this API, reasoning model or not
        shape = {"max_output_tokens": max(max_tokens, MIN_OUTPUT_TOKENS)}
        if self.request_options["temperature"]:
            shape["temperature"] = self.temperature
        self._set_effort(shape, self._effort())
        return shape

    def _request(self, messages: list[Message], json_schema: dict | None) -> dict:
        # the chat messages are valid Responses input as they are (system, user, assistant roles)
        kwargs: dict = {"model": self.model, "input": list(messages), "store": False}
        if json_schema is not None:
            # not strict: OpenAI's strict mode needs every field required and no additional properties
            kwargs["text"] = {"format": {"type": "json_schema", "name": "answer", "schema": json_schema,
                                         "strict": False}}
        return kwargs

    def _failed(self, e: Exception) -> LLMError:
        if isinstance(e, openai.APIConnectionError | openai.APITimeoutError | openai.RateLimitError
                      | openai.AuthenticationError):
            return LLMUnavailable(self._unavailable(e))
        return LLMError(f"the {self._who} model returned an error{_status(e)}")

    async def complete(self, messages: list[Message], *, json_schema: dict | None = None,
                       max_tokens: int | None = None) -> LLMResult:
        limit = max_tokens or self.max_tokens
        t0 = perf_counter()
        try:
            resp = await self._create(limit, **self._request(messages, json_schema))
        except openai.APIError as e:
            raise self._failed(e) from e
        if getattr(resp, "status", None) == "failed":
            raise LLMError(f"the {self._who} model returned an error")
        details = getattr(resp, "incomplete_details", None)
        cut_off = getattr(resp, "status", None) == "incomplete" and \
            getattr(details, "reason", None) == "max_output_tokens"
        text = strip_think(getattr(resp, "output_text", "") or "")
        if not text:
            if cut_off:  # the limit went on hidden reasoning
                raise LLMCutOffEmpty(
                    f"the {self._who} model's answer was cut off at max_tokens before any text")
            raise LLMError(f"the {self._who} model returned an empty answer")
        if cut_off:
            log.warning("%s answer cut off at max_output_tokens=%s (raise llm.cloud.max_tokens)", self._who,
                        limit)
        usage = getattr(resp, "usage", None)
        out_details = getattr(usage, "output_tokens_details", None)
        return LLMResult(
            text=text,
            model=self.model,
            backend=self.backend,
            prompt_tokens=getattr(usage, "input_tokens", None),
            completion_tokens=getattr(usage, "output_tokens", None),  # billed: the reasoning tokens included
            reasoning_tokens=getattr(out_details, "reasoning_tokens", None),
            latency_ms=round((perf_counter() - t0) * 1000, 1),
            cut_off=cut_off,
        )

    async def stream(self, messages: list[Message], *, json_schema: dict | None = None,
                     max_tokens: int | None = None) -> AsyncIterator[str]:
        """The answer text as it is generated: `response.output_text.delta` events only (no reasoning)."""
        limit = max_tokens or self.max_tokens
        try:
            events = await self._create(limit, stream=True, **self._request(messages, json_schema))
            async for event in events:
                kind = getattr(event, "type", "")
                if kind == "response.output_text.delta" and event.delta:
                    yield event.delta
                elif kind in ("response.failed", "error"):
                    raise LLMError(f"the {self._who} model returned an error")
                elif kind == "response.incomplete":
                    log.warning("%s answer cut off at max_output_tokens=%s (raise llm.cloud.max_tokens)",
                                self._who, limit)
        except openai.APIError as e:
            raise self._failed(e) from e
