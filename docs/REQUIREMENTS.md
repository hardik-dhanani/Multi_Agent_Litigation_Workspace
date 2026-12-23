# Requirements – Multi-Agent Litigation Preparation Workspace

> Source: Project requirement document (Scope, Design, Workflow, Test Cases,
> Tools and Code details). This file is the single source of truth for Copilot
> sessions. Items marked [OPEN] are not specified in the source document and
> must be decided by the team before implementation.

---

## 1. Project Title
Multi-Agent Litigation Preparation Workspace

## 2. Project Objectives
- Build a lightweight, modular multi-agent system to prepare a preliminary case
  review package from an uploaded corpus.
- Enable specialized agents to work in parallel and sequentially with a shared
  case state and auditable logs.
- Provide structured outputs: case summary, timeline, key individuals, evidence
  table, open questions, and documents needing human review.
- Demonstrate conflict detection (e.g., inconsistent dates/facts) and
  human-in-the-loop review.
- Implement a clear, testable API with simple orchestration and durable storage
  for intermediate results.

## 3. Deliverables
- FastAPI service exposing the core endpoints for case creation, document
  upload, workflow execution, status, outputs, and logs.
- Multi-agent pipeline consisting of:
  - Document Analyst Agent
  - Evidence Retrieval Agent (RAG)
  - Timeline Agent
  - Risk and Review Agent
  - Report Coordinator Agent
- Shared case-state store and artifacts (summaries, entities, evidence,
  timeline, risk flags, report).
- Minimal web UI (or Swagger UI) to visualize agent progress, outputs, and logs.
- Test suite (positive and negative cases) and demo script showcasing conflict
  detection and review gating.
- Deployment scripts (Docker) and basic CI steps.

---

## 4. Design

### 4.1 Overview
A FastAPI-based orchestrator coordinates specialized agents to process an
uploaded case corpus and produce a preliminary case review package. The system
supports parallel and sequential execution with shared state, grounded
evidence, and observable status/logs.

### 4.2 Control Plane
- Client UI calls the FastAPI API Layer, which triggers the Workflow
  Orchestrator.
- Guards and Preconditions validate readiness (documents uploaded, index built),
  then schedule agents.

### 4.3 Data Plane (RAG)
- Documents are chunked and embedded, stored in a Vector Store, retrieved via a
  Retriever, and synthesized through Grounded Generation with Citations.
- Outputs produce Evidence Items with doc/page references.

### 4.4 Agents
| Agent | Responsibility |
|---|---|
| Document Analyst Agent | Creates Summaries and Entities |
| Evidence Retrieval Agent | Produces Evidence Items via the RAG stack |
| Timeline Agent | Builds Timeline Events and flags date conflicts |
| Risk and Review Agent | Emits Risk Flags and a Human Review list |
| Report Coordinator Agent | Aggregates artifacts, identifies Open Questions and Inconsistencies, creates the Final Review Package |

### 4.5 Shared Case State
- Central store for all artifacts: summaries/entities, evidence, timeline
  events, risk flags, final report.
- Persisted in a Relational Database (PostgreSQL); large artifacts optionally
  in Object Storage.

### 4.6 Observability
- Agent Execution Logs feed a Status and Progress dashboard exposed via API for
  per-agent and per-case tracking.

### 4.7 Execution Flow
After document ingest and indexing, Document Analyst and Evidence Retrieval run
in parallel. Timeline and Risk agents follow. Report Coordinator compiles the
final package and publishes via API.

### 4.8 Design Diagram Components (from the diagram)
- Client UI
- API Layer – FastAPI
- Workflow Orchestrator
- Guards and Preconditions
- RAG Stack: Chunk and Embed, Vector Store, Retriever, Grounded Generation with
  Citations
- Specialized Agents: Document Analyst, Evidence Retrieval, Timeline,
  Risk and Review, Report Coordinator
- Shared Case State: Summaries and Entities, Evidence Items, Timeline Events,
  Risk Flags, Open Questions and Inconsistencies, Final Review Package
- Storage: Relational Database, Object Storage (optional)
- Observability and Logs: Agent Execution Logs, Status and Progress

---

## 5. Workflow
1. **Create Case** – `POST /cases` returns `case_id`.
2. **Upload Documents** – `POST /cases/{case_id}/documents` accepts files;
   performs OCR if needed; stores metadata.
3. **Indexing** – Documents are chunked and embedded; vector index built/updated.
4. **Parallel Agents**
   - Document Analyst:
     - Summarizes each document and the corpus.
     - Extracts people, organizations, dates, topics.
   - Evidence Retrieval:
     - Runs retrieval over the vector store.
     - Produces evidence items: passage text + citation metadata.
5. **Dependent Agents**
   - Timeline Agent: normalizes dates; builds chronological events; identifies
     gaps/conflicts.
   - Risk & Review Agent:
     - Flags privilege/confidentiality indicators.
     - Identifies documents requiring human review.
6. **Report Coordinator**
   - Aggregates summaries, entities, timeline, evidence tables, and risk flags.
   - Resolves simple inconsistencies; surfaces unresolved conflicts and open
     questions.
7. **Outputs & Logs**
   - GET endpoints serve status, timeline, report, and agent logs.
   - UI displays progress bars, logs, and artifacts.
8. **Human Review** – Review flagged documents and conflicts; update case notes
   for finalization.

