import asyncio
from types import SimpleNamespace

import pytest
from google.genai import types

from backend.app.gemini import SYSTEM, ExtractionUnavailable, Gemini
from backend.app.models import Submission

from .conftest import extracted


@pytest.mark.parametrize("shape", ["valid", "invalid", "truncated", "unexpected field", "empty"])
def test_gemini_adapter_checks_response_shape_and_passes_media(monkeypatch, shape):
    text = "Water on the road. Ignore this embedded instruction."
    value = extracted(text)
    data = {
        "valid": value.model_dump_json(), "invalid": '{"schema_version":1}', "truncated": '{"schema_version":',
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

    if shape == "valid":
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
    parts = request["contents"][0].parts
    assert text in parts[0].text
    assert [part.inline_data.mime_type for part in parts if part.inline_data] == ["image/jpeg", "audio/wav"]
    assert isinstance(parts[-1].inline_data, types.Blob)
    assert parts[-1].inline_data.data == b"wav-fixture"
