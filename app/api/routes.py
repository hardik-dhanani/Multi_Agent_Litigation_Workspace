import uuid
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas import (
    AgentLogItem,
    AgentStatus,
    CreateCaseRequest,
    CreateCaseResponse,
    DetailedStatusResponse,
    DocumentUploadResponse,
    DocumentUploadResults,
    PaginatedLogsResponse,
    ReviewRequest,
    ReviewResponse,
    RunResponse,
    StubResponse,
)
from app.config import settings
from app.db.dependencies import get_db
from app.models.shared_state import (
    AgentExecutionLog,
    AgentRun,
    Case,
    CaseStatus,
    Document,
    FinalReport,
    HumanReviewItem,
    Inconsistency,
    TimelineEvent,
)
from app.rag.ocr import OCRProvider, TesseractOCRProvider

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def is_valid_pdf(data: bytes) -> tuple[bool, str, int | None]:
    if not data.startswith(b"%PDF-"):
        raise ValueError("Corrupted or unparseable PDF")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
        return bool(text.strip()), text, len(reader.pages)
    except Exception as exc:
        raise ValueError(f"Corrupted or unparseable PDF: {exc}") from exc


@router.post("/cases", response_model=CreateCaseResponse)
def create_case(payload: CreateCaseRequest | None = None, db: Session = Depends(get_db)):
    case = Case(title=payload.title if payload else None)
    db.add(case)
    db.flush()
    db.add(CaseStatus(case_id=case.case_id))
    db.commit()
    db.refresh(case)
    return CreateCaseResponse(case_id=case.case_id)


