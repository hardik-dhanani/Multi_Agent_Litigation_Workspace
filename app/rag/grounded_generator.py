import json
from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str:
        raise NotImplementedError


class OpenAILLMProvider(LLMProvider):
    def __init__(self, model: str = "gpt-4o-mini"):
        self.model = model

    def generate(self, prompt: str) -> str:
        return "[]"


class GroundedGenerator:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def generate(self, claim_prompt: str, passages: list[dict]) -> list[dict]:
        context = "\n".join(
            f"[{p['doc_id']} page={p['page']} line={p['line_ref']}] {p['passage_text']}"
            for p in passages
        )
        raw = self.llm.generate(f"Answer only as JSON evidence items. {claim_prompt}\nPassages:\n{context}")
        try:
            value = json.loads(raw)
            if isinstance(value, dict):
                value = value.get("items", [])
            return value if isinstance(value, list) else []
        except json.JSONDecodeError:
            return []
