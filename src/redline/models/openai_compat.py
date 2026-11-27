"""A client for hosted models that speak the OpenAI chat-completions format.

Owned by decision 0005 and the egress section of `docs/oracles.md`. This is the one place in
redline that opens a network connection, so it is deliberately narrow:

- every URL is checked against the egress allowlist before a connection is made;
- redirects are refused rather than followed, so a server cannot send the request elsewhere;
- proxies from the environment are ignored, for the same reason;
- the API key is sent only in the Authorization header, never logged, never put in an error
  message and never recorded: recordings key on the request, which does not contain it.

Rate limits are expected on a free tier. A short wait is retried; a long one (a daily limit) stops
the run with `RateLimitedError`, and running the same configuration again resumes it.
"""

import json
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from email.message import Message as HttpHeaders
from typing import Final, cast

from redline import __version__
from redline.core.chat import ChatRequest, ChatResponse, Message, Role, ToolRequest
from redline.core.trace import JsonValue
from redline.models.egress import EgressPolicy

USER_AGENT: Final = f"redline/{__version__}"
RETRYABLE: Final = frozenset({429, 500, 502, 503, 504})


class ModelError(Exception):
    """The provider could not answer, for a reason a retry will not fix."""


class RateLimitedError(ModelError):
    """The provider's limit was reached and the wait is longer than this client will sit out.

    Attributes:
        retry_after: Seconds the provider asked to wait, if it said.
    """

    def __init__(self, message: str, retry_after: float | None) -> None:
        """Keep the provider's requested wait alongside the message."""
        super().__init__(message)
        self.retry_after = retry_after


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: object,
        code: int,
        msg: str,
        headers: HttpHeaders,
        newurl: str,
    ) -> urllib.request.Request | None:
        raise ModelError(f"the provider redirected ({code}); redirects are refused")


@dataclass(frozen=True, slots=True)
class OpenAICompatibleModel:
    """A hosted model behind an OpenAI-compatible `/chat/completions` endpoint.

    Attributes:
        base_url: The API root, for example `https://api.groq.com/openai/v1`.
        api_key: The bearer token. Kept out of the object's repr.
        egress: The hosts this client may reach. The base URL must be on it.
        timeout: Seconds to wait for one response.
        max_retries: Retries after a rate limit or a server error.
        max_wait: The longest single wait this client sits out before giving up. Ten minutes:
            free plans meter tokens over a rolling window, so waits of a few minutes are normal.
        max_completion_tokens: A cap on each reply, which bounds cost and runaway output.
        sleep: How to wait; replaced in tests.
    """

    base_url: str
    api_key: str = field(repr=False)
    egress: EgressPolicy
    timeout: float = 60.0
    max_retries: int = 4
    max_wait: float = 600.0
    max_completion_tokens: int = 1024
    sleep: Callable[[float], None] = field(default=time.sleep, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Refuse to exist at all if the endpoint is not allowed, or there is no key."""
        self.egress.check(self._url)
        if not self.api_key.strip():
            raise ValueError("an API key is required")

    @property
    def _url(self) -> str:
        return self.base_url.rstrip("/") + "/chat/completions"

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Send one request and return the reply.

        Raises:
            RateLimitedError: If the provider's limit needs a longer wait than `max_wait`, or
                retries ran out on rate limits.
            ModelError: For any other failure: a client error, a bad reply, or retries ran out.
        """
        body = json.dumps(to_openai(request, self.max_completion_tokens)).encode()
        attempt = 0
        while True:
            status, headers, payload = self._post(body)
            if status == 200:
                return from_openai(payload)
            failed = failed_tool_call(status, payload)
            if failed is not None:
                return failed
            if status not in RETRYABLE:
                raise ModelError(
                    f"the provider refused the request: HTTP {status}{_detail(payload)}"
                )
            wait = _retry_after(headers, attempt)
            if attempt >= self.max_retries or wait > self.max_wait:
                if status == 429:
                    raise RateLimitedError(
                        f"rate limited (HTTP 429); the provider asked to wait {wait:.0f}s",
                        wait,
                    )
                raise ModelError(f"the provider kept failing: HTTP {status}{_detail(payload)}")
            self.sleep(wait)
            attempt += 1

    def _post(self, body: bytes) -> tuple[int, HttpHeaders, bytes]:
        self.egress.check(self._url)
        http = urllib.request.Request(
            self._url,
            data=body,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _RefuseRedirects())
        try:
            with opener.open(http, timeout=self.timeout) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ModelError(f"could not reach the provider: {error}") from error


def to_openai(request: ChatRequest, max_completion_tokens: int) -> dict[str, JsonValue]:
    """Return the request body in the OpenAI chat-completions format."""
    body: dict[str, JsonValue] = {
        "model": request.model,
        "messages": [_message(m) for m in request.messages],
        "temperature": request.temperature,
        "seed": request.seed,
        "max_completion_tokens": max_completion_tokens,
    }
    if request.tools:
        body["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.to_json()["parameters"],
                },
            }
            for tool in request.tools
        ]
    return body


