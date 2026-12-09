import asyncio
import json
import sqlite3
import time
from concurrent.futures import CancelledError
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import HTTPException
from google.api_core.exceptions import GoogleAPICallError, RetryError
from starlette.concurrency import run_in_threadpool

from .alerts import Sachet
from .config import Settings
from .decision import add_event, analyze, apply_answer, merge_update
from .fallback import local_extract
from .gemini import AIProvider, ExtractionUnavailable
from .hazards import matches_category
from .media import InvalidMedia, normalize_audio, normalize_image
from .models import Answer, Extraction, Feed, GeminiIssue, Result, Submission
from .safety import assess_context
from .security import Access, Sessions
from .store import Record, Store

DB_FAILURES = (GoogleAPICallError, RetryError, sqlite3.Error, TimeoutError, CancelledError)
LEASE_SECONDS = 90


def ready_result(record: Record) -> Result:
    if not record.get("result"):
        raise HTTPException(409, "Analysis is still processing. Retry with the same report shortly.",
                            headers={"Retry-After": "5"})
    return Result.model_validate_json(record["result"])


class Workflow:
    def __init__(self, cfg: Settings, store: Store, sessions: Sessions, alerts: Sachet, ai: AIProvider | None):
        self.cfg = cfg
        self.store = store
        self.sessions = sessions
        self.alerts = alerts
        self.ai = ai
        self.media_slots = asyncio.Semaphore(cfg.concurrency)

    def owned(self, access: Access, identifier: str) -> Record:
        record = self.store.read("incident-" + identifier)
        if not record or record["owner"] != access.owner:
            raise HTTPException(404, "Report not found in this private session.")
        return record

    def reserve(self, owner: str, lease: str) -> str:
        now = time.time()
        day, hour = int(now // 86400), int(now // 3600)
        key = f"usage-{day}"

        def update(record: Record | None) -> tuple[Record, str]:
            data = record or {"total": 0, "hour": hour, "owners": {}, "leases": {}, "expires_at": (day + 2) * 86400}
            if data["hour"] != hour:
                data["owners"] = {}
                data["hour"] = hour
            data["leases"] = {k: expiration for k, expiration in data["leases"].items() if expiration > now}
            count = data["owners"].get(owner, 0)
            if data["total"] >= self.cfg.daily_limit:
                raise HTTPException(429, "Daily analysis capacity has been reached. Emergency guidance is still available.",
                                    headers={"Retry-After": str(max(1, int((day + 1) * 86400 - now)))})
            if count >= self.cfg.session_limit:
                raise HTTPException(429, "This session has reached its hourly report limit.",
                                    headers={"Retry-After": str(max(1, int((hour + 1) * 3600 - now)))})
            if len(data["leases"]) >= self.cfg.concurrency:
                raise HTTPException(429, "Analysis is busy. Please retry shortly.", headers={"Retry-After": "5"})
            data["total"] += 1
            data["owners"][owner] = count + 1
            data["leases"][lease] = now + LEASE_SECONDS
            return data, key

        return self.store.change(key, update)

    def release(self, key: str, lease: str) -> None:
        def update(record: Record | None) -> tuple[Record | None, None]:
            if record:
                record["leases"].pop(lease, None)
            return record, None
        self.store.change(key, update)

    async def submit(
        self, access: Access, operation: str, mode: Literal["incident", "forward"], report: Submission,
        identifier: str | None = None, expected_version: int | None = None, retry: bool = False, additional: bool = False,
    ) -> Result:
        if not (report.image or report.audio or any(char.isalnum() for char in report.text)):
            raise HTTPException(422, "Describe what happened or attach an image or a voice recording.")
        if report.warning_date:
            try:
                date.fromisoformat(report.warning_date)
            except ValueError:
                raise HTTPException(422, "Enter a valid date for the claimed warning.") from None
        created = datetime.now(UTC)
        now = created.timestamp()
        replacement = identifier is not None
        identifier = identifier or self.sessions.digest("incident", f"{access.owner}:{operation}")[:32]
        incident_key = "incident-" + identifier
        op = self.sessions.digest("operation", f"{access.owner}:{operation}")
        fingerprint = self.sessions.digest("payload", mode + (":update:" if additional else ":") + report.model_dump_json())

        def check(record: Record | None) -> Result | None:
            if record and record["owner"] != access.owner:
                raise HTTPException(404, "Report not found in this private session.")
            if record and record["operation"] == op:
                if record["fingerprint"] != fingerprint:
                    raise HTTPException(409, "That submission key belongs to a different report.")
                if not record["lease"]:
                    return ready_result(record)
                if record["lease"] > now:
                    raise HTTPException(409, "Analysis is still processing. Retry shortly.", headers={"Retry-After": "5"})
                return None
            if replacement:
                if not record:
                    raise HTTPException(404, "Report not found in this private session.")
                old = ready_result(record)
                if old.version != expected_version or (record["lease"] > now):
                    raise HTTPException(409, "This report has changed. Reopen the latest version before editing.")
                if (old.mode != mode or (retry and old.state != "NEEDS_RETRY")):
                    raise HTTPException(409, "This report does not support that operation.")
            return None

        if existing := check(await run_in_threadpool(self.store.read, incident_key)):
            return existing
        lease_id = self.sessions.digest("lease", f"{op}:{time.monotonic_ns()}")[:32]
        quota_key = await run_in_threadpool(self.reserve, access.owner, lease_id)
        try:
            try:
                async with self.media_slots:
                    image = await run_in_threadpool(normalize_image, report.image) if report.image else None
                    audio = await run_in_threadpool(normalize_audio, report.audio) if report.audio else None
            except InvalidMedia as exc:
                raise HTTPException(422, str(exc)) from None

            def start(record: Record | None) -> tuple[Record, tuple[Result | None, Record]]:
                existing = check(record)
                data = record or {"owner": access.owner, "expires_at": access.expires, "history": []}
                if not existing:
                    data.update(operation=op, fingerprint=fingerprint, lease=now + LEASE_SECONDS, worker=lease_id)
                return data, (existing, data)

            existing, record = await run_in_threadpool(self.store.change, incident_key, start)
            if existing:
                return existing
            extraction: Extraction | None = None
            gemini_issue: GeminiIssue | None = "missing_key" if self.ai is None else None
            if self.ai:
                try:
                    extraction = await self.ai.extract(report, image, audio)
                except ExtractionUnavailable as exc:
                    gemini_issue = exc.reason
            context = extraction or local_extract(report, forward=mode == "forward")
            assessed = assess_context(report.text)
            category = assessed[0] if assessed and assessed[1] == "P0" else context.incident_category if context else "unknown"
            applicable = mode == "forward" or bool(
                (category in ("flood", "severe_weather") or any(
                    matches_category(report.text, item) for item in ("flood", "severe_weather")
                )) and (report.location or (context and context.reported_location)),
            )
            feed = await self.alerts.get() if applicable else Feed(state="not_applicable", checked_at=None, alerts=[])

            previous = ready_result(record) if record.get("result") else None
            result = analyze(
                identifier, previous.version + 1 if previous else 1,
                previous.created_at if previous else created, mode, report, extraction,
                self.ai.model if self.ai else None, feed, gemini_issue=gemini_issue,
            )
            if additional and previous:
                result = merge_update(previous, result)
            result = add_event(result, previous, "Additional evidence" if additional else "Correction" if previous else "Initial report")

            def finish(current: Record | None) -> tuple[Record, Result]:
                if not current or current.get("worker") != lease_id:
                    raise HTTPException(409, "This report was changed before analysis was saved.")
                if current.get("result"):
                    current["history"] = (current["history"] + [current["result"]])[-2:]
                current.update(result=result.model_dump_json(), lease=0, worker=None)
                return current, result

            return await run_in_threadpool(self.store.change, incident_key, finish)
        finally:
            try:
                await run_in_threadpool(self.release, quota_key, lease_id)
            except DB_FAILURES:
                # A durable lease expires even if the store is unavailable at release.
                pass

    def remove(self, access: Access, identifier: str) -> None:
        def drop(record: Record | None) -> tuple[None, None]:
            if not record or record["owner"] != access.owner:
                raise HTTPException(404, "Report not found in this private session.")
            return None, None
        self.store.change("incident-" + identifier, drop)

    def answer(self, access: Access, identifier: str, version: int, answer: Answer) -> Result:
        def update(record: Record | None) -> tuple[Record, Result]:
            if not record or record["owner"] != access.owner:
                raise HTTPException(404, "Report not found in this private session.")
            current = ready_result(record)
            if current.version == version + 1 and current.answers and current.answers[-1] == answer and not record["lease"]:
                return record, current
            if current.version != version or record["lease"]:
                raise HTTPException(409, "Open the latest report before submitting a clarification.")
            question = current.next_question
            if not question or question.id != answer.question:
                raise HTTPException(422, "That clarification is no longer needed.")
            if question.id != "location" and answer.answer not in question.options:
                raise HTTPException(422, "Choose one of the provided answers.")
            revised = apply_answer(current, answer)
            record["history"] = (record["history"] + [record["result"]])[-2:]
            record["result"] = revised.model_dump_json()
            return record, revised

        return self.store.change("incident-" + identifier, update)


def bounded_json(data: bytes) -> Submission:
    return Submission.model_validate(json.loads(data))
