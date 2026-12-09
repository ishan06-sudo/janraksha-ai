import asyncio
import json
from pathlib import Path
from typing import Protocol

from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from .models import Extraction, Submission

SYSTEM = Path(__file__).with_name("extraction_prompt.txt").read_text(encoding="utf-8")


class ExtractionUnavailable(Exception):
    """The external provider did not return a usable extraction."""


class AIProvider(Protocol):
    model: str
    async def extract(self, report: Submission, image: bytes | None, audio: bytes | None) -> Extraction: ...


class Gemini:
    def __init__(self, key: str, model: str):
        self.model = model
        self.client = genai.Client(
            api_key=key, vertexai=False,
            http_options=types.HttpOptions(
                timeout=14000, retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    async def close(self) -> None:
        await self.client.aio.aclose()
        self.client.close()

    async def extract(self, report: Submission, image: bytes | None, audio: bytes | None) -> Extraction:
        parts = [types.Part.from_text(text=json.dumps({
            "report-text": report.text, "user_location_hint": report.location,
            "language_hint": report.language, "warning_area_hint": report.warning_area,
            "warning_date_hint": report.warning_date,
        }, ensure_ascii=False))]
        if image:
            parts.append(types.Part.from_text(text="The next attachment is image-1."))
            parts.append(types.Part.from_bytes(data=image, mime_type="image/jpeg"))
        if audio:
            parts.append(types.Part.from_text(text="The next attachment is audio-1."))
            parts.append(types.Part.from_bytes(data=audio, mime_type="audio/wav"))
        schema = Extraction.model_json_schema()
        # Fixed-length tuples use prefixItems, outside the Gemini schema subset.
        schema["properties"]["conflicting_claims"]["items"] = {
            "type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2,
        }
        try:
            async with asyncio.timeout(16):
                response = await self.client.aio.models.generate_content(
                    model=self.model,
                    contents=[types.Content(role="user", parts=parts)],
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM, max_output_tokens=4400, temperature=0.1,
                        response_mime_type="application/json", response_json_schema=schema,
                        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
                    ),
                )
            if not response.text or len(response.text) > 35000:
                raise ExtractionUnavailable()
            return Extraction.model_validate_json(response.text)
        except (errors.APIError, OSError, ValueError, ValidationError, TimeoutError) as exc:
            raise ExtractionUnavailable() from exc
