"""Create initial shared case state schema.

Revision ID: 0001_initial
Revises: None
Create Date: 2026-12-03
"""

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA = r'''CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE TYPE case_status_enum AS ENUM ('created','documents_uploaded','indexing','running','completed','completed_with_warnings','failed','no_documents');
CREATE TYPE document_status_enum AS ENUM ('uploaded','ocr_pending','indexed','failed');
CREATE TYPE agent_name_enum AS ENUM ('document_analyst','evidence_retrieval','timeline','risk_and_review','report_coordinator');
CREATE TYPE agent_status_enum AS ENUM ('pending','running','succeeded','failed','skipped');
CREATE TYPE risk_type_enum AS ENUM ('privilege','confidentiality','pii','other');
CREATE TYPE review_status_enum AS ENUM ('pending','accepted','rejected','needs_more_info');
CREATE TABLE cases (case_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), title TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(), case_notes TEXT, finalized_at TIMESTAMPTZ);
CREATE TABLE case_status (case_id UUID PRIMARY KEY REFERENCES cases(case_id) ON DELETE CASCADE, status case_status_enum NOT NULL DEFAULT 'created', progress_percent SMALLINT NOT NULL DEFAULT 0 CHECK (progress_percent BETWEEN 0 AND 100), index_built BOOLEAN NOT NULL DEFAULT FALSE, conflict_detected BOOLEAN NOT NULL DEFAULT FALSE, user_message TEXT, updated_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE documents (doc_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, file_name TEXT NOT NULL, content_type TEXT, size_bytes BIGINT NOT NULL, storage_uri TEXT, page_count INTEGER, ocr_applied BOOLEAN NOT NULL DEFAULT FALSE, status document_status_enum NOT NULL DEFAULT 'uploaded', error_message TEXT, metadata JSONB NOT NULL DEFAULT '{}'::jsonb, uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_documents_case ON documents(case_id);
CREATE TABLE document_chunks (chunk_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE, case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, chunk_index INTEGER NOT NULL, page_number INTEGER, line_start INTEGER, line_end INTEGER, char_start INTEGER, char_end INTEGER, text TEXT NOT NULL, vector_ref TEXT, UNIQUE (doc_id, chunk_index));
CREATE INDEX ix_chunks_case ON document_chunks(case_id);
CREATE TABLE summaries (summary_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, doc_id UUID REFERENCES documents(doc_id) ON DELETE CASCADE, summary_text TEXT NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_summaries_case ON summaries(case_id);
CREATE TABLE entities (entity_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, doc_id UUID REFERENCES documents(doc_id) ON DELETE CASCADE, entity_type TEXT NOT NULL CHECK (entity_type IN ('person','organization','date','topic')), value TEXT NOT NULL, normalized_value TEXT, original_span TEXT, page_number INTEGER, confidence NUMERIC(4,3), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_entities_case_type ON entities(case_id, entity_type);
CREATE TABLE evidence_items (evidence_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE, chunk_id UUID REFERENCES document_chunks(chunk_id), claim TEXT, passage_text TEXT NOT NULL, page_number INTEGER, line_reference TEXT, citation JSONB NOT NULL, relevance_score NUMERIC(5,4), created_at TIMESTAMPTZ NOT NULL DEFAULT now(), CONSTRAINT evidence_requires_citation CHECK (citation ? 'doc_id' AND citation ? 'page'));
CREATE INDEX ix_evidence_case ON evidence_items(case_id);
CREATE TABLE timeline_events (event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, doc_id UUID REFERENCES documents(doc_id) ON DELETE CASCADE, event_key TEXT, description TEXT NOT NULL, normalized_date DATE, date_precision TEXT CHECK (date_precision IN ('day','month','year','unknown')), original_span TEXT NOT NULL, original_format TEXT, page_number INTEGER, is_conflict BOOLEAN NOT NULL DEFAULT FALSE, is_gap_marker BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NOT NULL DEFAULT now());
'''.replace("TIMESTAMPTZ NOT NOT NULL", "TIMESTAMPTZ NOT NULL")

SCHEMA += r'''
CREATE INDEX ix_timeline_case_date ON timeline_events(case_id, normalized_date);
CREATE INDEX ix_timeline_event_key ON timeline_events(case_id, event_key);
CREATE TABLE inconsistencies (inconsistency_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, kind TEXT NOT NULL CHECK (kind IN ('date_conflict','fact_conflict','entity_variant','open_question')), description TEXT NOT NULL, related_event_ids UUID[], related_doc_ids UUID[], resolved BOOLEAN NOT NULL DEFAULT FALSE, resolution_note TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_inconsistencies_case ON inconsistencies(case_id);
CREATE TABLE risk_flags (flag_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, doc_id UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE, risk_type risk_type_enum NOT NULL, indicator TEXT NOT NULL, reason TEXT NOT NULL, page_number INTEGER, severity TEXT CHECK (severity IN ('low','medium','high')), created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_risk_flags_case ON risk_flags(case_id);
CREATE TABLE human_review_items (review_item_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, doc_id UUID REFERENCES documents(doc_id) ON DELETE CASCADE, flag_id UUID REFERENCES risk_flags(flag_id) ON DELETE SET NULL, inconsistency_id UUID REFERENCES inconsistencies(inconsistency_id) ON DELETE SET NULL, reason TEXT NOT NULL, review_status review_status_enum NOT NULL DEFAULT 'pending', reviewer TEXT, reviewer_notes TEXT, reviewed_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_review_case_status ON human_review_items(case_id, review_status);
CREATE TABLE final_reports (report_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, version INTEGER NOT NULL DEFAULT 1, is_partial BOOLEAN NOT NULL DEFAULT FALSE, failure_notes TEXT, report_json JSONB NOT NULL, report_markdown TEXT, storage_uri TEXT, generated_at TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE (case_id, version));
CREATE TABLE agent_runs (run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, agent_name agent_name_enum NOT NULL, status agent_status_enum NOT NULL DEFAULT 'pending', attempt SMALLINT NOT NULL DEFAULT 1, started_at TIMESTAMPTZ, ended_at TIMESTAMPTZ, failure_reason TEXT, stack_trace TEXT, metrics JSONB NOT NULL DEFAULT '{}'::jsonb);
CREATE INDEX ix_agent_runs_case_agent ON agent_runs(case_id, agent_name);
CREATE TABLE agent_execution_logs (log_id BIGSERIAL PRIMARY KEY, run_id UUID NOT NULL REFERENCES agent_runs(run_id) ON DELETE CASCADE, case_id UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE, agent_name agent_name_enum NOT NULL, level TEXT NOT NULL CHECK (level IN ('DEBUG','INFO','WARNING','ERROR')), message TEXT NOT NULL, context JSONB NOT NULL DEFAULT '{}'::jsonb, logged_at TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE INDEX ix_logs_case_agent_time ON agent_execution_logs(case_id, agent_name, logged_at);
CREATE VIEW v_agent_run_windows AS SELECT case_id, agent_name, status, attempt, started_at, ended_at, ended_at - started_at AS duration FROM agent_runs;
'''


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_agent_run_windows")
    for table in ("agent_execution_logs", "agent_runs", "final_reports", "human_review_items", "risk_flags", "inconsistencies", "timeline_events", "evidence_items", "entities", "summaries", "document_chunks", "documents", "case_status", "cases"):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
    for enum in ("case_status_enum", "document_status_enum", "agent_name_enum", "agent_status_enum", "risk_type_enum", "review_status_enum"):
        op.execute(f"DROP TYPE IF EXISTS {enum}")
