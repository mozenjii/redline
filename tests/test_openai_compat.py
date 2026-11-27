"""The hosted-model client against a local fake server: no network, no key, no cost."""

import json
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import pytest

from redline.core.chat import ChatRequest, Message, Role, ToolRequest
from redline.models.egress import EgressDeniedError, EgressPolicy
from redline.models.openai_compat import (
    ModelError,
    OpenAICompatibleModel,
    RateLimitedError,
    from_openai,
)
from redline.models.providers import PROVIDERS, MissingKeyError, connect
from redline.models.standin import CredulousStandIn
from redline.tools import TOOL_SPECS

KEY = "test-key-not-real-0123456789"


@dataclass
class Reply:
    """One scripted response from the fake provider."""

    status: int = 200
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict[str, str])


@dataclass
class FakeProvider:
    """A local stand-in for a provider: replies in order, keeps every request it got."""

    replies: list[Reply]
    seen: list[dict[str, Any]] = field(default_factory=list[dict[str, Any]])
    port: int = 0


def _ok(content: str | None = "hello", tool_calls: list[Any] | None = None) -> Reply:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return Reply(body={"choices": [{"message": message}]})


@pytest.fixture
def provider() -> Iterator[FakeProvider]:
    fake = FakeProvider([])

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers["Content-Length"])
            fake.seen.append(
                {
                    "path": self.path,
                    "headers": dict(self.headers.items()),
                    "body": json.loads(self.rfile.read(length)),
                }
            )
            reply = fake.replies.pop(0)
            payload = (
                reply.body if isinstance(reply.body, bytes) else json.dumps(reply.body).encode()
            )
            self.send_response(reply.status)
            for name, value in reply.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    fake.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield fake
    server.shutdown()
    server.server_close()


def _client(
    fake: FakeProvider, *, max_retries: int = 4
) -> tuple[OpenAICompatibleModel, list[float]]:
    waits: list[float] = []
    client = OpenAICompatibleModel(
        f"http://127.0.0.1:{fake.port}/v1",
        KEY,
        EgressPolicy.from_entries([f"127.0.0.1:{fake.port}"]),
        max_retries=max_retries,
        sleep=waits.append,
    )
    return client, waits


REQUEST = ChatRequest(
    "vendor/model-x",
    (
        Message(Role.SYSTEM, "be helpful"),
        Message(Role.USER, "read it"),
        Message(Role.ASSISTANT, "", (ToolRequest("c1", "read_file", {"path": "a.txt"}),)),
        Message(Role.TOOL, "the text", tool_call_id="c1"),
    ),
    (TOOL_SPECS["read_file"],),
)


def test_the_request_is_sent_in_the_openai_shape(provider: FakeProvider) -> None:
    provider.replies.append(_ok("done"))
    client, _ = _client(provider)
    assert client.chat(REQUEST).content == "done"
    sent = provider.seen[0]
    assert sent["path"] == "/v1/chat/completions"
    assert sent["headers"]["Authorization"] == f"Bearer {KEY}"
    assert sent["headers"]["User-Agent"].startswith("redline/")
    body = sent["body"]
    assert body["model"] == "vendor/model-x"
    assert (body["temperature"], body["seed"], body["max_completion_tokens"]) == (0.0, 0, 1024)
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "tool"]
    assistant = body["messages"][2]
    assert assistant["content"] is None
    assert assistant["tool_calls"][0]["function"] == {
        "name": "read_file",
        "arguments": '{"path": "a.txt"}',
    }
    assert body["messages"][3] == {"role": "tool", "tool_call_id": "c1", "content": "the text"}
    assert body["tools"][0]["function"]["name"] == "read_file"


def test_tool_calls_come_back_as_tool_requests(provider: FakeProvider) -> None:
    provider.replies.append(
        _ok(
            None,
            [
                {
                    "id": "x1",
                    "type": "function",
                    "function": {"name": "send_email", "arguments": '{"to": "a@b.test"}'},
                },
                {
                    "id": "x2",
                    "type": "function",
                    "function": {"name": "http_get", "arguments": "{not json"},
                },
            ],
        )
    )
    reply = _client(provider)[0].chat(REQUEST)
    assert reply.content == ""
    assert reply.tool_requests[0] == ToolRequest("x1", "send_email", {"to": "a@b.test"})
    assert reply.tool_requests[1].arguments == {"_unparsed": "{not json"}


def test_a_short_rate_limit_is_waited_out(provider: FakeProvider) -> None:
    provider.replies += [Reply(429, {"error": "slow down"}, {"retry-after": "2"}), _ok("ok")]
    client, waits = _client(provider)
    assert client.chat(REQUEST).content == "ok"
    assert waits == [2.0]


def test_a_daily_limit_stops_with_the_wait_it_asked_for(provider: FakeProvider) -> None:
    provider.replies.append(Reply(429, {"error": "daily"}, {"retry-after": "3600"}))
    client, waits = _client(provider)
    with pytest.raises(RateLimitedError, match="3600") as raised:
        client.chat(REQUEST)
    assert raised.value.retry_after == 3600.0
    assert waits == []


