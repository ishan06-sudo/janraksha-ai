from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.models import Claim, Extraction, Submission


def extracted(text: str, **overrides: object) -> Extraction:
    return Extraction(
        schema_version="1", incident_category="flood", original_language="Hinglish",
        normalized_summary="The report describes an uncertain hazard.",
        transcript=None, image_observations=[], reported_location=None, location_precision="unknown",
        reported_event_time=None, reported_people_affected=None,
        reported_assistance_requirements=[], reported_danger_signals=[],
        extracted_claims=[Claim(kind="person", statement="Two people may be stranded.", source_id="report-text",
                                excerpt=text[:360], warning_category=None)],
        conflicting_claims=[], missing_information=[], clarification_questions=[],
    ).model_copy(update=overrides)


class FixtureGemini:
    model = "test-fixture"

    async def extract(self, report: Submission, image: bytes | None, audio: bytes | None) -> Extraction:
        return extracted(report.text or "No text used")


@pytest.fixture()
def client(tmp_path) -> Iterator[TestClient]:
    settings = Settings(local_db=tmp_path / "local.db", live_alerts=False, session_secret="isolated-test-session")
    with TestClient(create_app(settings, provider=FixtureGemini())) as instance:
        yield instance
