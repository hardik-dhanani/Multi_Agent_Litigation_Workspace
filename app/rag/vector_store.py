from abc import ABC, abstractmethod


class VectorStore(ABC):
    @abstractmethod
    def build_or_update(self, case_id: str, keys: list[str], vectors: list[list[float]]) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def search(self, case_id: str, query_vector: list[float], limit: int = 5) -> list[tuple[str, float]]:
        raise NotImplementedError


class PgVectorStore(VectorStore):
    _case_vectors: dict[str, dict[str, list[float]]] = {}

    def __init__(self):
        self._vectors = self._case_vectors

    def build_or_update(self, case_id: str, keys: list[str], vectors: list[list[float]]) -> list[str]:
        case_vectors = self._vectors.setdefault(case_id, {})
        refs: list[str] = []
        for key, vector in zip(keys, vectors, strict=True):
            case_vectors[key] = vector
            refs.append(key)
        return refs

    def search(self, case_id: str, query_vector: list[float], limit: int = 5) -> list[tuple[str, float]]:
        case_vectors = self._vectors.get(case_id, {})
        scored: list[tuple[str, float]] = []
        for key, vector in case_vectors.items():
            dimension = min(len(query_vector), len(vector))
            if dimension == 0:
                score = 0.0
            else:
                score = sum(query_vector[i] * vector[i] for i in range(dimension))
            scored.append((key, score))
        return sorted(scored, key=lambda item: item[1], reverse=True)[:limit]
