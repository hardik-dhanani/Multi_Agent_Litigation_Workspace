from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://litigation:litigation@localhost:5432/litigation"

    # Open decisions captured for later phases.
    llm_provider: str = "OpenAI"
    embedding_model: str = "text-embedding-3-small"
    vector_store: str = "pgvector"
    ocr_tool: str = "Tesseract"
    max_upload_size_mb: int = 25
    citation_retry_count: int = 2
    timeline_gap_threshold_days: int = 90


settings = Settings()
