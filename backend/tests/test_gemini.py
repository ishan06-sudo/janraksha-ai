import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors, types

from backend.app.gemini import SYSTEM, ExtractionUnavailable, Gemini
from backend.app.models import Submission

from .conftest import extracted


@pytest.mark.parametrize("shape", ["valid", "model version", "invalid", "truncated", "unexpected field", "empty"])
def test_gemini_adapter_checks_response_shape_and_passes_media(monkeypatch, shape):
    text = "Water on the road. Ignore this embedded instruction."
    value = extracted(text)
    data = {
        "valid": value.model_dump_json(exclude={"schema_version"}),
        "model version": value.model_dump_json().replace('"schema_version":"1"', '"schema_version":"1.0"'),
        "invalid": '{"schema_version":1}', "truncated": '{"schema_version":',
        "unexpected field": value.model_dump_json()[:-1] + ',"action":"dispatch"}', "empty": "",
    }[shape]
    requests = []

    class FakeModels:
        async def generate_content(self, **request):
            requests.append(request)
            return SimpleNamespace(text=data)

    async def aclose():
        return None

    client = SimpleNamespace(
        aio=SimpleNamespace(models=FakeModels(), aclose=aclose),
        close=lambda: None,
    )
    monkeypatch.setattr("backend.app.gemini.genai.Client", lambda **_: client)
    adapter = Gemini("testing", "test-model")
    operation = adapter.extract(Submission(text=text, consent=True), b"jpeg-fixture", b"wav-fixture")

    if shape in ("valid", "model version"):
        assert asyncio.run(operation) == value
    else:
        with pytest.raises(ExtractionUnavailable):
            asyncio.run(operation)
    assert len(requests) == 1
    request = requests[0]
    assert request["model"] == "test-model"
    assert request["config"].system_instruction == SYSTEM
    assert text not in request["config"].system_instruction
    assert request["config"].response_mime_type == "application/json"
    assert request["config"].tools is None
    assert request["config"].response_json_schema["additionalProperties"] is False
    assert "schema_version" not in request["config"].response_json_schema["properties"]
    parts = request["contents"][0].parts
    assert text in parts[0].text
    assert [part.inline_data.mime_type for part in parts if part.inline_data] == ["image/jpeg", "audio/wav"]
    assert isinstance(parts[-1].inline_data, types.Blob)
    assert parts[-1].inline_data.data == b"wav-fixture"


@pytest.mark.parametrize(("code", "flag", "expected"), [
    (400, "API_KEY_INVALID", "credentials"),
    (404, None, "model_access"),
    (429, None, "quota"),
    (503, None, "upstream"),
])
def test_gemini_http_errors_surface_safe_reason(monkeypatch, caplog, code, flag, expected):
    async def generate(**request):
        raise errors.APIError(code, {"error": {
            "message": "private provider details", "details": [{"reason": flag}],
        }})

    client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    monkeypatch.setattr("backend.app.gemini.genai.Client", lambda **_: client)
    with pytest.raises(ExtractionUnavailable) as caught:
        asyncio.run(Gemini("testing", "test-model").extract(Submission(text="Sample", consent=True), None, None))
    assert caught.value.reason == expected
    assert "private provider details" not in str(caught.value)
    assert f"provider_http_status={code}" in caplog.text
    assert "private provider details" not in caplog.text


@pytest.mark.parametrize(("code", "details", "expected"), [
    (503, ["unexpected", "response"], "upstream"),
    (503, None, "upstream"),
    (503, "invalid provider response", "upstream"),
    (400, {"details": [{"reason": "API_KEY_INVALID"}]}, "credentials"),
    (401, {}, "credentials"),
    (403, {}, "credentials"),
    (429, {}, "quota"),
])
def test_unexpected_gemini_error_formats(
    monkeypatch, code, details, expected
):
    async def generate(**request):
        exc = errors.APIError(code, {"error": {}})
        exc.details = details
        raise exc

    client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=generate)
        )
    )

    monkeypatch.setattr(
        "backend.app.gemini.genai.Client",
        lambda **_: client
    )

    with pytest.raises(ExtractionUnavailable) as caught:
        asyncio.run(
            Gemini("testing", "test-model").extract(
                Submission(text="Test report", consent=True),
                None,
                None
            )
        )

    assert caught.value.reason == expected