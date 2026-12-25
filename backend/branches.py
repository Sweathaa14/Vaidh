
import sqlite3
import uuid

from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access, require_editor
from audit import record_activity


router = APIRouter(tags=["Branches"])


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    base_revision_id: str


class BranchRevisionCreate(BaseModel):
    content: str = Field(min_length=1)
    change_note: str = Field(min_length=3, max_length=500)


def get_branch_access(connection, branch_id, user):
    branch = connection.execute(
        """
        SELECT branches.id,
               branches.document_id,
               branches.name,
               branches.base_revision_id,
               branches.created_by,
               branches.created_at,
               branches.is_active,
               documents.matter_id
        FROM branches
        JOIN documents ON documents.id = branches.document_id
        WHERE branches.id = ?
        """,
        (branch_id,)
    ).fetchone()

    if not branch:
        raise HTTPException(
            status_code=404,
            detail="Branch not found"
        )

    require_matter_access(user, branch["matter_id"])

    if not branch["is_active"]:
        raise HTTPException(
            status_code=404,
            detail="Branch is inactive"
        )

    return branch


@router.post("/documents/{document_id}/branches", status_code=201)
def create_branch(
    document_id: str,
    data: BranchCreate,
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
        document = connection.execute(
            """
            SELECT id, matter_id, title
            FROM documents
            WHERE id = ? AND is_active = 1
            """,
            (document_id,)
        ).fetchone()

        if not document:
            raise HTTPException(
                status_code=404,
                detail="Document not found"
            )

        require_editor(user, document["matter_id"])

        base_revision = connection.execute(
            """
            SELECT id, content
            FROM document_revisions
            WHERE id = ? AND document_id = ?
            """,
            (data.base_revision_id, document_id)
        ).fetchone()

        if not base_revision:
            raise HTTPException(
                status_code=404,
                detail="Base revision not found for this document"
            )

        branch_id = str(uuid.uuid4())
        revision_id = str(uuid.uuid4())

        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            INSERT INTO branches (
                id, document_id, name,
                base_revision_id, created_by
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                branch_id,
                document_id,
                data.name.strip(),
                data.base_revision_id,
                user["id"]
            )
        )

        connection.execute(
            """
            INSERT INTO branch_revisions (
                id, branch_id, version_number,
                content, created_by, change_note
            )
            VALUES (?, ?, 1, ?, ?, ?)
            """,
            (
                revision_id,
                branch_id,
                base_revision["content"],
                user["id"],
                "Branch created from base revision"
            )
        )

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="branch_created",
            description=(
                f"Created branch '{data.name.strip()}' "
                f"for document '{document['title']}'"
            ),
            entity_type="branch",
            entity_id=branch_id
        )

        return {
            "message": "Branch created successfully",
            "branch_id": branch_id,
            "name": data.name.strip(),
            "base_revision_id": data.base_revision_id,
            "initial_revision_id": revision_id,
            "initial_version": 1
        }

    except sqlite3.IntegrityError as error:
        connection.rollback()

        if "UNIQUE constraint failed" in str(error):
            raise HTTPException(
                status_code=409,
                detail="A branch with this name already exists for this document"
            )

        raise HTTPException(
            status_code=400,
            detail="Unable to create branch"
        )

    finally:
        connection.close()


@router.get("/documents/{document_id}/branches")
def list_branches(
    document_id: str,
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
        document = connection.execute(
            """
            SELECT id, matter_id
            FROM documents
            WHERE id = ? AND is_active = 1
            """,
            (document_id,)
        ).fetchone()

        if not document:
            raise HTTPException(
                status_code=404,
                detail="Document not found"
            )

        require_matter_access(user, document["matter_id"])

        branches = connection.execute(
            """
            SELECT
                branches.id,
                branches.name,
                branches.base_revision_id,
                branches.created_by,
                branches.created_at,
                users.name AS author,
                (
                    SELECT COUNT(*)
                    FROM branch_revisions
                    WHERE branch_revisions.branch_id = branches.id
                ) AS total_revisions
            FROM branches
            JOIN users ON users.id = branches.created_by
            WHERE branches.document_id = ?
              AND branches.is_active = 1
            ORDER BY branches.created_at DESC
            """,
            (document_id,)
        ).fetchall()

        return {
            "document_id": document_id,
            "total_branches": len(branches),
            "branches": [dict(branch) for branch in branches]
        }

    finally:
        connection.close()


@router.post("/branches/{branch_id}/revisions", status_code=201)
def save_branch_revision(
    branch_id: str,
    data: BranchRevisionCreate,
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
        connection.execute("BEGIN IMMEDIATE")

        branch = get_branch_access(
            connection, branch_id, user
        )

        require_editor(user, branch["matter_id"])

        latest = connection.execute(
            """
            SELECT id, version_number
            FROM branch_revisions
            WHERE branch_id = ?
            ORDER BY version_number DESC
            LIMIT 1
            """,
            (branch_id,)
        ).fetchone()

        if not latest:
            raise HTTPException(
                status_code=409,
                detail="Branch has no initial revision"
            )

        new_version = latest["version_number"] + 1
        revision_id = str(uuid.uuid4())

        connection.execute(
            """
            INSERT INTO branch_revisions (
                id, branch_id, version_number,
                content, created_by, change_note,
                parent_revision_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                revision_id,
                branch_id,
                new_version,
                data.content,
                user["id"],
                data.change_note.strip(),
                latest["id"]
            )
        )

        connection.commit()

        record_activity(
            matter_id=branch["matter_id"],
            user_id=user["id"],
            action="branch_revision_saved",
            description=(
                f"Saved Version {new_version} of branch "
                f"'{branch['name']}': {data.change_note.strip()}"
            ),
            entity_type="branch_revision",
            entity_id=revision_id
        )

        return {
            "message": "Branch revision saved successfully",
            "branch_id": branch_id,
            "revision_id": revision_id,
            "version_number": new_version,
            "parent_revision_id": latest["id"]
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.get("/branches/{branch_id}/revisions")
def get_branch_revisions(
    branch_id: str,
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
        branch = get_branch_access(
            connection, branch_id, user
        )

        revisions = connection.execute(
            """
            SELECT
                branch_revisions.id,
                branch_revisions.version_number,
                branch_revisions.content,
                branch_revisions.created_by,
                branch_revisions.change_note,
                branch_revisions.parent_revision_id,
                branch_revisions.created_at,
                users.name AS author
            FROM branch_revisions
            JOIN users ON users.id = branch_revisions.created_by
            WHERE branch_revisions.branch_id = ?
            ORDER BY branch_revisions.version_number DESC
            """,
            (branch_id,)
        ).fetchall()

        return {
            "branch_id": branch_id,
            "branch_name": branch["name"],
            "total_revisions": len(revisions),
            "revisions": [dict(revision) for revision in revisions]
        }

    finally:
        connection.close()
