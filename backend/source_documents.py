
import sqlite3
import uuid
import hashlib

from pathlib import Path
from io import BytesIO

from fastapi import (
    APIRouter,
    UploadFile,
    File,
    Cookie,
    HTTPException,
    Form
)
from fastapi.responses import FileResponse
from docx import Document as DocxDocument
from pypdf import PdfReader

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access, require_editor
from audit import record_activity


router = APIRouter(tags=["Source Documents"])

STORAGE_DIR = Path(__file__).parent / "source_files"
ALLOWED_EXTENSIONS = {".docx", ".pdf"}
MAX_FILE_SIZE = 25 * 1024 * 1024


def initialize_source_table():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS document_sources (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                stored_path TEXT NOT NULL,
                file_type TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                source_version TEXT NOT NULL,
                uploaded_by TEXT NOT NULL,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                is_archived INTEGER DEFAULT 0,
                extraction_status TEXT DEFAULT 'completed',
                revision_id TEXT,
                FOREIGN KEY (document_id) REFERENCES documents(id),
                FOREIGN KEY (uploaded_by) REFERENCES users(id)
            )
        """)

        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(document_sources)"
            ).fetchall()
        }

        if "revision_id" not in columns:
            connection.execute("""
                ALTER TABLE document_sources
                ADD COLUMN revision_id TEXT
            """)

        connection.commit()

    finally:
        connection.close()


initialize_source_table()


def extract_text(file_bytes, extension):
    if extension == ".docx":
        document = DocxDocument(BytesIO(file_bytes))

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
            if paragraph.text.strip()
        ]

        for table in document.tables:
            for row in table.rows:
                paragraphs.append(
                    " | ".join(cell.text for cell in row.cells)
                )

        return "\n".join(paragraphs)

    if extension == ".pdf":
        reader = PdfReader(BytesIO(file_bytes))

        return "\n\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    raise HTTPException(
        status_code=415,
        detail="Only DOCX and PDF files are supported"
    )


@router.post("/matters/{matter_id}/sources/upload")
async def upload_source_document(
    matter_id: str,
    file: UploadFile = File(...),
    folder_id: str | None = Form(default=None),
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    require_editor(user, matter_id)

    # Validate that the selected folder belongs to this matter.
    if folder_id:
        check_connection = sqlite3.connect(DATABASE_PATH)
        check_connection.row_factory = sqlite3.Row

        try:
            folder = check_connection.execute(
                """
                SELECT id FROM folders
                WHERE id = ? AND matter_id = ?
                """,
                (folder_id, matter_id)
            ).fetchone()

            if not folder:
                raise HTTPException(
                    status_code=400,
                    detail="Folder does not belong to this matter"
                )

        finally:
            check_connection.close()

    original_filename = Path(file.filename or "").name

    if not original_filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is required"
        )

    extension = Path(original_filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Only DOCX and PDF files are supported"
        )

    file_bytes = await file.read(MAX_FILE_SIZE + 1)

    if len(file_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="File size must not exceed 25 MB"
        )

    if not file_bytes:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty"
        )

    try:
        extracted_content = extract_text(file_bytes, extension)

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=422,
            detail="Could not extract document text"
        )

    document_id = str(uuid.uuid4())
    revision_id = str(uuid.uuid4())
    source_id = str(uuid.uuid4())

    file_hash = hashlib.sha256(file_bytes).hexdigest()

    matter_directory = STORAGE_DIR / matter_id
    matter_directory.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{source_id}{extension}"
    stored_path = matter_directory / stored_filename

    try:
        stored_path.write_bytes(file_bytes)

        connection = sqlite3.connect(DATABASE_PATH)
        connection.execute("PRAGMA foreign_keys = ON")

        try:
            connection.execute("BEGIN IMMEDIATE")

            connection.execute(
                """
                INSERT INTO documents
                (id, matter_id, title, file_path, folder_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    document_id,
                    matter_id,
                    original_filename,
                    str(stored_path),
                    folder_id
                )
            )

            connection.execute(
                """
                INSERT INTO document_revisions
                (
                    id, document_id, version_number,
                    content, created_by, change_note,
                    parent_revision_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    revision_id,
                    document_id,
                    "1",
                    extracted_content,
                    user["id"],
                    "Initial text extracted from original source file",
                    None
                )
            )

            connection.execute(
                """
                INSERT INTO document_sources
                (
                    id, document_id, original_filename,
                    stored_path, file_type, sha256,
                    source_version, uploaded_by,
                    extraction_status, revision_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    document_id,
                    original_filename,
                    str(stored_path),
                    extension.lstrip("."),
                    file_hash,
                    "1",
                    user["id"],
                    "completed" if extracted_content.strip()
                    else "no_extractable_text",
                    revision_id
                )
            )

            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    except Exception:
        if stored_path.exists():
            stored_path.unlink()
        raise

    record_activity(
        matter_id=matter_id,
        user_id=user["id"],
        action="source_uploaded",
        description=f"Uploaded source document: {original_filename}",
        entity_type="document_source",
        entity_id=source_id
    )

    return {
        "message": "Original source uploaded successfully",
        "source_id": source_id,
        "document_id": document_id,
        "revision_id": revision_id,
        "matter_id": matter_id,
        "folder_id": folder_id,
        "original_filename": original_filename,
        "file_type": extension.lstrip("."),
        "sha256": file_hash,
        "extraction_status": (
            "completed" if extracted_content.strip()
            else "no_extractable_text"
        ),
        "extracted_text_length": len(extracted_content)
    }


