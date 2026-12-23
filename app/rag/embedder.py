from abc import ABC, abstractmethod

from openai import AzureOpenAI


class Embedder(ABC):
    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError


class AzureOpenAIEmbedder(Embedder):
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

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self._client.embeddings.create(model=self.model, input=texts)
        return [item.embedding for item in response.data]