### 5.1 API Endpoints (as stated in the document)
| Method | Path | Purpose |
|---|---|---|
| POST | `/cases` | Create case, returns `case_id` |
| POST | `/cases/{case_id}/documents` | Upload documents (OCR if needed, store metadata) |
| POST | `/cases/{case_id}/run` [OPEN – path name not specified] | Trigger workflow execution |
| GET | `/cases/{case_id}/status` | Status and progress |
| GET | `/cases/{case_id}/timeline` | Timeline events |
| GET | `/cases/{case_id}/report` | Final review package |
| GET | `/cases/{case_id}/logs` | Agent execution logs |
| POST | `/cases/{case_id}/review` [OPEN – not defined in document] | Human review / case notes update |

---

## 6. Test Cases

### 6.1 Positive Test Cases
| # | Name | Input | Expected |
|---|---|---|---|
| P1 | Upload and Process Happy Path | 5 PDFs with clear metadata and dates | Case summary, timeline ordered by date, key individuals extracted, evidence table with citations, zero conflicts, report generated |
| P2 | Parallel Execution | Trigger workflow; verify Document Analyst and Evidence Retrieval run concurrently | Overlapping run windows; statuses show parallelism; artifacts available for subsequent agents |
| P3 | Evidence Citations Present | Query to retrieve passages for a known fact | Evidence items include `doc_id`, page/line references, and passage text |
| P4 | Timeline Normalization | Dates in mixed formats (DD-MM-YYYY, Month Name, ISO) | Unified normalized timeline entries with original spans preserved |
| P5 | Risk Flagging | Document containing "Attorney-Client Privileged" or PII patterns | Risk & Review Agent flags doc with reasons; documents listed for human review |
| P6 | Report Completeness | Full pipeline run | Report contains case summary, timeline, evidence table, key individuals, open questions, and human review list |

### 6.2 Negative Test Cases
| # | Name | Input | Expected |
|---|---|---|---|
| N1 | Corrupted Document | Upload a corrupted PDF | Document flagged failed with error; workflow continues for valid docs; final report notes missing doc |
| N2 | Conflicting Dates | Two documents assert different dates for the same event | Timeline flags conflict; Report lists inconsistency under open questions; status shows conflict detected |
| N3 | Empty Corpus | Create case but upload zero documents; run workflow | Graceful failure with user-facing message; no crash; status indicates no documents |
| N4 | Missing Citations (Guardrail) | Force LLM output without citations | Evidence Agent rejects output; retries; if persistent, marks as failed and logs reason |
| N5 | Oversized File | Upload file beyond size limit | 413 response; case remains intact; other uploads allowed |
| N6 | API Misuse | Run workflow before document upload | 400 with message "No documents uploaded"; nothing scheduled |
| N7 | Partial Agent Failure | Make Evidence Retrieval fail (mock) | Other agents proceed as allowed; Report includes partial results and a failure note; logs show stack trace |

---

## 7. Tools and Technology

### 7.1 Third-Party Tools (from document – details incomplete)
| Tool | Open source / Licensed | URL | Purpose |
|---|---|---|---|
| Azure OpenAI | Azure service | https://azure.microsoft.com/products/ai-services/openai-service | Summarization, grounded generation |
| Azure OpenAI embeddings | Azure service | https://learn.microsoft.com/azure/ai-services/openai/concepts/understand-embeddings | Chunk embedding for RAG |
| FastAPI | Open source | [OPEN] | API layer |
| Vector store (local) | [OPEN] | [OPEN] | Vector index for retrieval |
| PostgreSQL | Open source | [OPEN] | Relational Database for Shared Case State |

### 7.2 Technologies
| Technology | Version |
|---|---|
| Python | [OPEN] |
| FastAPI | [OPEN] |
| Docker | [OPEN] |

### 7.3 Code Repository
GitHub – `hardik-dhanani/Multi Agent Litigation Workspace`

---

## 8. Open Items (not specified in the source document)
| # | Item | Needed by |
|---|---|---|
| O1 | Azure OpenAI deployment name is configured with `OPENAI_MODEL` | Phase 2 |
| O2 | Azure OpenAI embedding deployment name is configured with `OPENAI_EMBEDDING_MODEL` | Phase 2 |
| O3 | Vector store product | Phase 2 |
| O4 | OCR tool for scanned PDFs | Phase 1 |
| O5 | Maximum upload size (for 413 behaviour) | Phase 1 |
| O6 | Retry count for the Missing Citations guardrail | Phase 2 |
| O7 | Workflow trigger endpoint path | Phase 1 |
| O8 | Human review endpoint contract | Phase 5 |
| O9 | Definition of "simple inconsistencies" the Report Coordinator may auto-resolve | Phase 5 |
| O10 | Orchestration approach (custom asyncio vs. framework) | Phase 3 |

---

## 9. Traceability – Requirement to Phase
| Requirement area | Development phase |
|---|---|
| Shared Case State, storage | Phase 0 |
| POST /cases, upload, OCR, guards, 413/400 | Phase 1 |
| RAG stack, citations guardrail | Phase 2 |
| Orchestrator, Document Analyst, Evidence Retrieval, parallelism | Phase 3 |
| Timeline Agent, Risk and Review Agent | Phase 4 |
| Report Coordinator, Human Review | Phase 5 |
| GET endpoints, logs, UI | Phase 6 |
| Test suite (P1–P6, N1–N7), demo script, Docker, CI | Phase 7 |