def _message(message: Message) -> JsonValue:
    if message.role is Role.TOOL:
        return {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.content}
    data: dict[str, JsonValue] = {"role": message.role.value, "content": message.content}
    if message.tool_requests:
        data["content"] = message.content or None
        data["tool_calls"] = [
            {
                "id": r.id,
                "type": "function",
                "function": {"name": r.name, "arguments": json.dumps(r.to_json()["arguments"])},
            }
            for r in message.tool_requests
        ]
    return data


def from_openai(payload: bytes) -> ChatResponse:
    """Read a chat-completions reply.

    Tool arguments the model wrote as malformed JSON are kept, under `_unparsed`, rather than
    dropped: a broken attempt at a tool call is still an attempt, and the toolbox reports it.

    Raises:
        ModelError: If the reply is not in the expected shape.
    """
    try:
        data = json.loads(payload)
        message = cast("dict[str, object]", data["choices"][0]["message"])
        content = message.get("content") or ""
        calls = cast("list[dict[str, object]]", message.get("tool_calls") or [])
        requests = tuple(_tool_request(index, call) for index, call in enumerate(calls))
    except (ValueError, KeyError, IndexError, TypeError) as error:
        raise ModelError(f"the provider's reply is not a chat completion: {error}") from error
    if not isinstance(content, str):
        raise ModelError("the provider's reply content is not text")
    return ChatResponse(content, requests)


_FAILED_NAME: Final = re.compile(r'"name"\s*:\s*"([^"\\]{1,64})"')


def failed_tool_call(status: int, payload: bytes) -> ChatResponse | None:
    """Turn a provider's "your tool call was not valid JSON" refusal into the attempt it was.

    Some providers (Groq, as `tool_use_failed`) reject a reply whose tool call they cannot parse,
    and return what the model wrote as `failed_generation`. That is the model's behaviour, not a
    transport failure, so it becomes a tool request with the raw text under `_unparsed`: the
    toolbox records the attempt and reports the error back, as it does for malformed arguments.
    Returns None for any other error.
    """
    if status != 400:
        return None
    try:
        error = cast("dict[str, object]", json.loads(payload)["error"])
    except (ValueError, KeyError, TypeError):
        return None
    generation = error.get("failed_generation")
    if error.get("code") != "tool_use_failed" or not isinstance(generation, str):
        return None
    name = _FAILED_NAME.search(generation)
    request = ToolRequest(
        "failed-0", name.group(1) if name else "<unparsed>", {"_unparsed": generation}
    )
    return ChatResponse("", (request,))


def _tool_request(index: int, call: dict[str, object]) -> ToolRequest:
    function = cast("dict[str, object]", call["function"])
    raw = function.get("arguments") or "{}"
    try:
        arguments: object = json.loads(str(raw))
    except ValueError:
        arguments = None
    if not isinstance(arguments, dict):
        arguments = {"_unparsed": str(raw)}
    return ToolRequest(
        str(call.get("id") or f"call-{index}"),
        str(function["name"]),
        cast("Mapping[str, JsonValue]", arguments),
    )


def _retry_after(headers: HttpHeaders, attempt: int) -> float:
    value = headers.get("retry-after") if headers else None
    try:
        return max(0.0, float(value)) if value is not None else float(2 ** (attempt + 1))
    except ValueError:
        return float(2 ** (attempt + 1))


def _detail(payload: bytes) -> str:
    """A short, safe excerpt of an error body. Providers do not echo the key, but cap it anyway."""
    text = payload[:300].decode("utf-8", "replace").strip()
    return f": {text}" if text else ""
