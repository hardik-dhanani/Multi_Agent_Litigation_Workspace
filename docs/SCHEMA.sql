-- =====================================================================
-- Shared Case State – Multi-Agent Litigation Preparation Workspace
-- PostgreSQL 15+
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";   -- gen_random_uuid()

-- ---------- Enumerations ----------
CREATE TYPE case_status_enum AS ENUM
  ('created', 'documents_uploaded', 'indexing', 'running',
   'completed', 'completed_with_warnings', 'failed', 'no_documents');

CREATE TYPE document_status_enum AS ENUM
  ('uploaded', 'ocr_pending', 'indexed', 'failed');

CREATE TYPE agent_name_enum AS ENUM
  ('document_analyst', 'evidence_retrieval', 'timeline',
   'risk_and_review', 'report_coordinator');

CREATE TYPE agent_status_enum AS ENUM
  ('pending', 'running', 'succeeded', 'failed', 'skipped');

CREATE TYPE risk_type_enum AS ENUM
  ('privilege', 'confidentiality', 'pii', 'other');

CREATE TYPE review_status_enum AS ENUM
  ('pending', 'accepted', 'rejected', 'needs_more_info');

-- ---------- Cases ----------
CREATE TABLE cases (
  case_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  title            TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  case_notes       TEXT,                     -- updated during Human Review
  finalized_at     TIMESTAMPTZ
);

