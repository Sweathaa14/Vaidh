
import json
import sqlite3
import uuid
import urllib.request
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access, require_editor

router = APIRouter(tags=["AI Proposals"])

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL = "gemma3:4b"


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def now():
    return datetime.now(timezone.utc).isoformat()


def initialize():
    db = get_connection()
    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS ai_proposals (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                branch_id TEXT,
                input_revision_id TEXT NOT NULL,
                selected_text TEXT NOT NULL,
                instruction TEXT NOT NULL,
                proposed_text TEXT,
                status TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        db.commit()
    finally:
        db.close()


initialize()


class ProposalRequest(BaseModel):
    revision_id: str
    branch_id: str | None = None
    selected_text: str = Field(min_length=1)
    instruction: str = Field(min_length=1)


def get_document(db, document_id):
    doc = db.execute(
        "SELECT * FROM documents WHERE id=? AND is_active=1",
        (document_id,)
    ).fetchone()

    if not doc:
        raise HTTPException(404, "Document not found")

    return doc


def latest_revision(db, document_id, branch_id):
    if branch_id:
        branch = db.execute(
            """SELECT * FROM branches
               WHERE id=? AND document_id=? AND is_active=1""",
            (branch_id, document_id)
        ).fetchone()

        if not branch:
            raise HTTPException(404, "Branch not found")

        return db.execute("""
            SELECT * FROM branch_revisions
            WHERE branch_id=?
            ORDER BY CAST(version_number AS INTEGER) DESC
            LIMIT 1
        """, (branch_id,)).fetchone()

    return db.execute("""
        SELECT * FROM document_revisions
        WHERE document_id=?
        ORDER BY CAST(version_number AS INTEGER) DESC
        LIMIT 1
    """, (document_id,)).fetchone()


def generate_rewrite(selected_text, instruction):
    prompt = f"""You are a legal document rewriting assistant.

Rewrite only the selected text according to the instruction.
Preserve legal meaning unless explicitly instructed otherwise.
Do not invent facts, dates, parties or monetary values.
Return only the rewritten text without explanations or markdown.

Instruction:
{instruction}

Selected text:
{selected_text}
"""

    payload = json.dumps({
        "model": MODEL,
        "prompt": prompt,
        "stream": False
    }).encode("utf-8")

    request = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
        return result["response"].strip()
    except Exception as error:
        raise HTTPException(
            503,
            "Local AI generation failed. Check that Ollama is running and Gemma 3 4B is available."
        ) from error


@router.post("/documents/{document_id}/ai-proposals")
def create_proposal(
    document_id: str,
    data: ProposalRequest,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)
    if not user:
        raise HTTPException(401, "Login required")

    db = get_connection()

    try:
        document = get_document(db, document_id)
        require_editor(user, document["matter_id"])

        revision = latest_revision(db, document_id, data.branch_id)

        if not revision or revision["id"] != data.revision_id:
            raise HTTPException(409, "Document revision is outdated")

        if revision["content"].count(data.selected_text) != 1:
            raise HTTPException(
                400,
                "Selected text must match exactly once in the revision"
            )

        proposal_id = str(uuid.uuid4())

        db.execute("""
            INSERT INTO ai_proposals
            VALUES (?, ?, ?, ?, ?, ?, NULL, 'running', ?, ?)
        """, (
            proposal_id,
            document_id,
            data.branch_id,
            data.revision_id,
            data.selected_text,
            data.instruction,
            user["id"],
            now()
        ))
        db.commit()

        rewritten = generate_rewrite(
            data.selected_text,
            data.instruction
        )

        current_user = get_current_user(vaidh_session)
        if not current_user:
            raise HTTPException(401, "Session expired during AI generation")

        require_editor(current_user, document["matter_id"])

        revision = latest_revision(db, document_id, data.branch_id)

        if not revision or revision["id"] != data.revision_id:
            db.execute(
                "UPDATE ai_proposals SET status='stale' WHERE id=?",
                (proposal_id,)
            )
            db.commit()
            raise HTTPException(409, "Document changed during AI generation")

        db.execute("""
            UPDATE ai_proposals
            SET proposed_text=?, status='waiting_review'
            WHERE id=?
        """, (rewritten, proposal_id))

        db.commit()

        return {
            "proposal_id": proposal_id,
            "original_text": data.selected_text,
            "proposed_text": rewritten,
            "status": "waiting_review"
        }

    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise HTTPException(500, "Unable to create AI proposal")
    finally:
        db.close()


@router.get("/documents/{document_id}/ai-proposals")
def list_proposals(
    document_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)
    if not user:
        raise HTTPException(401, "Login required")

    db = get_connection()

    try:
        document = get_document(db, document_id)
        require_matter_access(user, document["matter_id"])

        rows = db.execute("""
            SELECT * FROM ai_proposals
            WHERE document_id=?
            ORDER BY created_at DESC
        """, (document_id,)).fetchall()

        return [dict(row) for row in rows]
    finally:
        db.close()


@router.post("/ai-proposals/{proposal_id}/accept")
def accept_proposal(
    proposal_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)
    if not user:
        raise HTTPException(401, "Login required")

    db = get_connection()

    try:
        db.execute("BEGIN IMMEDIATE")

        proposal = db.execute(
            "SELECT * FROM ai_proposals WHERE id=?",
            (proposal_id,)
        ).fetchone()

        if not proposal:
            raise HTTPException(404, "Proposal not found")

        document = get_document(db, proposal["document_id"])
        require_editor(user, document["matter_id"])

        if proposal["status"] != "waiting_review":
            raise HTTPException(409, "Proposal cannot be accepted")

        revision = latest_revision(
            db,
            proposal["document_id"],
            proposal["branch_id"]
        )

        if not revision or revision["id"] != proposal["input_revision_id"]:
            raise HTTPException(409, "Proposal is outdated")

        if revision["content"].count(proposal["selected_text"]) != 1:
            raise HTTPException(409, "Original selection has changed")

        updated_content = revision["content"].replace(
            proposal["selected_text"],
            proposal["proposed_text"],
            1
        )

        new_id = str(uuid.uuid4())
        version = int(revision["version_number"]) + 1

        if proposal["branch_id"]:
            db.execute("""
                INSERT INTO branch_revisions
                (id, branch_id, version_number, content, created_by,
                 change_note, parent_revision_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                new_id,
                proposal["branch_id"],
                version,
                updated_content,
                user["id"],
                "Accepted AI rewrite",
                revision["id"],
                now()
            ))
        else:
            db.execute("""
                INSERT INTO document_revisions
                (id, document_id, version_number, content, created_at,
                 created_by, change_note, parent_revision_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                new_id,
                proposal["document_id"],
                str(version),
                updated_content,
                now(),
                user["id"],
                "Accepted AI rewrite",
                revision["id"]
            ))

        db.execute(
            "UPDATE ai_proposals SET status='completed' WHERE id=?",
            (proposal_id,)
        )

        db.commit()

        return {
            "status": "completed",
            "revision_id": new_id,
            "version": version
        }

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("/ai-proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)
    if not user:
        raise HTTPException(401, "Login required")

    db = get_connection()

    try:
        proposal = db.execute(
            "SELECT * FROM ai_proposals WHERE id=?",
            (proposal_id,)
        ).fetchone()

        if not proposal:
            raise HTTPException(404, "Proposal not found")

        document = get_document(db, proposal["document_id"])
        require_editor(user, document["matter_id"])

        if proposal["status"] != "waiting_review":
            raise HTTPException(409, "Proposal cannot be rejected")

        db.execute(
            "UPDATE ai_proposals SET status='rejected' WHERE id=?",
            (proposal_id,)
        )
        db.commit()

        return {"status": "rejected"}

    finally:
        db.close()
