"""Meetings router - Upload, summarize, and manage meetings."""
import io
import json
import uuid
from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Query
from backend.models.meeting import MeetingCreate, MeetingResponse, MeetingUpdate
from backend.services.db_service import get_db_service
from backend.agents.summarizer_agent import SummarizerAgent
from backend.agents.action_item_agent import ActionItemAgent
from backend.agents.rag_agent import RAGAgent

router = APIRouter(prefix="/api/meetings", tags=["meetings"])


def extract_text_from_pdf(content: bytes) -> str:
    """Extract text from PDF file bytes."""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(io.BytesIO(content))
        text_parts = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                text_parts.append(text)
        return "\n\n".join(text_parts)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse PDF: {str(e)}")


def extract_text_from_docx(content: bytes) -> str:
    """Extract text from DOCX file bytes."""
    try:
        from docx import Document
        doc = Document(io.BytesIO(content))
        text_parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)
        return "\n\n".join(text_parts)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse DOCX: {str(e)}")


@router.post("/upload")
async def upload_meeting(
    title: str = Form(...),
    project: str | None = Form(None),
    transcript: UploadFile = File(...),
):
    """Upload a meeting transcript. Supports .txt, .pdf, .docx, .doc files."""
    db = get_db_service()
    rag = RAGAgent()
    
    content = await transcript.read()
    filename = (transcript.filename or "").lower()
    
    # Extract text based on file type
    if filename.endswith(".pdf"):
        transcript_text = extract_text_from_pdf(content)
    elif filename.endswith(".docx") or filename.endswith(".doc"):
        transcript_text = extract_text_from_docx(content)
    else:
        # Default: treat as plain text (covers .txt, .md, etc.)
        try:
            transcript_text = content.decode("utf-8")
        except UnicodeDecodeError:
            transcript_text = content.decode("latin-1")
    
    if not transcript_text.strip():
        raise HTTPException(status_code=400, detail="No text content found in uploaded file")
    
    meeting_id = f"meeting_{uuid.uuid4().hex[:8]}"
    
    # Save to database
    await db.save_meeting(
        meeting_id=meeting_id,
        title=title,
        project=project,
        transcript=transcript_text,
    )
    
    # Index for RAG
    await rag.index_meeting(meeting_id, transcript_text)
    
    return {"meeting_id": meeting_id, "status": "uploaded", "title": title}


@router.post("", response_model=dict)
async def create_meeting(meeting: MeetingCreate):
    """Create a meeting from text."""
    db = get_db_service()
    rag = RAGAgent()
    
    meeting_id = meeting.meeting_id or f"meeting_{uuid.uuid4().hex[:8]}"
    
    await db.save_meeting(
        meeting_id=meeting_id,
        title=meeting.title,
        project=meeting.project,
        transcript=meeting.transcript,
    )
    
    await rag.index_meeting(meeting_id, meeting.transcript)
    
    return {"meeting_id": meeting_id, "status": "created"}


@router.get("")
async def list_meetings(limit: int = 20):
    """List all meetings."""
    db = get_db_service()
    meetings = await db.get_all_meetings(limit)
    
    return {
        "meetings": [
            {
                "meeting_id": m.get("meeting_id"),
                "title": m.get("title"),
                "project": m.get("project"),
                "has_summary": m.get("summary") is not None,
                "created_at": m.get("created_at"),
            }
            for m in meetings
        ]
    }


@router.get("/{meeting_id}")
async def get_meeting(meeting_id: str):
    """Get a specific meeting."""
    db = get_db_service()
    meeting = await db.get_meeting(meeting_id)
    
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    return meeting


