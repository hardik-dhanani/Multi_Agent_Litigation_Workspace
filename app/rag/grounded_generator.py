import json
from abc import ABC, abstractmethod

from openai import AzureOpenAI


class LLMProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str:
        raise NotImplementedError


class AzureOpenAILLMProvider(LLMProvider):
    def __init__(
        self,
        model: str,
        api_key: str,
        endpoint: str,
        api_version: str,
        client=None,
    ):
        if not api_key:
            raise RuntimeError("AZURE_OPENAI_API_KEY is missing or empty")
        if not endpoint:
            raise RuntimeError("AZURE_OPENAI_ENDPOINT is missing or empty")
        if not api_version:
            raise RuntimeError("OPENAI_API_VERSION is missing or empty")
        self.model = model
        self._client = client or AzureOpenAI(
            api_key=api_key,
            azure_endpoint=endpoint,
            api_version=api_version,
        )

    def generate(self, prompt: str) -> str:
        response = self._client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or ""


class GroundedGenerator:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def generate(self, claim_prompt: str, passages: list[dict]) -> list[dict]:
        context = "\n".join(
            f"[chunk_id={p.get('chunk_id') or 'unknown'} doc_id={p['doc_id']} "
            f"page={p['page']} line={p['line_ref']}] {p['passage_text']}"
            for p in passages
        )
        raw = self.llm.generate(
            "Return only valid JSON with an `items` array. Every item must contain "
            "`claim`, `passage_text`, `chunk_id`, and `citation` with `doc_id`, "
            "`page`, and `line_ref`. Use only the exact chunk IDs and citation "
            "values shown in the passages. "
            f"{claim_prompt}\nPassages:\n{context}"
        )
        try:
            value = json.loads(raw)
            if isinstance(value, dict):
                value = value.get("items", [])
            if not isinstance(value, list):
                return []
            return self._attach_source_citations(value, passages)
        except json.JSONDecodeError:
            return []

    @staticmethod
    def _attach_source_citations(items: list[dict], passages: list[dict]) -> list[dict]:
        passages_by_chunk = {str(p["chunk_id"]): p for p in passages if p.get("chunk_id")}
        passages_by_text = {p["passage_text"]: p for p in passages if p.get("passage_text")}
        normalized = []

        for item in items:
            if not isinstance(item, dict):
                continue
            citation = item.get("citation")
            source = passages_by_chunk.get(str(item.get("chunk_id")))
            if source is None:
                source = passages_by_text.get(item.get("passage_text"))
            if source is None and isinstance(citation, dict):
                source = next(
                    (
                        passage
                        for passage in passages
                        if citation.get("doc_id") == passage.get("doc_id")
                        and citation.get("page") == passage.get("page")
                        and citation.get("line_ref") == passage.get("line_ref")
                    ),
                    None,
                )
            if source:
                item = {
                    **item,
                    "chunk_id": source["chunk_id"],
                    "passage_text": source["passage_text"],
                    "citation": {
                        "doc_id": source["doc_id"],
                        "page": source["page"],
                        "line_ref": source["line_ref"],
                    },
                }
            normalized.append(item)

        return normalized