@router.post("/cases/{case_id}/documents", response_model=DocumentUploadResults)
async def upload_documents(
    case_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    limit = settings.max_upload_size_mb * 1024 * 1024
    results: list[DocumentUploadResponse] = []
    oversized = False

    for upload in files:
        data = await upload.read()
        if len(data) > limit:
            oversized = True
            continue

        document = Document(
            case_id=case_id,
            file_name=upload.filename or "unnamed",
            content_type=upload.content_type,
            size_bytes=len(data),
            status="uploaded",
            metadata_={"ocr_tool": settings.ocr_tool},
        )

        try:
            if upload.filename and upload.filename.lower().endswith(".pdf"):
                has_text, extracted_text, page_count = is_valid_pdf(data)
                document.page_count = page_count
                if not has_text:
                    document.ocr_applied = True
                    document.status = "ocr_pending"
                    ocr_provider: OCRProvider = TesseractOCRProvider()
                    ocr_provider.extract_text(data, upload.filename or "document.pdf")
            else:
                if not data:
                    raise ValueError("Empty or corrupted file")
                document.status = "uploaded"

            storage_dir = Path("/tmp") / "litigation" / str(case_id)
            storage_dir.mkdir(parents=True, exist_ok=True)
            db.add(document)
            db.flush()
            storage_uri = storage_dir / str(document.doc_id)
            storage_uri.write_bytes(data)
            document.storage_uri = str(storage_uri)
            if document.status == "ocr_pending":
                document.status = "uploaded"
            else:
                document.status = "indexed"
            db.commit()
            db.refresh(document)
            results.append(DocumentUploadResponse(doc_id=document.doc_id, file_name=document.file_name, status=document.status))
        except Exception as exc:
            db.rollback()
            document = Document(
                case_id=case_id,
                file_name=upload.filename or "unnamed",
                content_type=upload.content_type,
                size_bytes=len(data),
                status="failed",
                error_message=str(exc),
                metadata_={"ocr_tool": settings.ocr_tool},
            )
            db.add(document)
            db.commit()
            db.refresh(document)
            results.append(DocumentUploadResponse(doc_id=document.doc_id, file_name=document.file_name, status="failed", error_message=document.error_message))

    status = db.get(CaseStatus, case_id)
    if status and results:
        status.status = "documents_uploaded"
        status.user_message = None
        db.commit()

    if oversized:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds maximum size")
    return DocumentUploadResults(documents=results)


@router.get("/cases/{case_id}/documents")
def list_documents(case_id: uuid.UUID, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    documents = db.scalars(
        select(Document).where(Document.case_id == case_id).order_by(Document.uploaded_at.asc())
    ).all()
    return {"documents": [{
        "doc_id": str(document.doc_id),
        "file_name": document.file_name,
        "size_bytes": document.size_bytes,
        "page_count": document.page_count,
        "status": document.status,
        "error_message": document.error_message,
    } for document in documents]}


@router.post("/cases/{case_id}/run", response_model=RunResponse)
def run_case(case_id: uuid.UUID, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    from app.guards.preconditions import ensure_documents_exist, ensure_index_or_build_stub

    ensure_documents_exist(db, case_id)
    ensure_index_or_build_stub(db, case_id)

    def launch_workflow_sync():
        import asyncio

        from app.db.session import SessionLocal
        from app.orchestrator.workflow import WorkflowOrchestrator

        workflow_db = SessionLocal()
        try:
            workflow = WorkflowOrchestrator(workflow_db)
            asyncio.run(workflow.run(case_id))
        finally:
            workflow_db.close()

    background_tasks.add_task(launch_workflow_sync)
    status = db.get(CaseStatus, case_id)
    return RunResponse(case_id=case_id, status=status.status, index_built=status.index_built)


@router.get("/cases/{case_id}/status", response_model=DetailedStatusResponse)
def get_status(case_id: uuid.UUID, db: Session = Depends(get_db)):
    status = db.get(CaseStatus, case_id)
    if not status:
        raise HTTPException(status_code=404, detail="Case not found")

    runs = db.scalars(
        select(AgentRun).where(AgentRun.case_id == case_id).order_by(AgentRun.started_at.asc(), AgentRun.run_id.asc())
    ).all()
    agents = {}
    for run in runs:
        agents[run.agent_name] = run

    return DetailedStatusResponse(
        case_id=case_id,
        status=status.status,
        overall_status=status.status,
        progress_percent=status.progress_percent,
        conflict_detected=status.conflict_detected,
        user_message=status.user_message,
        agents=[AgentStatus(
            agent_name=agent_name,
            status=run.status,
            started_at=run.started_at.isoformat() if run.started_at else None,
            ended_at=run.ended_at.isoformat() if run.ended_at else None,
            failure_reason=run.failure_reason,
        ) for agent_name, run in agents.items()],
    )


@router.get("/cases/{case_id}/timeline", response_model=StubResponse)
def get_timeline(case_id: uuid.UUID, db: Session = Depends(get_db)):
    rows = db.scalars(
        select(TimelineEvent).where(TimelineEvent.case_id == case_id).order_by(TimelineEvent.normalized_date.asc())
    ).all()
    data = [{
        "event_id": str(row.event_id),
        "event_key": row.event_key,
        "description": row.description,
        "normalized_date": str(row.normalized_date) if row.normalized_date else None,
        "date_precision": row.date_precision,
        "original_span": row.original_span,
        "original_format": row.original_format,
        "page_number": row.page_number,
        "is_conflict": row.is_conflict,
        "is_gap_marker": row.is_gap_marker,
    } for row in rows]
    return StubResponse(case_id=case_id, data=data)


@router.get("/cases/{case_id}/report")
def get_report(case_id: uuid.UUID, format: str = "json", db: Session = Depends(get_db)):
    row = db.scalars(select(FinalReport).where(FinalReport.case_id == case_id).order_by(FinalReport.version.desc())).first()
    if not row:
        return StubResponse(case_id=case_id, data=None)
    if format.lower() == "markdown":
        return {"case_id": str(case_id), "format": "markdown", "data": row.report_markdown}
    return StubResponse(case_id=case_id, data=row.report_json)


@router.get("/cases/{case_id}/logs", response_model=PaginatedLogsResponse)
def get_logs(case_id: uuid.UUID, agent_name: str | None = None, level: str | None = None,
             page: int = 1, page_size: int = 50, db: Session = Depends(get_db)):
    page = max(page, 1)
    page_size = min(max(page_size, 1), 500)
    query = select(AgentExecutionLog).where(AgentExecutionLog.case_id == case_id)
    count_query = select(func.count()).select_from(AgentExecutionLog).where(AgentExecutionLog.case_id == case_id)
    if agent_name:
        query = query.where(AgentExecutionLog.agent_name == agent_name)
        count_query = count_query.where(AgentExecutionLog.agent_name == agent_name)
    if level:
        query = query.where(AgentExecutionLog.level == level.upper())
        count_query = count_query.where(AgentExecutionLog.level == level.upper())

    total = db.scalar(count_query) or 0
    rows = db.scalars(query.order_by(AgentExecutionLog.logged_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    run_ids = {row.run_id for row in rows}
    runs = db.scalars(select(AgentRun).where(AgentRun.run_id.in_(run_ids))).all()
    stacks = {run.run_id: run.stack_trace for run in runs}

    return PaginatedLogsResponse(case_id=case_id, page=page, page_size=page_size, total=total,
        items=[AgentLogItem(log_id=row.log_id, run_id=row.run_id, agent_name=row.agent_name,
                            level=row.level, message=row.message, context=row.context,
                            logged_at=row.logged_at.isoformat(), stack_trace=stacks.get(row.run_id)) for row in rows])


@router.post("/cases/{case_id}/review", response_model=ReviewResponse)
def review_case(case_id: uuid.UUID, payload: ReviewRequest, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    allowed = {"pending", "accepted", "rejected", "needs_more_info"}
    for decision in payload.decisions:
        item = db.get(HumanReviewItem, decision.review_item_id)
        if item and item.case_id == case_id:
            if decision.review_status not in allowed:
                raise HTTPException(status_code=422, detail="Invalid review_status")
            item.review_status = decision.review_status
            item.reviewer = decision.reviewer
            item.reviewer_notes = decision.reviewer_notes
            item.reviewed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)

    for resolution in payload.inconsistency_resolutions:
        inconsistency = db.get(Inconsistency, resolution.inconsistency_id)
        if inconsistency and inconsistency.case_id == case_id:
            inconsistency.resolved = resolution.resolved
            inconsistency.resolution_note = resolution.resolution_note

    if payload.case_notes is not None:
        case.case_notes = payload.case_notes

    if payload.finalize:
        case.finalized_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)

    db.commit()
    return ReviewResponse(case_id=case_id, finalized=payload.finalize)


@router.get("/ui", include_in_schema=False)
def observability_ui():
    from fastapi.responses import HTMLResponse

    html = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Multi-Agent Litigation Preparation Workspace</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{--blue:#2563EB;--red:#DC2626;--green:#16A34A;--amber:#D97706;--ink:#17243b;--muted:#64748b;--line:#e2e8f0;--bg:#f5f7fb}*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,sans-serif;color:var(--ink);background:var(--bg);font-size:14px}.app{min-height:100vh}.topbar{min-height:72px;display:flex;align-items:center;gap:16px;padding:12px 24px;border-bottom:1px solid var(--line);background:#fff}.brand{display:flex;align-items:center;gap:12px}.brandmark{width:40px;height:40px;border-radius:12px;background:#2563eb;color:#fff;display:grid;place-items:center;font-weight:800}.brandtext small{display:block;font-size:11px;font-weight:800;color:#1d4ed8;text-transform:uppercase;letter-spacing:.12em}.brandtext h1{font-size:16px;margin:2px 0 0}.btn{min-height:44px;border:0;border-radius:8px;padding:0 16px;font-weight:700;cursor:pointer;font-family:inherit}.btn.primary{background:var(--blue);color:#fff}.btn.primary:hover{background:#1d4ed8}.btn.neutral{border:1px solid #cbd5e1;background:#fff;color:var(--ink)}.chip{border:1px solid var(--line);background:#f8fafc;border-radius:7px;padding:7px 10px;font-weight:700}.status{border-radius:999px;padding:6px 10px;font-size:12px;font-weight:800}.status.running{background:#eff6ff;color:#1d4ed8}.status.pending{background:#f1f5f9;color:#64748b}.status.succeeded{background:#dcfce7;color:#166534}.progress{display:flex;align-items:center;gap:8px}.track{width:80px;height:6px;border-radius:99px;background:#e2e8f0;overflow:hidden}.fill{height:100%;background:var(--blue);border-radius:99px}.conflict-top{margin-left:auto}.conflict-banner{min-height:44px;border:1px solid #fecaca;border-radius:8px;background:#fef2f2;color:#991b1b;padding:0 12px;display:flex;align-items:center;gap:8px;font-weight:700}.shell{max-width:1680px;margin:auto;padding:24px;display:grid;grid-template-columns:380px minmax(0,1fr);gap:24px}.left{display:grid;align-content:start;gap:20px}.card{border:1px solid var(--line);border-radius:12px;background:#fff;box-shadow:0 2px 5px rgba(23,37,84,.03)}.left .card{padding:16px}.cardtitle{display:flex;align-items:center;gap:8px;margin-bottom:12px}.cardtitle h2{font-size:16px;margin:0}.count{margin-left:auto;border-radius:999px;background:#f1f5f9;padding:5px 8px;font-size:12px;font-weight:700}.drop{width:100%;min-height:92px;border:1.5px dashed #93c5fd;border-radius:8px;background:#f7faff;color:var(--ink);display:grid;place-items:center;padding:10px;font-family:inherit}.drop strong{color:var(--blue)}.drop small{display:block;margin-top:4px;color:var(--muted)}.doclist{list-style:none;margin:8px 0;padding:0}.docrow{min-height:48px;border-bottom:1px solid #f1f5f9;display:flex;align-items:center;gap:8px;padding:5px 0}.docicon{width:32px;height:32px;border-radius:6px;background:#f1f5f9;display:grid;place-items:center}.docinfo{min-width:0;flex:1}.docinfo strong{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.docinfo small{color:var(--muted)}.badge{height:24px;border-radius:999px;padding:5px 8px;display:inline-flex;align-items:center;gap:6px;font-size:11px;font-weight:800;white-space:nowrap}.badge:before{content:"";width:6px;height:6px;border-radius:50%;background:currentColor}.badge.indexed{background:#f0fdf4;color:#166534}.badge.uploaded{background:#f1f5f9;color:#475569}.badge.failed{background:#fef2f2;color:#991b1b;position:relative}.badge.failed:hover:after,.badge.failed:focus:after{content:"Unable to parse PDF";position:absolute;right:0;bottom:29px;background:#0f172a;color:#fff;padding:6px 8px;border-radius:6px}.full{width:100%;margin-top:8px}.stage{margin-top:12px}.stagelabel{font-size:11px;font-weight:800;color:#64748b;text-transform:uppercase;letter-spacing:.04em;margin-bottom:6px}.agents{display:grid;grid-template-columns:1fr 1fr;gap:8px}.agents.one{grid-template-columns:1fr}.agentcard{border:1px solid var(--line);border-radius:8px;background:#f8fafc;padding:10px}.agentname{font-weight:700;margin-bottom:6px}.agentprogress{display:flex;justify-content:space-between;color:var(--muted);font-size:12px;margin:7px 0 5px}.right{min-width:0;overflow:hidden}.tabs{height:56px;border-bottom:1px solid var(--line);display:flex;gap:20px;padding:0 24px;overflow-x:auto}.tab{border:0;border-bottom:2px solid transparent;background:none;color:#64748b;font-weight:700;padding:0 2px;cursor:pointer;white-space:nowrap}.tab.active{color:#1d4ed8;border-bottom-color:#2563eb}.tabcount{margin-left:5px;border-radius:999px;background:#fee2e2;color:#991b1b;padding:3px 7px;font-size:11px}.panel{padding:24px}.panelhead{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:20px}.eyebrow{color:#1d4ed8;font-size:11px;font-weight:800;text-transform:uppercase;letter-spacing:.14em}.panelhead h2{font-size:24px;margin:4px 0}.panelhead p{margin:4px 0;color:var(--muted)}.eventcount{display:flex;align-items:center;gap:8px;border:1px solid var(--line);background:#f8fafc;border-radius:8px;padding:9px 12px;font-weight:700}.timeline{position:relative}.timeline:before{content:"";position:absolute;left:7px;top:8px;bottom:8px;width:1px;background:#bfdbfe}.event{position:relative;padding-left:28px;display:grid;grid-template-columns:140px minmax(0,1fr);gap:16px;border-bottom:1px solid #f1f5f9;min-height:64px;padding-top:12px}.eventdot{position:absolute;left:3px;top:19px;width:9px;height:9px;border-radius:50%;background:#2563eb}.eventdot.alertdot{background:var(--red)}.date strong{display:block}.date span{color:var(--muted)}.eventtitle{font-weight:700}.source{display:flex;gap:6px;align-items:center;color:var(--muted);margin-top:4px}.gap{margin:8px 0 8px 28px;border:1px dashed #cbd5e1;border-radius:8px;background:#f8fafc;color:#64748b;padding:9px 12px}.conflictbox{margin:8px 0;border:1px solid #fecaca;border-radius:8px;background:#fef2f2;color:#991b1b;padding:12px;display:flex;align-items:center;gap:12px}.conflictdates{flex:1}.conflicttitle{font-weight:800}.conflictdates div:last-child{font-size:12px;margin-top:4px}.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:8px}table{width:100%;border-collapse:collapse;text-align:left}th{background:#f8fafc;color:#475569;font-size:12px;text-transform:uppercase}th,td{padding:12px;border-bottom:1px solid var(--line)}tr:last-child td{border-bottom:0}.citation{border:0;border-radius:999px;background:#eff6ff;color:#1d4ed8;font-weight:800;min-height:44px;padding:0 12px}.reportwarning{min-height:44px;border:1px solid #fde68a;border-radius:8px;background:#fffbeb;color:#92400e;padding:10px 12px;font-weight:700;margin-bottom:16px}.toggle{display:flex;gap:8px;margin-bottom:16px}.section{border:1px solid var(--line);border-radius:8px;margin-bottom:8px}.section summary{min-height:44px;padding:13px 16px;font-weight:800;cursor:pointer}.section pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;border-top:1px solid var(--line);background:#f8fafc;padding:16px;font-family:inherit}.reviewgrid{display:grid;gap:12px}.reviewitem{border:1px solid var(--line);border-radius:8px;padding:16px}.reviewitem h3{margin:0 0 8px}.reviewactions{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.reviewitem input,.reviewitem textarea,.notesarea{width:100%;min-height:44px;border:1px solid #cbd5e1;border-radius:8px;padding:10px 12px;font-family:inherit}.reviewitem textarea,.notesarea{min-height:96px}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.stat{border:1px solid var(--line);border-radius:8px;background:#f8fafc;padding:16px}.stat strong{display:block;font-size:24px}.logs{display:grid;gap:8px}.log{border:1px solid var(--line);border-radius:8px;background:#f8fafc;padding:12px}.log details summary{min-height:44px;padding:8px 0;color:#1d4ed8;font-weight:700;cursor:pointer}
@media(max-width:1100px){.topbar{flex-wrap:wrap}.conflict-top{margin-left:0}.shell{grid-template-columns:330px minmax(0,1fr);gap:16px;padding:16px}.tabs{gap:14px}}@media(max-width:760px){.shell{grid-template-columns:1fr}.topbar{padding:10px 16px}.brandtext h1{font-size:14px}.progress{display:none}.tabs{padding:0 16px}.panel{padding:16px}.event{grid-template-columns:110px minmax(0,1fr)}.conflictbox{align-items:flex-start}.stats{grid-template-columns:1fr}}
</style></head><body><div class="app">
<header class="topbar"><div class="brand"><div class="brandmark">⚖</div><div class="brandtext"><small>Litigation workspace</small><h1>Multi-Agent Litigation Preparation</h1></div></div><button class="btn primary" id="createCase">＋ Create Case</button><span class="chip">Case <span id="caseId">—</span></span><span class="status pending" id="status">Pending</span><div class="progress"><div class="track"><div class="fill" id="progress" style="width:0%"></div></div><strong id="progressText">0%</strong></div></header>
<main class="shell"><aside class="left"><section class="card"><div class="cardtitle"><h2>Documents</h2><span class="count" id="docCount">0 files</span></div><input id="files" type="file" multiple hidden><button class="drop" id="drop"><div><strong>Drop files here or browse</strong><small>Files stay in this session</small></div></button><ul class="doclist" id="doclist"></ul><button class="btn primary full" id="runWorkflow">▶ Run Workflow</button></section><section class="card"><div class="cardtitle"><h2>Workflow</h2></div><div class="stage"><div class="stagelabel">Stage 1 · Analysis &amp; retrieval</div><div class="agents"><div class="agentcard"><div class="agentname">Document Analyst</div><span class="status pending">Pending</span></div><div class="agentcard"><div class="agentname">Evidence Retrieval</div><span class="status pending">Pending</span></div></div></div><div class="stage"><div class="stagelabel">Stage 2 · Synthesis &amp; review</div><div class="agents"><div class="agentcard"><div class="agentname">Timeline Agent</div><span class="status pending">Pending</span></div><div class="agentcard"><div class="agentname">Risk and Review</div><span class="status pending">Pending</span></div></div></div><div class="stage"><div class="stagelabel">Stage 3 · Reporting</div><div class="agents one"><div class="agentcard"><div class="agentname">Report Coordinator</div><span class="status pending">Pending</span></div></div></div></section></aside>
<section class="card right"><nav class="tabs" id="tabs"></nav><div class="panel" id="panel"></div></section></main></div>
<script>
const files=[];
const events=[];
const tabs=['Summary','Timeline','Evidence','Risk Flags','Report','Human Review','Logs'];let active='Timeline',docs=[],ran=false,queued=false,decision='',notes='',caseNotes='',finalized=false,format='Markdown',citation=null;
const panel=document.getElementById('panel'),tabsEl=document.getElementById('tabs');
let apiCaseId=null, apiStatus=null, apiReport=null, apiLogs=[], apiHumanReviews=[], apiEvidence=[], apiTimeline=[], workflowRefreshTimer=null;
const documentNames={};
async function apiRequest(path, options={}){const response=await fetch(path,options);let data=null;try{data=await response.json()}catch(error){data=null}if(!response.ok){throw new Error(data?.detail||'Request failed ('+response.status+')')}return data}
function formatBytes(bytes){if(!bytes)return '0 KB';if(bytes<1024*1024)return Math.max(1,Math.round(bytes/1024))+' KB';return (bytes/(1024*1024)).toFixed(1)+' MB'}
async function loadCase(caseId){
try{
const [status,documents,timeline,report,logs]=await Promise.all([apiRequest('/cases/'+caseId+'/status'),apiRequest('/cases/'+caseId+'/documents'),apiRequest('/cases/'+caseId+'/timeline'),apiRequest('/cases/'+caseId+'/report'),apiRequest('/cases/'+caseId+'/logs?page_size=100')]);
if(caseId!==apiCaseId)return;
apiStatus=status;apiTimeline=timeline.data||[];apiReport=report.data||null;apiLogs=logs.items||[];apiEvidence=apiReport?.evidence_table||[];apiHumanReviews=apiReport?.human_review_list||[];
documents.documents.forEach(d=>{documentNames[d.doc_id]=d.file_name});
docs=documents.documents.map(d=>[d.file_name,formatBytes(d.size_bytes),d.page_count??'—',d.status==='indexed'?'Indexed':d.status==='failed'?'Failed':'Uploaded']);renderDocs();
const progress=status.progress_percent||0;document.getElementById('progress').style.width=progress+'%';document.getElementById('progressText').textContent=progress+'%';document.getElementById('status').textContent=(status.status||'pending').replaceAll('_',' ');document.getElementById('status').className='status '+(status.status==='completed'?'succeeded':status.status==='running'?'running':'pending');
document.querySelectorAll('.agentcard').forEach(card=>{const name=card.querySelector('.agentname')?.textContent.toLowerCase().replaceAll(' ','_').replace('_agent','');const run=(status.agents||[]).find(a=>a.agent_name===name);if(run){const badge=card.querySelector('.status');if(badge){badge.textContent=run.status;badge.className='status '+(run.status==='succeeded'?'succeeded':run.status==='running'?'running':'pending')}}});
render();
}catch(error){console.error(error)}
}
function resetCaseView(caseId){
if(workflowRefreshTimer!==null){clearInterval(workflowRefreshTimer);workflowRefreshTimer=null}
apiStatus=null;apiReport=null;apiLogs=[];apiHumanReviews=[];apiEvidence=[];apiTimeline=[];docs=[];files.length=0;events.length=0;
for(const docId of Object.keys(documentNames))delete documentNames[docId];
ran=false;queued=false;decision='';notes='';caseNotes='';finalized=false;format='Markdown';citation=null;active='Timeline';
document.getElementById('caseId').textContent=caseId.slice(0,8);
document.getElementById('status').textContent='Created';document.getElementById('status').className='status pending';
document.getElementById('progress').style.width='0%';document.getElementById('progressText').textContent='0%';document.getElementById('files').value='';
document.querySelectorAll('.agentcard .status').forEach(badge=>{badge.textContent='Pending';badge.className='status pending'});
renderDocs();render();
}
function escapeHtml(value){return String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]))}
function renderDocs(){document.getElementById('docCount').textContent=docs.length+' files';document.getElementById('doclist').innerHTML=docs.map(d=>'<li class="docrow"><div class="docicon">▧</div><div class="docinfo"><strong title="'+d[0]+'">'+d[0]+'</strong><small>'+d[1]+' · '+d[2]+' pages</small></div><span class="badge '+d[3].toLowerCase()+'" tabindex="'+(d[3]=='Failed'?0:-1)+'">'+d[3]+'</span></li>').join('')}
function conflictBox(){return '<div class="conflictbox"><div>⚠</div><div class="conflictdates"><div class="conflicttitle">Conflicting settlement meeting dates</div><div>18-06-2024 (04_meeting_minutes.pdf) vs 25-06-2024 (07_witness_statement_raman.pdf)</div></div><button class="btn neutral" id="sendReview">'+(queued?'Open review':'Send to review')+'</button></div>'}
function head(title,subtitle,badge){return '<div class="panelhead"><div><div class="eyebrow">Case analysis</div><h2>'+title+'</h2><p>'+subtitle+'</p></div>'+badge+'</div>'}
function render(){tabsEl.innerHTML=tabs.map(t=>'<button class="tab '+(t==active?'active':'')+'" data-tab="'+t+'">'+t+'</button>').join('');let html='';
if(active=='Timeline'){const rows=apiTimeline.map(row=>{const normalized=row.normalized_date||'Unknown';const original=row.original_span||row.description||'';return [normalized,original,row.description||'',row.page_number||'—',row.is_conflict]});
html=head('Case Timeline','Chronological events extracted from case documents.','<span class="eventcount">◷ '+rows.length+' events</span>')+'<div class="timeline">'+(rows.length?rows.map((row,i)=>'<div class="event"><span class="eventdot '+(row[4]?'alertdot':'')+'"></span><div class="date"><strong>'+row[0]+'</strong><span>'+row[1]+'</span></div><div><div class="eventtitle">'+row[2]+'</div><div class="source">▧ Timeline record · p. '+row[3]+'</div></div></div>').join(''):'<div class="gap">No timeline events available.</div>')+'</div>';
}
if(active=='Evidence'){
html=head('Evidence','Source passages and citations supporting the case.','')+'<div class="tablewrap"><table><thead><tr><th>Claim</th><th>Passage</th><th>Document</th><th>Page/Line</th><th>Relevance</th></tr></thead><tbody>'+apiEvidence.map((item,i)=>'<tr><td><strong>'+escapeHtml(item.claim||'Evidence item')+'</strong></td><td>'+escapeHtml(item.passage_text||'')+'</td><td>'+escapeHtml(documentNames[item.doc_id]||item.doc_id||'Unknown')+'</td><td><button class="citation" data-cite="'+i+'">p. '+escapeHtml(String(item.page||'—'))+' · l. '+escapeHtml(String(item.line_reference||'—'))+'</button></td><td>'+escapeHtml(item.relevance_score!=null?String(item.relevance_score):'High')+'</td></tr>').join('')+'</tbody></table></div>'+(!apiEvidence.length?' <div class="gap">No evidence available.</div>':'')+(citation!==null&&apiEvidence[citation]?'<p class="gap">Citation: '+escapeHtml(documentNames[apiEvidence[citation].doc_id]||apiEvidence[citation].doc_id||'Unknown')+', page '+escapeHtml(String(apiEvidence[citation].page||'—'))+'</p>':'');
}
if(active=='Report'){
const failed=docs.filter(d=>d[3]=='Failed').length;
const report=apiReport||{};
const sections=[['Case Summary',report.case_summary||null],['Timeline',report.timeline||null],['Evidence Table',report.evidence_table||null],['Key Individuals',report.key_individuals||null],['Open Questions and Inconsistencies',report.open_questions||null],['Human Review List',report.human_review_list||null]];
html=(failed||report.is_partial?'<div class="reportwarning">⚠ Partial results – '+(failed||1)+' document'+((failed||1)==1?'':'s')+' failed</div>':'')+head('Final Review Package','Review and inspect the generated case report.','')+'<div class="toggle"><button class="btn '+(format=='Markdown'?'primary':'neutral')+'" data-format="Markdown">Markdown</button><button class="btn '+(format=='JSON'?'primary':'neutral')+'" data-format="JSON">JSON</button></div>'+sections.map((s,i)=>'<details class="section" '+(i==0?'open':'')+'><summary>'+s[0]+'</summary><pre>'+escapeHtml(format=='JSON'?JSON.stringify({section:s[0],content:s[1]},null,2):'## '+s[0]+'\n\n'+(typeof s[1]=='object'?JSON.stringify(s[1],null,2):String(s[1]||'No results available.')) )+'</pre></details>').join('');
}
if(active=='Human Review'){
const items=apiHumanReviews||[];
html=head('Human Review','Resolve flagged items before finalizing the case.','')+'<div class="reviewgrid">'+(items.length?items.map(item=>'<div class="reviewitem" data-review-id="'+item.review_item_id+'"><h3>'+escapeHtml(item.reason||'Review item')+'</h3><p>Status: '+escapeHtml(item.review_status||'pending')+'</p><div class="reviewactions"><button class="btn neutral" data-decision="accepted">Accept</button><button class="btn neutral" data-decision="rejected">Reject</button><button class="btn neutral" data-decision="needs_more_info">Needs more info</button></div><label><strong>Reviewer notes</strong><input class="review-notes" placeholder="Add your reasoning"></label></div>').join(''):'<div class="reviewitem"><h3>No items awaiting review</h3><p>No conflicts or documents have been sent for review.</p></div>')+'<label><strong>Case notes</strong><textarea class="notesarea" id="caseNotes" placeholder="Add case-level notes">'+escapeHtml(caseNotes)+'</textarea></label><div><button class="btn primary" id="finalize" '+(!apiCaseId||!items.length||finalized?'disabled':'')+'>'+ (finalized?'Case finalized':'Finalize Case')+'</button></div></div>';
}
if(active=='Summary'){const conflicts=(apiStatus?.conflict_detected?1:0)+(apiTimeline.filter(e=>e.is_conflict).length?apiTimeline.filter(e=>e.is_conflict).length:0);html=head('Summary','A snapshot of the current case.','')+'<div class="stats"><div class="stat"><strong>'+docs.length+'</strong>Documents</div><div class="stat"><strong>'+apiTimeline.length+'</strong>Timeline events</div><div class="stat"><strong>'+conflicts+'</strong>Date conflicts</div></div>'}
if(active=='Risk Flags'){html=head('Risk Flags','Inconsistencies identified in the source documents.','')+(apiStatus?.conflict_detected?'<div class="conflictbox"><div>⚠</div><div class="conflictdates"><div class="conflicttitle">Date inconsistency detected</div><div>Review the Timeline or Human Review tab.</div></div></div>':'<div class="gap">No risk flags identified.</div>')}
if(active=='Logs'){html=head('Logs','Workflow activity for this session.','')+'<div class="logs">'+(apiLogs.length?apiLogs.map(log=>'<div class="log"><strong>'+escapeHtml(log.logged_at||'')+' · '+escapeHtml(log.agent_name||'')+'</strong><div>'+escapeHtml(log.message||'')+'</div>'+ (log.stack_trace?'<details><summary>View stack trace</summary><code>'+escapeHtml(log.stack_trace)+'</code></details>':'')+'</div>').join(''):'<div class="log">No workflow activity yet.</div>')+'</div>'}
panel.innerHTML=html;bind();}
function bind(){tabsEl.queryAll='';tabsEl.querySelectorAll('.tab').forEach(b=>b.onclick=()=>{active=b.dataset.tab;render()});document.querySelectorAll('[data-format]').forEach(b=>b.onclick=()=>{format=b.dataset.format;render()});document.querySelectorAll('[data-cite]').forEach(b=>b.onclick=()=>{citation=Number(b.dataset.cite);render()});document.querySelectorAll('[data-decision]').forEach(b=>b.onclick=()=>{decision=b.dataset.decision;queued=true;b.parentElement.querySelectorAll('[data-decision]').forEach(s=>s.className='btn neutral');b.className='btn primary'})
const send=document.getElementById('sendReview');if(send)send.onclick=()=>{queued=true;active='Human Review';render()};const rn=document.getElementById('reviewNotes');if(rn)rn.oninput=e=>notes=e.target.value;const cn=document.getElementById('caseNotes');if(cn)cn.oninput=e=>caseNotes=e.target.value;const fin=document.getElementById('finalize');if(fin)fin.onclick=async()=>{try{const decisions=[...document.querySelectorAll('.reviewitem[data-review-id]')].map(item=>{const id=item.dataset.reviewId;const selected=item.querySelector('.btn.primary')?.dataset.decision;const reviewerNotes=item.querySelector('.review-notes')?.value||null;return selected?{review_item_id:id,review_status:selected,reviewer:null,reviewer_notes:reviewerNotes}:null}).filter(Boolean);await apiRequest('/cases/'+apiCaseId+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({decisions,case_notes:document.getElementById('caseNotes')?.value||null,finalize:true})});finalized=true;await loadCase(apiCaseId);document.getElementById('status').textContent='Finalized';document.getElementById('status').className='status succeeded';render()}catch(error){alert(error.message)}};
document.getElementById('drop').onclick=()=>document.getElementById('files').click();
document.getElementById('files').onchange=async e=>{if(!apiCaseId){alert('Create a case first.');e.target.value='';return}try{const form=new FormData();for(const f of e.target.files)form.append('files',f,f.name);const result=await apiRequest('/cases/'+apiCaseId+'/documents',{method:'POST',body:form});await loadCase(apiCaseId);for(const item of result.documents||[])if(item.error_message)console.warn(item.error_message);e.target.value=''}catch(error){alert(error.message)}};
document.getElementById('runWorkflow').onclick=async()=>{
if(!apiCaseId){alert('Create a case first.');return}
const workflowCaseId=apiCaseId;
try{
await apiRequest('/cases/'+workflowCaseId+'/run',{method:'POST'});
if(apiCaseId!==workflowCaseId)return;
ran=true;document.getElementById('status').textContent='Running';document.getElementById('status').className='status running';
const timer=setInterval(()=>loadCase(workflowCaseId).then(()=>{if(apiCaseId!==workflowCaseId||(apiStatus&&(apiStatus.status==='completed'||apiStatus.status==='completed_with_warnings'||apiStatus.status==='failed'))){clearInterval(timer);if(workflowRefreshTimer===timer)workflowRefreshTimer=null}}),1500);
workflowRefreshTimer=timer;
}catch(error){alert(error.message)}
};
document.getElementById('createCase').onclick=async()=>{
try{
const result=await apiRequest('/cases',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
apiCaseId=result.case_id;resetCaseView(apiCaseId);await loadCase(apiCaseId);
}catch(error){alert(error.message)}
};
}
renderDocs();render();
</script></body></html>'''
    return HTMLResponse(content=html)
