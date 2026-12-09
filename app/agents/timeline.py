import asyncio
import re
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.models.shared_state import CaseStatus, Entity, Inconsistency, TimelineEvent


class TimelineAgent(BaseAgent):
    name = "timeline"

    def __init__(self, db: Session, gap_threshold_days: int = 90):
        self.db = db
        self.gap_threshold_days = gap_threshold_days

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        try:
            await asyncio.sleep(0.01)
            entities = self.db.scalars(
                select(Entity).where(Entity.case_id == case_id, Entity.entity_type == "date")
            ).all()

            normalized: list[TimelineEvent] = []
            for entity in entities:
                parsed = self.normalize_date(entity.original_span or entity.value)
                if not parsed:
                    continue
                normalized_date, precision, original_format = parsed
                event_key = self.event_key(entity.original_span or entity.value)
                event = TimelineEvent(
                    case_id=case_id,
                    doc_id=entity.doc_id,
                    event_key=event_key,
                    description=entity.original_span or entity.value,
                    normalized_date=normalized_date,
                    date_precision=precision,
                    original_span=entity.original_span or entity.value,
                    original_format=original_format,
                    page_number=entity.page_number,
                    is_conflict=False,
                )
                self.db.add(event)
                normalized.append(event)

            self.db.flush()
            conflict = self._detect_conflicts(case_id, normalized)
            self._insert_gap_markers(case_id, normalized)

            status = self.db.get(CaseStatus, case_id)
            if status:
                status.conflict_detected = conflict or status.conflict_detected
                if status.conflict_detected:
                    status.user_message = "Conflict detected"

            self.db.commit()
            artifacts = {"timeline": [{"normalized_date": str(e.normalized_date), "original_span": e.original_span}
                                      for e in normalized], "conflict_detected": conflict}
            self.complete_run(self.db, run, artifacts)
            return artifacts
        except Exception as exc:
            self.db.rollback()
            self.fail_run(self.db, run, exc)
            raise

    @staticmethod
    def normalize_date(value: str):
        value = value.strip()
        formats = (
            (r"^\d{2}-\d{2}-\d{4}$", "%d-%m-%Y", "DD-MM-YYYY", "day"),
            (r"^\d{2}/\d{2}/\d{4}$", "%d/%m/%Y", "DD-MM-YYYY", "day"),
            (r"^\d{4}-\d{2}-\d{2}$", "%Y-%m-%d", "ISO", "day"),
            (r"^[A-Za-z]+\s+\d{1,2},?\s+\d{4}$", "%B %d %Y", "MonthName", "day"),
            (r"^\d{1,2}\s+[A-Za-z]+,?\s+\d{4}$", "%d %B %Y", "MonthName", "day"),
        )
        for pattern, fmt, original_format, precision in formats:
            if re.match(pattern, value):
                try:
                    parsed = datetime.strptime(value, fmt).date()
                    return parsed, precision, original_format
                except ValueError:
                    continue
        return None

    @staticmethod
    def event_key(span: str) -> str:
        return re.sub(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},?\s+\d{4})\b", "<DATE>", span, flags=re.I).strip().lower()

    def _detect_conflicts(self, case_id: uuid.UUID, events: list[TimelineEvent]) -> bool:
        grouped: dict[str, list[TimelineEvent]] = {}
        for event in events:
            grouped.setdefault(event.event_key or event.description.lower(), []).append(event)

        conflict = False
        for event_key, assertions in grouped.items():
            distinct_dates = {event.normalized_date for event in assertions if event.normalized_date}
            distinct_docs = {event.doc_id for event in assertions}
            if len(distinct_dates) > 1 and len(distinct_docs) > 1:
                conflict = True
                for event in assertions:
                    event.is_conflict = True
                self.db.add(Inconsistency(
                    case_id=case_id,
                    kind="date_conflict",
                    description=f"Conflicting dates for event: {event_key}",
                    related_event_ids=[event.event_id for event in assertions],
                    related_doc_ids=[doc_id for doc_id in distinct_docs if doc_id],
                    resolved=False,
                ))
        return conflict

    def _insert_gap_markers(self, case_id: uuid.UUID, events: list[TimelineEvent]) -> None:
        dated = sorted([event for event in events if event.normalized_date], key=lambda event: event.normalized_date)
        for previous, following in zip(dated, dated[1:], strict=False):
            gap = following.normalized_date - previous.normalized_date
            if gap.days >= self.gap_threshold_days:
                self.db.add(TimelineEvent(
                    case_id=case_id,
                    description=f"Gap of {gap.days} days",
                    normalized_date=previous.normalized_date,
                    date_precision="unknown",
                    original_span=f"{previous.original_span} -> {following.original_span}",
                    is_gap_marker=True,
                ))
