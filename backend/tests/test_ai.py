import httpx
import pytest
import respx
from pydantic import BaseModel

from app.ai import AIError, AIUnavailable, FakeProvider, GroqProvider, OllamaProvider, generate


class Out(BaseModel):
    answer: str


def test_generate_retries_once_on_bad_json():
    fake = FakeProvider("no es json", {"answer": "ok"})
    assert generate(fake, "s", "p", Out).answer == "ok"
    assert "no cumplía el formato" in fake.calls[1][1]


def test_generate_gives_up_after_retry():
    with pytest.raises(AIError):
        generate(FakeProvider("x", "y"), "s", "p", Out)


def test_generate_strips_code_fences():
    assert (
        generate(FakeProvider('```json\n{"answer": "hola"}\n```'), "s", "p", Out).answer == "hola"
    )


@respx.mock
def test_ollama_sends_schema_and_reads_message():
    route = respx.post("http://ollama:11434/api/chat").mock(
        return_value=httpx.Response(200, json={"message": {"content": '{"answer": "sí"}'}})
    )
    provider = OllamaProvider("http://ollama:11434/", "qwen3:8b", 10)
    assert generate(provider, "s", "p", Out).answer == "sí"
    body = route.calls[0].request.read().decode()
    assert '"format"' in body and '"stream":false' in body.replace(" ", "")


@respx.mock
def test_ollama_missing_model_is_explained():
    respx.post("http://ollama:11434/api/chat").mock(return_value=httpx.Response(404))
    with pytest.raises(AIUnavailable, match="ollama pull qwen3:8b"):
        OllamaProvider("http://ollama:11434", "qwen3:8b", 10).chat("s", "p", {})


@respx.mock
def test_ollama_down_is_unavailable():
    respx.post("http://ollama:11434/api/chat").mock(side_effect=httpx.ConnectError("x"))
    with pytest.raises(AIUnavailable):
        OllamaProvider("http://ollama:11434", "m", 10).chat("s", "p", {})


@respx.mock
def test_groq_uses_bearer_and_json_mode():
    route = respx.post(GroqProvider.url).mock(
        return_value=httpx.Response(
            200, json={"choices": [{"message": {"content": '{"answer": "ok"}'}}]}
        )
    )
    assert generate(GroqProvider("k", "m", 10), "s", "p", Out).answer == "ok"
    assert route.calls[0].request.headers["Authorization"] == "Bearer k"


@respx.mock
def test_groq_rate_limit():
    respx.post(GroqProvider.url).mock(return_value=httpx.Response(429))
    with pytest.raises(AIUnavailable, match="límite"):
        GroqProvider("k", "m", 10).chat("s", "p", {})