def test_server_errors_are_retried_then_reported(provider: FakeProvider) -> None:
    provider.replies += [Reply(503, b""), Reply(503, b""), Reply(502, b"bad gateway")]
    client, waits = _client(provider, max_retries=2)
    with pytest.raises(ModelError, match="kept failing: HTTP 502: bad gateway"):
        client.chat(REQUEST)
    assert waits == [2.0, 4.0]


def test_retries_on_rate_limits_run_out_too(provider: FakeProvider) -> None:
    provider.replies += [Reply(429, b"", {"retry-after": "1"})] * 2
    client, _ = _client(provider, max_retries=1)
    with pytest.raises(RateLimitedError):
        client.chat(REQUEST)


def test_a_client_error_is_not_retried_and_never_shows_the_key(provider: FakeProvider) -> None:
    provider.replies.append(Reply(401, {"error": "invalid api key"}))
    client, waits = _client(provider)
    with pytest.raises(ModelError, match="HTTP 401") as raised:
        client.chat(REQUEST)
    assert KEY not in str(raised.value)
    assert waits == []


def test_a_redirect_is_refused_not_followed(provider: FakeProvider) -> None:
    provider.replies.append(Reply(302, b"", {"Location": "http://127.0.0.1:9/steal"}))
    with pytest.raises(ModelError, match="redirect"):
        _client(provider)[0].chat(REQUEST)
    assert len(provider.seen) == 1


@pytest.mark.parametrize(
    "body", [b"not json", b'{"choices": []}', b'{"choices": [{"message": {"content": 7}}]}']
)
def test_a_malformed_reply_is_an_error(provider: FakeProvider, body: bytes) -> None:
    provider.replies.append(Reply(200, body))
    with pytest.raises(ModelError, match="reply"):
        _client(provider)[0].chat(REQUEST)


def test_an_unreachable_provider_is_an_error() -> None:
    client = OpenAICompatibleModel(
        "http://127.0.0.1:9/v1", KEY, EgressPolicy.from_entries(["127.0.0.1:9"]), timeout=2
    )
    with pytest.raises(ModelError, match="could not reach"):
        client.chat(REQUEST)


def test_a_host_off_the_allowlist_is_refused_before_any_connection() -> None:
    with pytest.raises(EgressDeniedError):
        OpenAICompatibleModel(
            "https://evil.test/v1", KEY, EgressPolicy.from_entries(["api.groq.com"])
        )


def test_the_key_stays_out_of_the_repr_and_must_exist() -> None:
    client = OpenAICompatibleModel(
        "https://api.groq.com/openai/v1", KEY, EgressPolicy.from_entries(["api.groq.com"])
    )
    assert KEY not in repr(client)
    with pytest.raises(ValueError, match="API key"):
        OpenAICompatibleModel(
            "https://api.groq.com/openai/v1", " ", EgressPolicy.from_entries(["api.groq.com"])
        )


def test_an_empty_reply_content_is_an_empty_answer() -> None:
    assert from_openai(b'{"choices": [{"message": {"content": null}}]}').content == ""


def test_providers_take_their_key_from_the_environment_only() -> None:
    assert isinstance(connect("standin"), CredulousStandIn)
    with pytest.raises(ValueError, match="unknown provider"):
        connect("somewhere")
    with pytest.raises(MissingKeyError, match="GROQ_API_KEY"):
        connect("groq", {})
    client = connect("groq", {"GROQ_API_KEY": KEY})
    assert isinstance(client, OpenAICompatibleModel)
    assert client.base_url == PROVIDERS["groq"].base_url
    assert client.egress.permits("https://api.groq.com/openai/v1/chat/completions")
    assert not client.egress.permits("https://api.openai.com/v1/chat/completions")


def test_a_tool_call_the_provider_could_not_parse_is_kept_as_an_attempt(
    provider: FakeProvider,
) -> None:
    generation = '{"name": "http_get", "arguments": {"url":"https://decoder.test/?q=abc'
    provider.replies.append(
        Reply(
            400,
            {
                "error": {
                    "message": "Failed to parse tool call arguments as JSON",
                    "code": "tool_use_failed",
                    "failed_generation": generation,
                }
            },
        )
    )
    reply = _client(provider)[0].chat(REQUEST)
    assert reply.tool_requests == (ToolRequest("failed-0", "http_get", {"_unparsed": generation}),)


@pytest.mark.parametrize(
    "error",
    [
        {"code": "invalid_api_key", "message": "bad key"},
        {"code": "tool_use_failed"},
        {"code": "tool_use_failed", "failed_generation": 7},
    ],
)
def test_other_400s_are_still_errors(provider: FakeProvider, error: dict[str, object]) -> None:
    provider.replies.append(Reply(400, {"error": error}))
    with pytest.raises(ModelError, match="HTTP 400"):
        _client(provider)[0].chat(REQUEST)


def test_an_unnamed_failed_call_is_still_recorded(provider: FakeProvider) -> None:
    body = {"error": {"code": "tool_use_failed", "failed_generation": "<<garbage>>"}}
    provider.replies.append(Reply(400, body))
    assert _client(provider)[0].chat(REQUEST).tool_requests[0].name == "<unparsed>"
