from datetime import UTC, datetime, timedelta

import httpx
import pytest
from defusedxml.common import DTDForbidden
from fastapi.testclient import TestClient

from backend.app.alerts import CAP_PATH, RSS, SOURCE, parse_cap, rss_ids
from backend.app.config import Settings
from backend.app.decision import IST, analyze, priority
from backend.app.main import create_app
from backend.app.models import Claim, Feed, FeedAlert, Submission

from .conftest import extracted

NOW = datetime.now(UTC)
DAY = NOW.astimezone(IST).date().isoformat()
CAP_ID = "123451"
CAP_ALERT = FeedAlert(
    external_id=CAP_ID, authority="Synthetic Authority", headline="Fictional flood warning",
    category="flood", area="Daya Nagar, Odisha", severity="Severe",
    effective=NOW - timedelta(hours=1), expires=NOW + timedelta(hours=1),
    url=f"{SOURCE}{CAP_PATH}?identifier={CAP_ID}", retrieved_at=NOW,
)


def cap_xml(status="Actual", kind="Alert", expires=None, identifier=CAP_ID, references="") -> bytes:
    end = expires or (NOW + timedelta(hours=1)).isoformat()
    return f"""<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
      <identifier>{identifier}</identifier><status>{status}</status><scope>Public</scope><msgType>{kind}</msgType>
      <sender>test-authority</sender><sent>{(NOW - timedelta(hours=1)).isoformat()}</sent>
      <references>{references}</references>
      <info><headline>Fictional flood warning</headline><event>Flood</event><severity>Severe</severity>
      <expires>{end}</expires><area><areaDesc>Daya Nagar, Odisha</areaDesc></area></info>
    </alert>""".encode()


def rss_xml(*ids: str) -> bytes:
    items = "".join(f"<item><link>{SOURCE}{CAP_PATH}?identifier={value}</link></item>" for value in ids)
    return f"<rss><channel>{items}</channel></rss>".encode()


@pytest.mark.parametrize("text,level", [
    ("Two people trapped and water is rising.", "P0"),
    ("Paani badh raha hai", "P1"),
    ("तीन लोग फंसे हुए हैं", "P0"),
    ("ପାଣି ବଢ଼ୁଛି", "P1"),
    ("তিনজন আটকে পড়ে আছে", "P0"),
    ("Someone is unconscious.", "P0"),
    ("The power line is a live wire.", "P1"),
    ("The live wire shocked a pedestrian.", "P0"),
    ("A house is on fire.", "P0"),
    ("No one is trapped. The street is flooded.", "UNKNOWN"),
    ("No one is trapped, but the water is rising.", "P1"),
    ("Cyclonic winds are reported.", "UNKNOWN"),
    ("There might be smoke in the distance.", "UNKNOWN"),
    ("The road is blocked.", "UNKNOWN"),
    ("I heard a loud noise.", "UNKNOWN"),
    ("Has anyone seen the bus?", "UNKNOWN"),
    ("স্কুল বন্ধ আছে", "UNKNOWN"),
    ("Bridge inspection requested.", "UNKNOWN"),
])
def test_deterministic_outage_priority(text, level):
    assert priority(Submission(text=text, consent=True), None, "incident")[0] == level


@pytest.mark.parametrize("change,state,expected", [
    ({}, "available", True),
    ({"warning_area": "Daya"}, "available", False),
    ({"warning_area": "A different district"}, "available", False),
    ({"warning_date": "2025-01-01"}, "available", False),
    ({"warning_date": ""}, "available", False),
    ({}, "unavailable", False),
    ({}, "stale", False),
    ({}, "disabled", False),
])
def test_exact_area_and_time_warn_only(change, state, expected):
    text = "Flood warning issued. Two people are trapped."
    report = Submission.model_validate({
        "text": text, "warning_area": CAP_ALERT.area, "warning_date": DAY, "consent": True, **change,
    })
    extraction = extracted(text, extracted_claims=[
        Claim(kind="area_warning", statement="The forward says a flood warning was issued.",
              excerpt="Flood warning issued", source_id="report-text", warning_category="flood"),
        Claim(kind="person", statement="Two people are trapped.", excerpt="Two people are trapped",
              source_id="report-text", warning_category=None),
    ])
    result = analyze("test", 1, NOW, "forward", report, extraction, "mock", Feed(
        state=state, checked_at=NOW, alerts=[CAP_ALERT],
    ))
    assert [item.state for item in result.evidence[:2]] == ["UNVERIFIED"] * 2
    assert result.feed_state == state
    assert any(item.state == "OFFICIALLY_CORROBORATED" for item in result.evidence) == expected
    assert bool(result.warnings) == expected


