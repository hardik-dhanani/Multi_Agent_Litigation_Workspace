import asyncio
import re
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.models.shared_state import Document, EvidenceItem, HumanReviewItem, RiskFlag


class RiskAndReviewAgent(BaseAgent):
    name = "risk_and_review"

    PRIVILEGE_RULES = (
        ("privilege", r"Attorney-Client Privileged", "high"),
        ("privilege", r"Privileged and Confidential", "high"),
        ("confidentiality", r"Confidential", "medium"),
    )
    PII_RULES = (
        ("pii", r"\b\d{3}-\d{2}-\d{4}\b", "SSN", "high"),
        ("pii", r"\b(?:\+?1[- .]?)?(?:\(?\d{3}\)?[- .]?\d{3}[- .]?\d{4})\b", "phone", "medium"),
        ("pii", r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", "email", "medium"),
        ("pii", r"\b\d{1,5}\s+[A-Za-z0-9 .'-]+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln)\b", "address", "medium"),
    )

    def __init__(self, db: Session, llm_confirm=None):
        self.db = db
        self.llm_confirm = llm_confirm

    async def run(self, case_id: uuid.UUID, state: dict) -> dict:
        run = self.begin_run(self.db, case_id)
        try:
            await asyncio.sleep(0.01)
            documents = self.db.scalars(select(Document).where(Document.case_id == case_id)).all()
            evidence = self.db.scalars(select(EvidenceItem).where(EvidenceItem.case_id == case_id)).all()
            review_reasons: dict[uuid.UUID, set[str]] = {}

            for document in documents:
                if document.status == "failed":
                    continue
                text = ""
                text_chunks = [item.passage_text for item in evidence if item.doc_id == document.doc_id]
                text = "\n".join(text_chunks)
                if document.storage_uri:
                    stored = Path(document.storage_uri)
                    if stored.exists() and not document.file_name.lower().endswith(".pdf"):
                        text = "\n".join((text, stored.read_text(errors="replace")))
                page_number = evidence[0].page_number if evidence and evidence[0].doc_id == document.doc_id else None

                for risk_type, pattern, severity in self.PRIVILEGE_RULES:
                    for match in re.finditer(pattern, text, re.I):
                        reason = f"Indicator '{match.group(0)}' suggests {risk_type}."
                        self.db.add(RiskFlag(case_id=case_id, doc_id=document.doc_id,
                                             risk_type=risk_type, indicator=match.group(0),
                                             reason=reason, page_number=page_number, severity=severity))
                        review_reasons.setdefault(document.doc_id, set()).add(reason)

                for risk_type, pattern, indicator, severity in self.PII_RULES:
                    for match in re.finditer(pattern, text):
                        reason = f"Detected {indicator}: '{match.group(0)}'."
                        self.db.add(RiskFlag(case_id=case_id, doc_id=document.doc_id,
                                             risk_type=risk_type, indicator=indicator,
                                             reason=reason, page_number=page_number, severity=severity))
                        review_reasons.setdefault(document.doc_id, set()).add(reason)

            for doc_id, reasons in review_reasons.items():
                for reason in reasons:
                    self.db.add(HumanReviewItem(case_id=case_id, doc_id=doc_id,
                                                reason=reason, review_status="pending"))

            self.db.commit()
            artifacts = {"risk_flags": len(review_reasons), "human_review_documents": list(review_reasons)}
            self.complete_run(self.db, run, artifacts)
            return artifacts
        except Exception as exc:
            self.db.rollback()
            self.fail_run(self.db, run, exc)
            raise
