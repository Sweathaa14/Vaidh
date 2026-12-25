
import sqlite3
import uuid

from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access
from audit import record_activity


router = APIRouter(tags=["Comments"])


class CommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=5000)
    revision_id: str | None = None


def get_comment_access(connection, comment_id, user):
    comment = connection.execute(
        """
        SELECT comments.id, comments.document_id,
               comments.revision_id, comments.content,
               comments.is_resolved, comments.created_at,
               comments.resolved_at, comments.user_id,
               users.name AS author,
               documents.matter_id
        FROM comments
        JOIN users ON users.id = comments.user_id
        JOIN documents ON documents.id = comments.document_id
        WHERE comments.id = ?
        """,
        (comment_id,)
    ).fetchone()

    if not comment:
        raise HTTPException(
            status_code=404,
            detail="Comment not found"
        )

    require_matter_access(user, comment["matter_id"])

    return comment


@router.post("/documents/{document_id}/comments", status_code=201)
def create_comment(
    document_id: str,
    data: CommentCreate,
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

        if data.revision_id:
            revision = connection.execute(
                """
                SELECT id
                FROM document_revisions
                WHERE id = ? AND document_id = ?
                """,
                (data.revision_id, document_id)
            ).fetchone()

            if not revision:
                raise HTTPException(
                    status_code=404,
                    detail="Revision not found for this document"
                )

        comment_id = str(uuid.uuid4())

        connection.execute(
            """
            INSERT INTO comments (
                id, document_id, user_id,
                revision_id, content
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                comment_id,
                document_id,
                user["id"],
                data.revision_id,
                data.content.strip()
            )
        )

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="comment_created",
            description="Added a comment to a document",
            entity_type="comment",
            entity_id=comment_id
        )

        return {
            "message": "Comment added successfully",
            "comment_id": comment_id
        }

    finally:
        connection.close()


@router.get("/documents/{document_id}/comments")
def list_comments(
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

        comments = connection.execute(
            """
            SELECT
                comments.id,
                comments.content,
                comments.revision_id,
                comments.is_resolved,
                comments.created_at,
                comments.resolved_at,
                comments.user_id,
                users.name AS author
            FROM comments
            JOIN users ON users.id = comments.user_id
            WHERE comments.document_id = ?
            ORDER BY comments.created_at ASC
            """,
            (document_id,)
        ).fetchall()

        return {
            "document_id": document_id,
            "total_comments": len(comments),
            "comments": [dict(comment) for comment in comments]
        }

    finally:
        connection.close()


@router.patch("/comments/{comment_id}/resolve")
def resolve_comment(
    comment_id: str,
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
        comment = get_comment_access(
            connection, comment_id, user
        )

        if comment["is_resolved"]:
            return {
                "message": "Comment is already resolved",
                "comment_id": comment_id
            }

        connection.execute(
            """
            UPDATE comments
            SET is_resolved = 1,
                resolved_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (comment_id,)
        )

        connection.commit()

        record_activity(
            matter_id=comment["matter_id"],
            user_id=user["id"],
            action="comment_resolved",
            description="Resolved a document comment",
            entity_type="comment",
            entity_id=comment_id
        )

        return {
            "message": "Comment resolved successfully",
            "comment_id": comment_id
        }

    finally:
        connection.close()


@router.patch("/comments/{comment_id}/reopen")
def reopen_comment(
    comment_id: str,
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
        comment = get_comment_access(
            connection, comment_id, user
        )

        if not comment["is_resolved"]:
            return {
                "message": "Comment is already open",
                "comment_id": comment_id
            }

        connection.execute(
            """
            UPDATE comments
            SET is_resolved = 0,
                resolved_at = NULL
            WHERE id = ?
            """,
            (comment_id,)
        )

        connection.commit()

        record_activity(
            matter_id=comment["matter_id"],
            user_id=user["id"],
            action="comment_reopened",
            description="Reopened a document comment",
            entity_type="comment",
            entity_id=comment_id
        )

        return {
            "message": "Comment reopened successfully",
            "comment_id": comment_id
        }

    finally:
        connection.close()