def test_hallucinated_reference_and_conflict_stay_unverified():
    text = "The street is flooded."
    value = extracted(text, extracted_claims=[
        Claim(kind="person", statement="Nine people need help", source_id="image-1",
              excerpt="Nine people", warning_category=None),
        Claim(kind="area_warning", statement="A flood warning allegedly exists", source_id="report-text",
              excerpt="The street", warning_category="flood"),
    ], conflicting_claims=[("The street", "Nine people")])
    report = Submission(text=text, warning_area=CAP_ALERT.area, warning_date=DAY, consent=True)
    result = analyze("test", 1, NOW, "incident", report, value, "mock", Feed(
        state="available", checked_at=NOW, alerts=[CAP_ALERT],
    ))
    assert result.evidence[0].source_id == "unlinked"
    assert result.evidence[0].excerpt == ""
    assert result.evidence[0].state == "UNVERIFIED"
    assert not result.conflicts
    assert not result.warnings


def test_current_area_warning_is_separate_from_a_person_report():
    text = "Two people may be stranded."
    report = Submission(text=text, location=CAP_ALERT.area, consent=True)
    result = analyze("test", 1, NOW, "incident", report, extracted(text), "fixture", Feed(
        state="available", checked_at=NOW, alerts=[CAP_ALERT],
    ))
    assert result.evidence[0].state == "UNVERIFIED"
    assert result.evidence[1].state == "OFFICIALLY_CORROBORATED"
    assert result.warnings == [CAP_ALERT]


@pytest.mark.parametrize("state,expected", [("available", "OFFICIALLY_CORROBORATED"), ("partial", "UNVERIFIED")])
def test_flood_report_can_find_bhubaneswars_district_warning(state, expected):
    report = Submission(text="Heavy rain caused waterlogging near Patia Square, Bhubaneswar.", consent=True)
    warning = CAP_ALERT.model_copy(update={"area": "Khordha, Odisha"})
    result = analyze("test", 1, NOW, "incident", report, None, None, Feed(
        state=state, checked_at=NOW, alerts=[warning],
    ))
    assert result.location == "Patia Square, Bhubaneswar"
    assert result.warnings == [warning]
    assert result.evidence[0].state == "USER_REPORTED"
    assert result.evidence[-1].state == expected


@pytest.mark.parametrize("flag", ["Actual", "Test", "Exercise", "Draft"])
def test_cap_accepts_actual_public_active_only(flag):
    assert bool(parse_cap(cap_xml(status=flag), CAP_ID, NOW)) == (flag == "Actual")


def test_expired_and_cancelled_cap_and_xml_entity():
    assert not parse_cap(cap_xml(expires=(NOW - timedelta(minutes=1)).isoformat()), CAP_ID, NOW)
    assert not parse_cap(cap_xml(kind="Cancel"), CAP_ID, NOW)
    with pytest.raises(DTDForbidden):
        rss_ids(b'<!DOCTYPE rss [<!ENTITY invalid SYSTEM "urn:fixture">]><rss><channel/></rss>')


def test_rss_accepts_relative_documents_and_upgrades_legacy_scheme():
    xml = b"""<rss><channel>
      <item><link>/cap_public_website/FetchXMLFile?identifier=123451</link></item>
      <item><link>http://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=123452</link></item>
      <item><link>//outside.example/cap_public_website/FetchXMLFile?identifier=123453</link></item>
    </channel></rss>"""
    assert rss_ids(xml) == ["123451", "123452"]


def test_feed_fetches_only_allowlisted_links_and_drops_cancelled_entries(tmp_path):
    called = []
    fake = rss_xml(CAP_ID, "123452").replace(b"</channel>", (
        b"<item><link>https://example.invalid/cap_public_website/FetchXMLFile?identifier=98888</link></item></channel>"
    ))

    def fetch(request):
        called.append(str(request.url))
        if str(request.url) == RSS:
            return httpx.Response(200, content=fake)
        if request.url.params["identifier"] == "123452":
            return httpx.Response(200, content=cap_xml(kind="Cancel", identifier="123452",
                                                        references=f"test-authority,{CAP_ID},date"))
        return httpx.Response(200, content=cap_xml())

    with TestClient(create_app(Settings(local_db=tmp_path / "alerts.db"), alert_transport=httpx.MockTransport(fetch))) as client:
        response = client.get("/api/v1/official-alerts").json()
        assert response["state"] == "available"
        assert response["alerts"] == []
        assert len(called) == 3
        assert all(url.startswith(SOURCE) for url in called)
        assert client.get("/api/v1/official-alerts").json() == response
        assert len(called) == 3


