from abc import ABC, abstractmethod


class Embedder(ABC):
    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError


class OpenAIEmbedder(Embedder):
    def __init__(self, model: str):
        self.model = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        # Adapter boundary for managed embeddings; deterministic fallback until provider SDK is wired.
        return [[float((sum(text.encode("utf-8")) % 997) / 997), float(len(text) % 997 / 997)] for text in texts]