@router.post("/{meeting_id}/summarize")
async def summarize_meeting(meeting_id: str, focus_areas: list[str] | None = None):
    """Summarize a meeting."""
    db = get_db_service()
    summarizer = SummarizerAgent()
    
    meeting = await db.get_meeting(meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    transcript = meeting.get("transcript", "")
    if not transcript:
        raise HTTPException(status_code=400, detail="Meeting has no transcript")
    
    try:
        summary = await summarizer.summarize(transcript, focus_areas)
    except Exception as exc:
        return {
            "meeting_id": meeting_id,
            "summary": None,
            "status": "model_unavailable",
            "provider": "ollama",
            "message": (
                "Meeting summarizer is not available yet. The frontend is ready, "
                "but the summarization runtime is not configured."
            ),
            "error": str(exc),
        }
    
    # Store the raw summary text from Ollama
    summary_str = str(summary)
    
    # Update meeting with summary
    await db.save_meeting(
        meeting_id=meeting_id,
        title=meeting.get("title", ""),
        project=meeting.get("project"),
        transcript=transcript,
        summary=summary_str,
    )
    
    return {"meeting_id": meeting_id, "summary": summary_str}


@router.post("/{meeting_id}/action-items")
async def extract_action_items(meeting_id: str, assignee: str | None = None):
    """Extract action items from a meeting."""
    db = get_db_service()
    extractor = ActionItemAgent()
    
    meeting = await db.get_meeting(meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    transcript = meeting.get("transcript", "")
    if not transcript:
        raise HTTPException(status_code=400, detail="Meeting has no transcript")
    
    try:
        items = await extractor.extract(transcript, assignee)
    except Exception as exc:
        return {
            "meeting_id": meeting_id,
            "action_items": [],
            "status": "model_unavailable",
            "provider": "ollama",
            "message": (
                "Action-item extraction is not available yet. The frontend is ready, "
                "but the extraction runtime is not configured."
            ),
            "error": str(exc),
        }
    
    # Store the raw action items text from Ollama
    await db.save_meeting(
        meeting_id=meeting_id,
        title=meeting.get("title", ""),
        project=meeting.get("project"),
        transcript=transcript,
        action_items=str(items),
    )
    
    return {"meeting_id": meeting_id, "action_items": str(items)}


@router.patch("/{meeting_id}")
async def update_meeting(meeting_id: str, update: MeetingUpdate):
    """Update fields of a meeting (title, transcript, project).
    
    If transcript is updated, the meeting will be re-indexed for RAG search.
    """
    db = get_db_service()
    rag = RAGAgent()
    existing = await db.get_meeting(meeting_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Meeting not found")
    
    # Merge updates with existing data
    new_title = update.title if update.title is not None else existing.get("title", "")
    new_transcript = update.transcript if update.transcript is not None else existing.get("transcript", "")
    new_project = update.project if update.project is not None else existing.get("project")
    
    # Save updated meeting (clears summary/action_items if transcript changed)
    if update.transcript is not None:
        # Transcript changed - clear AI-generated content and re-index
        await db.save_meeting(
            meeting_id=meeting_id,
            title=new_title,
            project=new_project,
            transcript=new_transcript,
            summary=None,
            action_items=None,
        )
        await rag.index_meeting(meeting_id, new_transcript)
    else:
        # Only title/project changed
        if update.title is not None:
            await db.update_meeting_title(meeting_id, new_title)
        # Note: project updates would need a separate DB method if needed
    
    return {
        "meeting_id": meeting_id,
        "title": new_title,
        "transcript_updated": update.transcript is not None,
    }


@router.delete("/{meeting_id}")
async def delete_meeting(meeting_id: str):
    """Delete a meeting and its related data."""
    db = get_db_service()
    await db.delete_meeting(meeting_id)
    return {"status": "deleted", "meeting_id": meeting_id}


@router.get("/search")
async def search_meetings_endpoint(query: str = Query(...), limit: int = Query(10, ge=1, le=50)):
    """Semantic search over meetings using RAGAgent.

    Returns the most relevant meeting chunks with their parent meeting info.
    """
    rag = RAGAgent()
    results = await rag.search_meetings(query, limit)
    # RAGAgent.search_meetings returns chunk-level results from DB
    return {"results": results, "query": query}


@router.get("/action-items/board")
async def global_action_items_board(limit: int = 200):
    """Return a global view of action items across meetings.

    Uses the stored action_items field on meetings; the frontend can
    further parse this into structured items.
    """
    db = get_db_service()
    meetings = await db.get_all_meetings(limit)
    items: list[dict] = []
    for m in meetings:
        action_items = m.get("action_items")
        if not action_items:
            continue
        items.append(
            {
                "meeting_id": m.get("meeting_id"),
                "title": m.get("title"),
                "project": m.get("project"),
                "action_items": action_items,
            }
        )
    return {"items": items}
