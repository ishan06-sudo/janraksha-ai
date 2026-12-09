import asyncio
import re
from datetime import UTC, datetime
from time import monotonic
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, ParseError

import httpx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from .models import Feed, FeedAlert, WarningCategory

SOURCE = "https://sachet.ndma.gov.in"
RSS = SOURCE + "/cap_public_website/rss/rss_india.xml"
CAP_PATH = "/cap_public_website/FetchXMLFile"
CAP = "{urn:oasis:names:tc:emergency:cap:1.2}"
CATEGORY: dict[str, WarningCategory] = {
    "flood": "flood", "flooding": "flood", "flash flood": "flood",
    "cyclone": "severe_weather", "cyclonic storm": "severe_weather",
    "severe weather": "severe_weather", "thunderstorm": "severe_weather",
    "forest fire": "fire", "fire": "fire", "wildfire": "fire",
}


def parse_xml(raw: bytes) -> Element:
    return ElementTree.fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)


def rss_ids(raw: bytes) -> list[str]:
    root = parse_xml(raw)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Unexpected RSS format")
    items = root.findall("channel/item")
    ids: dict[str, bool] = {}
    for item in items:
        url = urlsplit(item.findtext("link", ""))
        match = re.fullmatch(r"identifier=([0-9]{5,32})", url.query)
        official = (url.scheme in ("http", "https") and url.netloc == "sachet.ndma.gov.in") or (
            not url.netloc and not url.scheme
        )
        # Extract IDs from known link forms; actual requests always use fixed HTTPS.
        if official and url.path == CAP_PATH and match:
            metadata = " ".join((item.findtext("title", ""), item.findtext("description", "")))
            area = re.search(r"\b(?:Odisha|Orissa|Bhubaneswar|Khordha|Khurda)\b|ଓଡ଼ିଶା|ଖୋର୍ଦ୍ଧା", metadata, re.I)
            ids[match[1]] = ids.get(match[1], False) or bool(area)
    if items and not ids:
        raise ValueError("RSS entries contain no recognized SACHET documents")
    # Prefer a few Odisha entries locally while still checking the latest national notices.
    regional = [key for key, matches in ids.items() if matches][:5]
    return list(dict.fromkeys([*regional, *ids]))


def parse_cap(raw: bytes, identifier: str, now: datetime) -> list[FeedAlert]:
    root = parse_xml(raw)
    find = root.findtext
    if root.tag != CAP + "alert":
        raise ValueError("Unexpected CAP format")
    if (
        find(CAP + "status") != "Actual" or find(CAP + "scope") != "Public"
        or find(CAP + "msgType") not in ("Alert", "Update")
    ):
        return []
    alerts: list[FeedAlert] = []
    for info in root.findall(CAP + "info")[:8]:
        headline = info.findtext(CAP + "headline", "").strip()
        authority = info.findtext(CAP + "senderName") or find(CAP + "sender", "")
        severity = info.findtext(CAP + "severity", "Unknown")
        effective = info.findtext(CAP + "effective") or find(CAP + "sent")
        expires = info.findtext(CAP + "expires")
        if not (headline and authority and effective and expires) or re.search(r"\btest alert\b", headline, re.I):
            continue
        try:
            start, end = datetime.fromisoformat(effective), datetime.fromisoformat(expires)
        except ValueError:
            continue
        if start.utcoffset() is None or end.utcoffset() is None or not start <= now < end:
            continue
        for area in info.findall(CAP + "area")[:16]:
            name = area.findtext(CAP + "areaDesc", "").strip()
            if name:
                alerts.append(FeedAlert(
                    external_id=identifier, authority=authority[:160], headline=headline[:300],
                    category=CATEGORY.get(info.findtext(CAP + "event", "").strip().casefold()),
                    area=name[:160], severity=severity[:30], effective=start, expires=end,
                    url=f"{SOURCE}{CAP_PATH}?identifier={identifier}", retrieved_at=now,
                ))
    return alerts


