# Multi-Agent Litigation Preparation Workspace

![CI](https://github.com/hardik-dhanani/Multi-Agent-Litigation-Workspace/actions/workflows/ci.yml/badge.svg)

## Architecture

FastAPI coordinates five specialized agents over a shared PostgreSQL case state:

1. Document Analyst and Evidence Retrieval run in parallel.
2. Timeline and Risk and Review run in Stage 2.
3. Report Coordinator creates JSON and Markdown review packages.

The RAG stack uses chunking, embedding, vector retrieval, grounded generation, and citation enforcement. Documents, summaries, entities, evidence, timelines, risk flags, reviews, reports, and logs are persisted in PostgreSQL.

## Run

Configure `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `OPENAI_API_VERSION`,
`OPENAI_MODEL`, and `OPENAI_EMBEDDING_MODEL` in `.env` (copy
`.env.example` as a starting point). Docker Compose passes these settings to the
API container.

```bash
cp .env.example .env
# Set the Azure OpenAI credentials, endpoint, API version, and deployment names in .env.
make fixtures
make up
```

Open:

- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- UI: http://localhost:8000/ui
- Demo: `make demo`

## Test

```bash
make test
make lint
```

## Tools

| Tool | License | URL | Purpose |
|---|---|---|---|
| Azure OpenAI | Azure service | https://azure.microsoft.com/products/ai-services/openai-service | LLM grounded generation |
| Azure OpenAI embeddings | Azure service | https://learn.microsoft.com/azure/ai-services/openai/concepts/understand-embeddings | Document and query embeddings |
| pgvector | PostgreSQL License | https://github.com/pgvector/pgvector | Local vector store |
| FastAPI | MIT | https://fastapi.tiangolo.com/ | API framework |
| PostgreSQL | PostgreSQL License | https://www.postgresql.org/ | Shared case state |
| Tesseract | Apache-2.0 | https://github.com/tesseract-ocr/tesseract | OCR for scanned PDFs |

## Technology Versions

| Technology | Version |
|---|---|
| Python | 3.11+ |
| FastAPI | 0.115+ |
| Docker | 20+ / Docker Compose |
| PostgreSQL | 15+ |
