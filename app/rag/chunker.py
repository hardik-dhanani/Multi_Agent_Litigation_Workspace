import dataclasses
import uuid


@dataclasses.dataclass
class Chunk:
    doc_id: uuid.UUID
    chunk_index: int
    page_number: int | None
    line_start: int | None
    line_end: int | None
    char_start: int
    char_end: int
    text: str


class Chunker:
    def __init__(self, chunk_size: int = 800, overlap: int = 100):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk_document(
        self,
        doc_id: uuid.UUID,
        text: str,
        page_number: int | None = 1,
        page_texts: list[str] | None = None,
    ) -> list[Chunk]:
        if not text:
            return []

        pages = page_texts if page_texts is not None else [text]
        chunks: list[Chunk] = []
        chunk_index = 0

        for page, page_text in enumerate(pages, start=1):
            if not page_text:
                continue
            start = 0
            while start < len(page_text):
                end = min(start + self.chunk_size, len(page_text))
                piece = page_text[start:end]
                line_start = page_text.count("\n", 0, start) + 1
                line_end = page_text.count("\n", 0, end) + 1
                chunks.append(Chunk(doc_id, chunk_index, page, line_start, line_end, start, end, piece.strip()))
                chunk_index += 1
                if end == len(page_text):
                    break
                start = max(end - self.overlap, start + 1)
        return chunks