XML_FAILURES = (httpx.HTTPError, ValueError, TimeoutError, ParseError, DefusedXmlException)


class Sachet:
    def __init__(self, enabled: bool, client: httpx.AsyncClient):
        self.enabled = enabled
        self.client = client
        self.lock = asyncio.Lock()
        self.next_check = 0.0
        self.snapshot = Feed(state="unavailable" if enabled else "disabled", checked_at=None, alerts=[])
        self.etags: dict[str, tuple[str, bytes]] = {}

    def current_view(self) -> Feed:
        now = datetime.now(UTC)
        return self.snapshot.model_copy(update={
            "alerts": [item for item in self.snapshot.alerts if item.effective <= now < item.expires],
        })

    async def get_xml(self, url: str) -> bytes:
        existing = self.etags.get(url)
        headers = {"If-None-Match": existing[0]} if existing else {}
        async with self.client.stream("GET", url, headers=headers) as response:
            if response.status_code == 304 and existing:
                return existing[1]
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=8192):
                data.extend(chunk)
                if len(data) > 512_000:
                    raise ValueError("Feed too large")
            raw = bytes(data)
            if etag := response.headers.get("etag"):
                if len(self.etags) >= 32 and url not in self.etags:
                    self.etags.pop(next(iter(self.etags)))
                self.etags[url] = (etag, raw)
            return raw

    async def get(self) -> Feed:
        if not self.enabled or monotonic() < self.next_check:
            return self.current_view()
        async with self.lock:
            if monotonic() < self.next_check:
                return self.current_view()
            now = datetime.now(UTC)
            try:
                async with asyncio.timeout(11):
                    ids = rss_ids(await self.get_xml(RSS))[:12]
                    docs = await asyncio.gather(*(
                        self.get_xml(f"{SOURCE}{CAP_PATH}?identifier={item}") for item in ids
                    ), return_exceptions=True)
                records: dict[tuple[str, str, str, str], FeedAlert] = {}
                revised: set[tuple[str, str]] = set()
                failures: list[BaseException] = []
                for identifier, document in zip(ids, docs, strict=True):
                    if not isinstance(document, bytes):
                        failures.append(document)
                        continue
                    try:
                        root = parse_xml(document)
                        alerts = parse_cap(document, identifier, now)
                    except XML_FAILURES as exc:
                        failures.append(exc)
                        continue
                    sender = root.findtext(CAP + "sender", "")
                    if sender and root.findtext(CAP + "status") == "Actual" and root.findtext(CAP + "scope") == "Public":
                        if root.findtext(CAP + "msgType") in ("Update", "Cancel"):
                            for entry in root.findtext(CAP + "references", "").split():
                                fields = entry.split(",")
                                if len(fields) == 3 and fields[0] == sender:
                                    revised.add((sender, fields[1]))
                    source_id = root.findtext(CAP + "identifier") or identifier
                    for alert in alerts:
                        records.setdefault((sender, source_id, alert.area, alert.headline), alert)
                if ids and len(failures) == len(ids):
                    raise failures[0]
                active = [alert for key, alert in records.items() if (key[0], key[1]) not in revised]
                self.snapshot = Feed(
                    state="partial" if failures else "available", checked_at=now, attempted_at=now,
                    issue="partial" if failures else None, alerts=active[:30],
                )
                self.next_check = monotonic() + (60 if failures else 300)
            except XML_FAILURES as exc:
                cached = self.snapshot.checked_at
                recent = cached and (now - cached).total_seconds() <= 1800
                self.snapshot = Feed(
                    state="stale" if recent else "unavailable", checked_at=cached,
                    attempted_at=now,
                    issue="network" if isinstance(exc, (httpx.TransportError, TimeoutError))
                    else "upstream" if isinstance(exc, httpx.HTTPStatusError) else "format",
                    alerts=[item for item in self.snapshot.alerts if item.expires > now] if recent else [],
                )
                self.next_check = monotonic() + 60
            return self.current_view()