-- ---------- Status and Progress (one row per case) ----------
CREATE TABLE case_status (
  case_id            UUID PRIMARY KEY REFERENCES cases(case_id) ON DELETE CASCADE,
  status             case_status_enum NOT NULL DEFAULT 'created',
  progress_percent   SMALLINT NOT NULL DEFAULT 0
                     CHECK (progress_percent BETWEEN 0 AND 100),
  index_built        BOOLEAN NOT NULL DEFAULT FALSE,   -- Guard precondition
  conflict_detected  BOOLEAN NOT NULL DEFAULT FALSE,
  user_message       TEXT,                             -- e.g. "No documents uploaded"
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- Documents ----------
CREATE TABLE documents (
  doc_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  file_name        TEXT NOT NULL,
  content_type     TEXT,
  size_bytes       BIGINT NOT NULL,
  storage_uri      TEXT,                     -- Object Storage (optional)
  page_count       INTEGER,
  ocr_applied      BOOLEAN NOT NULL DEFAULT FALSE,
  status           document_status_enum NOT NULL DEFAULT 'uploaded',
  error_message    TEXT,                     -- set when status = 'failed'
  metadata         JSONB NOT NULL DEFAULT '{}'::jsonb,
  uploaded_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_documents_case ON documents(case_id);

-- ---------- Chunks (RAG data plane bookkeeping) ----------
CREATE TABLE document_chunks (
  chunk_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  doc_id           UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  chunk_index      INTEGER NOT NULL,
  page_number      INTEGER,
  line_start       INTEGER,
  line_end         INTEGER,
  char_start       INTEGER,
  char_end         INTEGER,
  text             TEXT NOT NULL,
  vector_ref       TEXT,                     -- id in the external Vector Store
  UNIQUE (doc_id, chunk_index)
);
CREATE INDEX ix_chunks_case ON document_chunks(case_id);

-- ---------- Summaries and Entities (Document Analyst Agent) ----------
CREATE TABLE summaries (
  summary_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  doc_id           UUID REFERENCES documents(doc_id) ON DELETE CASCADE,
                                            -- NULL = corpus-level summary
  summary_text     TEXT NOT NULL,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_summaries_case ON summaries(case_id);

CREATE TABLE entities (
  entity_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  doc_id           UUID REFERENCES documents(doc_id) ON DELETE CASCADE,
  entity_type      TEXT NOT NULL
                   CHECK (entity_type IN ('person','organization','date','topic')),
  value            TEXT NOT NULL,
  normalized_value TEXT,                     -- e.g. canonical name / ISO date
  original_span    TEXT,
  page_number      INTEGER,
  confidence       NUMERIC(4,3),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_entities_case_type ON entities(case_id, entity_type);

-- ---------- Evidence Items (Evidence Retrieval Agent) ----------
CREATE TABLE evidence_items (
  evidence_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  doc_id           UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
  chunk_id         UUID REFERENCES document_chunks(chunk_id),
  claim            TEXT,                     -- grounded statement
  passage_text     TEXT NOT NULL,
  page_number      INTEGER,
  line_reference   TEXT,                     -- e.g. "L12-L18"
  citation         JSONB NOT NULL,           -- {doc_id, page, line_ref, ...}
  relevance_score  NUMERIC(5,4),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT evidence_requires_citation
    CHECK (citation ? 'doc_id' AND citation ? 'page')   -- Citation Guardrail
);
CREATE INDEX ix_evidence_case ON evidence_items(case_id);

-- ---------- Timeline Events (Timeline Agent) ----------
CREATE TABLE timeline_events (
  event_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  doc_id           UUID REFERENCES documents(doc_id) ON DELETE CASCADE,
  event_key        TEXT,                     -- groups assertions of the same event
  description      TEXT NOT NULL,
  normalized_date  DATE,
  date_precision   TEXT CHECK (date_precision IN ('day','month','year','unknown')),
  original_span    TEXT NOT NULL,            -- preserved source text
  original_format  TEXT,                     -- DD-MM-YYYY | MonthName | ISO
  page_number      INTEGER,
  is_conflict      BOOLEAN NOT NULL DEFAULT FALSE,
  is_gap_marker    BOOLEAN NOT NULL DEFAULT FALSE,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_timeline_case_date ON timeline_events(case_id, normalized_date);
CREATE INDEX ix_timeline_event_key ON timeline_events(case_id, event_key);

-- ---------- Open Questions and Inconsistencies ----------
CREATE TABLE inconsistencies (
  inconsistency_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  kind             TEXT NOT NULL
                   CHECK (kind IN ('date_conflict','fact_conflict','entity_variant','open_question')),
  description      TEXT NOT NULL,
  related_event_ids    UUID[],
  related_doc_ids      UUID[],
  resolved         BOOLEAN NOT NULL DEFAULT FALSE,
  resolution_note  TEXT,                     -- set by Report Coordinator or reviewer
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_inconsistencies_case ON inconsistencies(case_id);

-- ---------- Risk Flags (Risk and Review Agent) ----------
CREATE TABLE risk_flags (
  flag_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  doc_id           UUID NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
  risk_type        risk_type_enum NOT NULL,
  indicator        TEXT NOT NULL,            -- e.g. "Attorney-Client Privileged"
  reason           TEXT NOT NULL,
  page_number      INTEGER,
  severity         TEXT CHECK (severity IN ('low','medium','high')),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_risk_flags_case ON risk_flags(case_id);

-- ---------- Human Review List ----------
CREATE TABLE human_review_items (
  review_item_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  doc_id           UUID REFERENCES documents(doc_id) ON DELETE CASCADE,
  flag_id          UUID REFERENCES risk_flags(flag_id) ON DELETE SET NULL,
  inconsistency_id UUID REFERENCES inconsistencies(inconsistency_id) ON DELETE SET NULL,
  reason           TEXT NOT NULL,
  review_status    review_status_enum NOT NULL DEFAULT 'pending',
  reviewer         TEXT,
  reviewer_notes   TEXT,
  reviewed_at      TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_review_case_status ON human_review_items(case_id, review_status);

-- ---------- Final Report (Report Coordinator Agent) ----------
CREATE TABLE final_reports (
  report_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  version          INTEGER NOT NULL DEFAULT 1,
  is_partial       BOOLEAN NOT NULL DEFAULT FALSE,   -- partial agent failure
  failure_notes    TEXT,                             -- failed agents / missing docs
  report_json      JSONB NOT NULL,   -- case_summary, timeline, evidence_table,
                                     -- key_individuals, open_questions, human_review_list
  report_markdown  TEXT,
  storage_uri      TEXT,             -- Object Storage (optional)
  generated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (case_id, version)
);

-- ---------- Agent Execution Logs (Observability) ----------
CREATE TABLE agent_runs (
  run_id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  agent_name       agent_name_enum NOT NULL,
  status           agent_status_enum NOT NULL DEFAULT 'pending',
  attempt          SMALLINT NOT NULL DEFAULT 1,       -- citation retries etc.
  started_at       TIMESTAMPTZ,
  ended_at         TIMESTAMPTZ,
  failure_reason   TEXT,
  stack_trace      TEXT,
  metrics          JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX ix_agent_runs_case_agent ON agent_runs(case_id, agent_name);

CREATE TABLE agent_execution_logs (
  log_id           BIGSERIAL PRIMARY KEY,
  run_id           UUID NOT NULL REFERENCES agent_runs(run_id) ON DELETE CASCADE,
  case_id          UUID NOT NULL REFERENCES cases(case_id) ON DELETE CASCADE,
  agent_name       agent_name_enum NOT NULL,
  level            TEXT NOT NULL CHECK (level IN ('DEBUG','INFO','WARNING','ERROR')),
  message          TEXT NOT NULL,
  context          JSONB NOT NULL DEFAULT '{}'::jsonb,
  logged_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_logs_case_agent_time
  ON agent_execution_logs(case_id, agent_name, logged_at);

-- ---------- Convenience view for the Parallel Execution test ----------
CREATE VIEW v_agent_run_windows AS
SELECT case_id, agent_name, status, attempt, started_at, ended_at,
       ended_at - started_at AS duration
FROM agent_runs;