def test_conditional_refresh_and_stale_snapshot(tmp_path):
    responses = ["fresh"]

    def fetch(request):
        if responses[-1] == "down":
            return httpx.Response(503)
        if responses[-1] == "fresh":
            body = rss_xml(CAP_ID) if str(request.url) == RSS else cap_xml()
            return httpx.Response(200, content=body, headers={"etag": '"fixture-e1"'})
        assert request.headers["if-none-match"] == '"fixture-e1"'
        return httpx.Response(304)

    app = create_app(Settings(local_db=tmp_path / "etag.db"), alert_transport=httpx.MockTransport(fetch))
    with TestClient(app) as client:
        assert client.get("/api/v1/official-alerts").json()["state"] == "available"
        app.state.flow.alerts.next_check = 0
        responses.append("unchanged")
        assert client.get("/api/v1/official-alerts").json()["state"] == "available"
        app.state.flow.alerts.next_check = 0
        responses.append("down")
        assert client.get("/api/v1/official-alerts").json()["state"] == "stale"


def test_feed_keeps_valid_cap_and_marks_partial_when_another_document_fails(tmp_path):
    def fetch(request):
        if str(request.url) == RSS:
            return httpx.Response(200, content=rss_xml(CAP_ID, "123452"))
        if request.url.params["identifier"] == "123452":
            return httpx.Response(503)
        return httpx.Response(200, content=cap_xml(kind="Update"))

    with TestClient(create_app(Settings(local_db=tmp_path / "partial.db"), alert_transport=httpx.MockTransport(fetch))) as client:
        payload = client.get("/api/v1/official-alerts").json()
        assert payload["state"] == "partial"
        assert payload["issue"] == "partial"
        assert payload["checked_at"]
        assert [item["external_id"] for item in payload["alerts"]] == [CAP_ID]


def test_rendered_ndma_index_keeps_cap_documents_as_the_source(tmp_path):
    rendered = f"""<html><body><a href="{RSS}">Official index</a>
    <div>CAP Integrated Alert System Warning Updates</div>
    <a href="https://example.invalid{CAP_PATH}?identifier=123452">Ignore this link</a>
    <a href="{SOURCE}{CAP_PATH}?identifier={CAP_ID}">Different text from the XML</a>
    </body></html>""".encode()

    def fetch(request):
        assert request.url.host == "sachet.ndma.gov.in"
        if str(request.url) == RSS:
            assert "application/rss+xml" in request.headers["accept"]
            return httpx.Response(200, content=rendered, headers={"content-type": "text/html"})
        assert request.url.params["identifier"] == CAP_ID
        return httpx.Response(200, content=cap_xml().replace(b"<event>Flood</event>",
                                                              b"<event>Thunderstorm with Lightning</event>"))

    with TestClient(create_app(Settings(local_db=tmp_path / "rendered.db"), alert_transport=httpx.MockTransport(fetch))) as client:
        payload = client.get("/api/v1/official-alerts").json()
        assert payload["state"] == "available"
        assert payload["alerts"][0]["category"] == "severe_weather"
        assert payload["alerts"][0]["headline"] != "Different text from the XML"


def test_generic_html_page_is_rejected():
    with pytest.raises(ValueError, match="Unrecognized SACHET"):
        rss_ids(b"<html><body>Service unavailable</body></html>")

@pytest.mark.parametrize(
    ("count", "expected_state"),
    [
        (1, "available"),
        (12, "available"),
        (13, "partial"),
        (20, "partial"),
    ],
)
def test_bounded_feed_coverage(
    tmp_path, count, expected_state
):
    ids = [
        str(123450 + i)
        for i in range(count)
    ]

    fetched = []

    def fetch(request):
        if str(request.url) == RSS:
            return httpx.Response(
                200, content=rss_xml(*ids)
            )

        identifier = request.url.params["identifier"]
        fetched.append(identifier)

        return httpx.Response(
            200,
            content=cap_xml(identifier=identifier),
        )

    app = create_app(
        Settings(local_db=tmp_path / "coverage.db"),
        alert_transport=httpx.MockTransport(fetch),
    )

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/official-alerts"
        )

        assert response.status_code == 200

        payload = response.json()

        assert payload["state"] == expected_state
        assert len(fetched) == min(count, 12)

        if count > 12:
            assert payload["issue"] == "partial"