import asyncio
import json
import logging
from pathlib import Path
from time import monotonic
from typing import Protocol

import httpx
from google import genai
from google.genai import errors, types

from .models import Extraction, GeminiIssue, Submission

SYSTEM = Path(__file__).with_name("extraction_prompt.txt").read_text(encoding="utf-8")
LOG = logging.getLogger("uvicorn.error")
RETRYABLE = [500, 502, 503, 504]


class ExtractionUnavailable(Exception):
    """The external provider did not return a usable extraction."""

    def __init__(self, reason: GeminiIssue = "invalid_response"):
        self.reason = reason
        super().__init__(reason)


class AIProvider(Protocol):
    model: str
    async def extract(self, report: Submission, image: bytes | None, audio: bytes | None) -> Extraction: ...


class Gemini:
    def __init__(self, key: str, model: str):
        self.model = model
        self.client = genai.Client(
            api_key=key, vertexai=False,
            http_options=types.HttpOptions(
                timeout=15000,
                retry_options=types.HttpRetryOptions(
                    attempts=3, initial_delay=0.6, max_delay=1.8, http_status_codes=RETRYABLE,
                ),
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
        schema["properties"].pop("schema_version")
        schema["required"].remove("schema_version")
        # Fixed-length tuples use prefixItems, outside the Gemini schema subset.
        schema["properties"]["conflicting_claims"]["items"] = {
            "type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2,
        }
        started = monotonic()

        def unavailable(reason: GeminiIssue, http_status: int | None = None) -> ExtractionUnavailable:
            LOG.warning("gemini_extract_failed reason=%s provider_http_status=%s elapsed_ms=%d",
                        reason, http_status or "none", (monotonic() - started) * 1000)
            return ExtractionUnavailable(reason)

        try:
            async with asyncio.timeout(29):
                response = await self.client.aio.models.generate_content(
                    model=self.model,
                    contents=[types.Content(role="user", parts=parts)],
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM, max_output_tokens=4400,
                        response_mime_type="application/json", response_json_schema=schema,
                    ),
                )
            if not response.text or len(response.text) > 35000:
                raise unavailable("invalid_response")
            payload = json.loads(response.text)
            if not isinstance(payload, dict):
                raise unavailable("invalid_response")
            # The server chooses its schema version. A model-generated marker
            # must never decide whether an otherwise valid report is displayed.
            payload["schema_version"] = "1"
            return Extraction.model_validate_json(json.dumps(payload))
        except errors.APIError as exc:
            # Google can send API_KEY_INVALID with HTTP 400. Never expose the
            # provider body or request, which may contain private report data.
            details = exc.details
            if not isinstance(details, dict):
                details = {}
            error = details.get("error", details)
            entries = error.get("details", []) if isinstance(error, dict) else []
            flags = [entry.get("reason") for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []
            if exc.code in (401, 403) or "API_KEY_INVALID" in flags:
                reason: GeminiIssue = "credentials"
            elif exc.code == 404:
                reason = "model_access"
            elif exc.code == 429:
                reason = "quota"
            elif exc.code == 400:
                reason = "request_rejected"
            else:
                reason = "upstream"
            raise unavailable(reason, exc.code) from None
        except (httpx.TimeoutException, TimeoutError):
            raise unavailable("timeout") from None
        except (httpx.TransportError, OSError):
            raise unavailable("connection") from None
        except ValueError:
            raise unavailable("invalid_response") from None