@router.get("/matters/{matter_id}/sources")
def list_source_documents(
    matter_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    require_matter_access(user, matter_id)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        rows = connection.execute(
            """
            SELECT
                s.id AS source_id,
                d.id AS document_id,
                d.matter_id,
                d.folder_id,
                s.original_filename,
                s.file_type,
                s.sha256,
                s.source_version,
                s.revision_id,
                s.uploaded_at,
                s.extraction_status,
                s.uploaded_by
            FROM document_sources s
            JOIN documents d ON d.id = s.document_id
            WHERE d.matter_id = ?
              AND s.is_archived = 0
            ORDER BY s.uploaded_at ASC
            """,
            (matter_id,)
        ).fetchall()

        sources = [dict(row) for row in rows]

        return {
            "matter_id": matter_id,
            "total_sources": len(sources),
            "sources": sources
        }

    finally:
        connection.close()


@router.patch("/sources/{source_id}/archive")
def archive_source_document(
    source_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        source = connection.execute(
            """
            SELECT
                s.id,
                s.original_filename,
                s.is_archived,
                d.matter_id
            FROM document_sources s
            JOIN documents d ON d.id = s.document_id
            WHERE s.id = ?
            """,
            (source_id,)
        ).fetchone()

        if not source:
            raise HTTPException(
                status_code=404,
                detail="Source document not found"
            )

        require_editor(user, source["matter_id"])

        if source["is_archived"]:
            raise HTTPException(
                status_code=409,
                detail="Source document is already archived"
            )

        connection.execute(
            """
            UPDATE document_sources
            SET is_archived = 1
            WHERE id = ?
            """,
            (source_id,)
        )

        connection.commit()

        matter_id = source["matter_id"]
        filename = source["original_filename"]

    finally:
        connection.close()

    record_activity(
        matter_id=matter_id,
        user_id=user["id"],
        action="source_archived",
        description=f"Archived source document: {filename}",
        entity_type="document_source",
        entity_id=source_id
    )

    return {
        "message": "Source document archived successfully",
        "source_id": source_id,
        "matter_id": matter_id
    }


@router.get("/sources/{source_id}/text")
def get_source_text(
    source_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        source = connection.execute(
            """
            SELECT
                s.id AS source_id,
                s.document_id,
                s.original_filename,
                s.file_type,
                s.sha256,
                s.source_version,
                s.revision_id,
                s.uploaded_at,
                s.extraction_status,
                s.is_archived,
                d.matter_id
            FROM document_sources s
            JOIN documents d ON d.id = s.document_id
            WHERE s.id = ?
            """,
            (source_id,)
        ).fetchone()

        if not source:
            raise HTTPException(
                status_code=404,
                detail="Source document not found"
            )

        require_matter_access(user, source["matter_id"])

        if source["is_archived"]:
            raise HTTPException(
                status_code=404,
                detail="Source document not found"
            )

        if not source["revision_id"]:
            raise HTTPException(
                status_code=404,
                detail="Original source revision is unavailable"
            )

        revision = connection.execute(
            """
            SELECT id, version_number, content, created_at
            FROM document_revisions
            WHERE id = ?
              AND document_id = ?
            """,
            (
                source["revision_id"],
                source["document_id"]
            )
        ).fetchone()

        if not revision:
            raise HTTPException(
                status_code=404,
                detail="Extracted source text is unavailable"
            )

        return {
            "source_id": source["source_id"],
            "document_id": source["document_id"],
            "matter_id": source["matter_id"],
            "original_filename": source["original_filename"],
            "file_type": source["file_type"],
            "sha256": source["sha256"],
            "source_version": source["source_version"],
            "revision_id": revision["id"],
            "revision_created_at": revision["created_at"],
            "extraction_status": source["extraction_status"],
            "is_archived": bool(source["is_archived"]),
            "extracted_text": revision["content"]
        }

    finally:
        connection.close()


def get_authorized_source(source_id, token):
    user = get_current_user(token)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        source = connection.execute(
            """
            SELECT
                s.id,
                s.original_filename,
                s.stored_path,
                s.file_type,
                s.is_archived,
                d.matter_id
            FROM document_sources s
            JOIN documents d ON d.id = s.document_id
            WHERE s.id = ?
            """,
            (source_id,)
        ).fetchone()

        if not source:
            raise HTTPException(
                status_code=404,
                detail="Source document not found"
            )

        require_matter_access(user, source["matter_id"])

        if source["is_archived"]:
            raise HTTPException(
                status_code=404,
                detail="Source document not found"
            )

        file_path = Path(source["stored_path"]).resolve()
        storage_root = STORAGE_DIR.resolve()

        if not file_path.is_relative_to(storage_root):
            raise HTTPException(
                status_code=404,
                detail="Source document not found"
            )

        if not file_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Original file is unavailable"
            )

        return dict(source), file_path

    finally:
        connection.close()


@router.get("/sources/{source_id}/preview")
def preview_source_document(
    source_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    source, file_path = get_authorized_source(
        source_id,
        vaidh_session
    )

    media_type = (
        "application/pdf"
        if source["file_type"] == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    return FileResponse(
        path=file_path,
        media_type=media_type,
        filename=source["original_filename"],
        content_disposition_type="inline"
    )


@router.get("/sources/{source_id}/download")
def download_source_document(
    source_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    source, file_path = get_authorized_source(
        source_id,
        vaidh_session
    )

    return FileResponse(
        path=file_path,
        media_type="application/octet-stream",
        filename=source["original_filename"],
        content_disposition_type="attachment"
    )
