
import sqlite3
import uuid

from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access, require_editor
from audit import record_activity


router = APIRouter(tags=["Documents"])


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = ""


class RevisionCreate(BaseModel):
    content: str = Field(min_length=1)
    change_note: str = "Document updated"


class RestoreRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class DocumentFolderUpdate(BaseModel):
    folder_id: str | None = None


def initialize_document_folder_column():
    connection = sqlite3.connect(DATABASE_PATH)
    try:
        columns = [
            row[1] for row in connection.execute(
                "PRAGMA table_info(documents)"
            ).fetchall()
        ]

        if "folder_id" not in columns:
            connection.execute(
                "ALTER TABLE documents ADD COLUMN folder_id TEXT"
            )
            connection.commit()
    finally:
        connection.close()


initialize_document_folder_column()


def get_document(document_id):
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        document = connection.execute(
            """
            SELECT id, matter_id, title, uploaded_at, folder_id
            FROM documents
            WHERE id = ? AND is_active = 1
            """,
            (document_id,)
        ).fetchone()

        return dict(document) if document else None
    finally:
        connection.close()


def check_document_access(document_id, token):
    user = get_current_user(token)

    if not user:
        raise HTTPException(401, "Not authenticated")

    document = get_document(document_id)

    if not document:
        raise HTTPException(404, "Document not found")

    require_matter_access(user, document["matter_id"])

    return user, document


