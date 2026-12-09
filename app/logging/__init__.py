"""Structured application logging."""

import json
import logging
import sys


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "case_id": getattr(record, "case_id", None),
            "agent_name": getattr(record, "agent_name", None),
        }
        return json.dumps(payload, default=str)


def get_json_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def log_agent(logger: logging.Logger, case_id: str, agent_name: str, level: str, message: str, **context) -> None:
    record_context = {"case_id": case_id, "agent_name": agent_name, **context}
    getattr(logger, level.lower(), logger.info)(message, extra=record_context)
