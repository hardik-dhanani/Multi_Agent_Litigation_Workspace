from abc import ABC, abstractmethod


class OCRProvider(ABC):
    @abstractmethod
    def extract_text(self, data: bytes, file_name: str) -> str:
        """Extract text; raise ValueError for corrupted or unsupported PDFs."""


class TesseractOCRProvider(OCRProvider):
    """Interface adapter placeholder for the configured Tesseract provider."""

    def extract_text(self, data: bytes, file_name: str) -> str:
        if not data:
            raise ValueError("Empty or corrupted file")
        if data.startswith(b"%PDF-"):
            if b"/Type /Page" not in data:
                raise ValueError("Unparseable PDF")
            return ""
        raise ValueError("Unsupported or corrupted document")