@router.post("/matters/{matter_id}/documents")
def create_document(
    matter_id: str,
    data: DocumentCreate,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(401, "Not authenticated")

    require_editor(user, matter_id)

    document_id = str(uuid.uuid4())
    revision_id = str(uuid.uuid4())

    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        connection.execute(
            """
            INSERT INTO documents (id, matter_id, title, file_path)
            VALUES (?, ?, ?, ?)
            """,
            (
                document_id,
                matter_id,
                data.title,
                f"sqlite://{document_id}"
            )
        )

        connection.execute(
            """
            INSERT INTO document_revisions
            (id, document_id, version_number, content, created_by,
             change_note, parent_revision_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                revision_id,
                document_id,
                "1",
                data.content,
                user["id"],
                "Initial document creation",
                None
            )
        )

        connection.commit()

        record_activity(
            matter_id=matter_id,
            user_id=user["id"],
            action="document_created",
            description=f"Created document: {data.title}",
            entity_type="document",
            entity_id=document_id
        )

        return {
            "message": "Document created successfully",
            "document_id": document_id,
            "version": "1",
            "folder_id": None
        }

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@router.get("/matters/{matter_id}/documents")
def list_documents(
    matter_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(401, "Not authenticated")

    require_matter_access(user, matter_id)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        documents = connection.execute(
            """
            SELECT id, title, uploaded_at, folder_id
            FROM documents
            WHERE matter_id = ? AND is_active = 1
            ORDER BY uploaded_at DESC
            """,
            (matter_id,)
        ).fetchall()

        return {"documents": [dict(doc) for doc in documents]}
    finally:
        connection.close()


@router.patch("/documents/{document_id}/folder")
def move_document_to_folder(
    document_id: str,
    data: DocumentFolderUpdate,
    vaidh_session: str | None = Cookie(default=None)
):
    user, document = check_document_access(
        document_id, vaidh_session
    )

    require_editor(user, document["matter_id"])

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        if data.folder_id is not None:
            folder = connection.execute(
                """
                SELECT id, matter_id
                FROM folders
                WHERE id = ?
                """,
                (data.folder_id,)
            ).fetchone()

            if not folder or folder["matter_id"] != document["matter_id"]:
                raise HTTPException(
                    400,
                    "Folder does not belong to this matter"
                )

        connection.execute(
            """
            UPDATE documents
            SET folder_id = ?
            WHERE id = ? AND matter_id = ? AND is_active = 1
            """,
            (
                data.folder_id,
                document_id,
                document["matter_id"]
            )
        )

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="document_moved",
            description=(
                f"Moved document {document['title']} "
                + (
                    f"to folder {data.folder_id}"
                    if data.folder_id
                    else "to the matter root"
                )
            ),
            entity_type="document",
            entity_id=document_id
        )

        return {
            "message": "Document moved successfully",
            "document_id": document_id,
            "folder_id": data.folder_id
        }

    finally:
        connection.close()


@router.get("/folders/{folder_id}/documents")
def list_folder_documents(
    folder_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(401, "Not authenticated")

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        folder = connection.execute(
            """
            SELECT id, matter_id, name
            FROM folders
            WHERE id = ?
            """,
            (folder_id,)
        ).fetchone()

        if not folder:
            raise HTTPException(404, "Folder not found")

        require_matter_access(user, folder["matter_id"])

        documents = connection.execute(
            """
            SELECT id, title, uploaded_at, folder_id
            FROM documents
            WHERE folder_id = ?
              AND matter_id = ?
              AND is_active = 1
            ORDER BY uploaded_at DESC
            """,
            (folder_id, folder["matter_id"])
        ).fetchall()

        return {
            "folder_id": folder_id,
            "folder_name": folder["name"],
            "documents": [dict(doc) for doc in documents]
        }

    finally:
        connection.close()


@router.get("/documents/{document_id}")
def read_document(
    document_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user, document = check_document_access(
        document_id, vaidh_session
    )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        revision = connection.execute(
            """
            SELECT id, version_number, content, created_at,
                   created_by, change_note, parent_revision_id
            FROM document_revisions
            WHERE document_id = ?
            ORDER BY CAST(version_number AS INTEGER) DESC
            LIMIT 1
            """,
            (document_id,)
        ).fetchone()

        return {
            "document": document,
            "latest_revision": dict(revision) if revision else None
        }
    finally:
        connection.close()


@router.post("/documents/{document_id}/revisions")
def save_revision(
    document_id: str,
    data: RevisionCreate,
    vaidh_session: str | None = Cookie(default=None)
):
    user, document = check_document_access(
        document_id, vaidh_session
    )

    require_editor(user, document["matter_id"])

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        latest = connection.execute(
            """
            SELECT id, version_number
            FROM document_revisions
            WHERE document_id = ?
            ORDER BY CAST(version_number AS INTEGER) DESC
            LIMIT 1
            """,
            (document_id,)
        ).fetchone()

        next_version = int(latest["version_number"]) + 1 if latest else 1
        parent_revision_id = latest["id"] if latest else None
        revision_id = str(uuid.uuid4())

        connection.execute(
            """
            INSERT INTO document_revisions
            (id, document_id, version_number, content, created_by,
             change_note, parent_revision_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                revision_id,
                document_id,
                str(next_version),
                data.content,
                user["id"],
                data.change_note,
                parent_revision_id
            )
        )

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="revision_saved",
            description=(
                f"Saved Version {next_version} of "
                f"{document['title']}: {data.change_note}"
            ),
            entity_type="document_revision",
            entity_id=revision_id
        )

        return {
            "message": "Revision saved successfully",
            "revision_id": revision_id,
            "version": str(next_version),
            "change_note": data.change_note,
            "parent_revision_id": parent_revision_id
        }

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@router.get("/documents/{document_id}/revisions")
def revision_history(
    document_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user, document = check_document_access(
        document_id, vaidh_session
    )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        revisions = connection.execute(
            """
            SELECT document_revisions.id,
                   document_revisions.version_number,
                   document_revisions.created_at,
                   document_revisions.created_by,
                   document_revisions.change_note,
                   document_revisions.parent_revision_id,
                   users.name AS author
            FROM document_revisions
            JOIN users ON users.id = document_revisions.created_by
            WHERE document_revisions.document_id = ?
            ORDER BY CAST(document_revisions.version_number AS INTEGER) DESC
            """,
            (document_id,)
        ).fetchall()

        return {"revisions": [dict(revision) for revision in revisions]}
    finally:
        connection.close()


@router.get("/documents/{document_id}/revisions/{revision_id}")
def get_specific_revision(
    document_id: str,
    revision_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user, document = check_document_access(
        document_id, vaidh_session
    )

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        revision = connection.execute(
            """
            SELECT id, document_id, version_number, content,
                   created_at, created_by, change_note,
                   parent_revision_id
            FROM document_revisions
            WHERE id = ? AND document_id = ?
            """,
            (revision_id, document_id)
        ).fetchone()

        if not revision:
            raise HTTPException(404, "Revision not found")

        return {"revision": dict(revision)}
    finally:
        connection.close()


@router.post("/documents/{document_id}/revisions/{revision_id}/restore")
def restore_revision(
    document_id: str,
    revision_id: str,
    data: RestoreRequest,
    vaidh_session: str | None = Cookie(default=None)
):
    user, document = check_document_access(
        document_id, vaidh_session
    )

    require_editor(user, document["matter_id"])

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        source_revision = connection.execute(
            """
            SELECT id, version_number, content
            FROM document_revisions
            WHERE id = ? AND document_id = ?
            """,
            (revision_id, document_id)
        ).fetchone()

        if not source_revision:
            raise HTTPException(404, "Revision to restore was not found")

        latest = connection.execute(
            """
            SELECT id, version_number
            FROM document_revisions
            WHERE document_id = ?
            ORDER BY CAST(version_number AS INTEGER) DESC
            LIMIT 1
            """,
            (document_id,)
        ).fetchone()

        next_version = int(latest["version_number"]) + 1 if latest else 1
        new_revision_id = str(uuid.uuid4())

        change_note = (
            f"Restored from Version "
            f"{source_revision['version_number']}: {data.reason}"
        )

        connection.execute(
            """
            INSERT INTO document_revisions
            (id, document_id, version_number, content, created_by,
             change_note, parent_revision_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_revision_id,
                document_id,
                str(next_version),
                source_revision["content"],
                user["id"],
                change_note,
                latest["id"] if latest else None
            )
        )

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="revision_restored",
            description=(
                f"Restored Version {source_revision['version_number']} "
                f"as Version {next_version}"
            ),
            entity_type="document_revision",
            entity_id=new_revision_id
        )

        return {
            "message": "Revision restored successfully",
            "restored_from_revision": revision_id,
            "new_revision_id": new_revision_id,
            "new_version": str(next_version),
            "change_note": change_note
        }

    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
