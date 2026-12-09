import uuid

from app.agents.base import BaseAgent


class SkippedPlaceholderAgent(BaseAgent):
    def __init__(self, name: str):
        self.name = name

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        run.status = "skipped"
        run.ended_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        self.db.commit()
        return {"placeholder": True}


class TimelineAgent(SkippedPlaceholderAgent):
    def __init__(self, db):
        super().__init__("timeline")
        self.db = db


class RiskAndReviewAgent(SkippedPlaceholderAgent):
    def __init__(self, db):
        super().__init__("risk_and_review")
        self.db = db
