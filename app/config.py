from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://litigation:litigation@localhost:5432/litigation"

    llm_provider: str = "AzureOpenAI"
    azure_openai_api_key: str = ""
    azure_openai_endpoint: str = ""
    openai_api_version: str = "2024-02-01"
    openai_model: str = "gpt-4o"
    openai_embedding_model: str = "text-embedding-ada-002"
    vector_store: str = "pgvector"
    ocr_tool: str = "Tesseract"
    max_upload_size_mb: int = 25
    citation_retry_count: int = 2
    timeline_gap_threshold_days: int = 90


settings = Settings()
