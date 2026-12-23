from types import SimpleNamespace

import pytest

from app.rag.embedder import AzureOpenAIEmbedder
from app.rag.grounded_generator import AzureOpenAILLMProvider


class FakeEmbeddings:
    def create(self, **kwargs):
        self.request = kwargs
        return SimpleNamespace(
            data=[
                SimpleNamespace(embedding=[0.1, 0.2]),
                SimpleNamespace(embedding=[0.3, 0.4]),
            ]
        )


class FakeCompletions:
    def create(self, **kwargs):
        self.request = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"items": []}'))]
        )


def test_azure_embedder_uses_configured_deployment_and_returns_vectors():
    embeddings = FakeEmbeddings()
    client = SimpleNamespace(embeddings=embeddings)
    embedder = AzureOpenAIEmbedder(
        "embedding-deployment",
        api_key="test-key",
        endpoint="https://resource.openai.azure.com/",
        api_version="2024-02-01",
        client=client,
    )

    vectors = embedder.embed(["first", "second"])

    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
    assert embeddings.request == {
        "model": "embedding-deployment",
        "input": ["first", "second"],
    }


def test_azure_llm_uses_configured_deployment():
    completions = FakeCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    llm = AzureOpenAILLMProvider(
        "chat-deployment",
        api_key="test-key",
        endpoint="https://resource.openai.azure.com/",
        api_version="2024-02-01",
        client=client,
    )

    response = llm.generate("Return JSON.")

    assert response == '{"items": []}'
    assert completions.request == {
        "model": "chat-deployment",
        "messages": [{"role": "user", "content": "Return JSON."}],
        "response_format": {"type": "json_object"},
    }


@pytest.mark.parametrize(
    "factory",
    [
        lambda: AzureOpenAIEmbedder(
            "embedding-deployment", "", "https://resource.openai.azure.com/", "2024-02-01"
        ),
        lambda: AzureOpenAIEmbedder("embedding-deployment", "key", "", "2024-02-01"),
        lambda: AzureOpenAILLMProvider(
            "chat-deployment", "", "https://resource.openai.azure.com/", "2024-02-01"
        ),
        lambda: AzureOpenAILLMProvider("chat-deployment", "key", "", "2024-02-01"),
    ],
)
def test_azure_adapters_require_key_and_endpoint(factory):
    with pytest.raises(RuntimeError):
        factory()
