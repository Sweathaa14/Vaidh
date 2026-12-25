
import sqlite3
import uuid
import json
import difflib

from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_editor, require_partner
from audit import record_activity


router = APIRouter(tags=["Merges"])


def initialize_merge_tables():
    connection = sqlite3.connect(str(DATABASE_PATH))

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS merge_sessions (
                id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                source_branch_id TEXT NOT NULL,
                target_branch_id TEXT NOT NULL,
                base_revision_id TEXT NOT NULL,
                source_revision_id TEXT NOT NULL,
                target_revision_id TEXT NOT NULL,
                preview_content TEXT,
                conflicts TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_by TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                merged_revision_id TEXT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS merge_approvals (
                id TEXT PRIMARY KEY,
                merge_id TEXT NOT NULL UNIQUE,
                approved_by TEXT NOT NULL,
                source_revision_id TEXT NOT NULL,
                target_revision_id TEXT NOT NULL,
                approved_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (merge_id) REFERENCES merge_sessions(id),
                FOREIGN KEY (approved_by) REFERENCES users(id)
            )
        """)

        connection.commit()

    finally:
        connection.close()


initialize_merge_tables()


class MergePreviewRequest(BaseModel):
    source_branch_id: str
    target_branch_id: str


class MergeResolveRequest(BaseModel):
    merged_content: str = Field(min_length=1)
    resolution_note: str = Field(min_length=3, max_length=500)


class MergeApprovalRequest(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    comment: str | None = Field(default=None, max_length=500)


def get_latest_revision(connection, branch_id):
    return connection.execute("""
        SELECT *
        FROM branch_revisions
        WHERE branch_id = ?
        ORDER BY version_number DESC
        LIMIT 1
    """, (branch_id,)).fetchone()


def get_branch(connection, branch_id, document_id):
    return connection.execute("""
        SELECT b.*
        FROM branches b
        WHERE b.id = ?
          AND b.document_id = ?
          AND b.is_active = 1
    """, (branch_id, document_id)).fetchone()


def merge_three_way(base_text, target_text, source_text):
    base_lines = base_text.splitlines(keepends=True)

    def get_changes(changed_text):
        changed_lines = changed_text.splitlines(keepends=True)

        matcher = difflib.SequenceMatcher(
            None,
            base_lines,
            changed_lines
        )

        changes = []

        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != "equal":
                changes.append({
                    "start": i1,
                    "end": i2,
                    "replacement": changed_lines[j1:j2]
                })

        return changes

    target_changes = get_changes(target_text)
    source_changes = get_changes(source_text)

    combined_changes = []

    for change in target_changes:
        combined_changes.append({
            **change,
            "side": "target"
        })

    for change in source_changes:
        combined_changes.append({
            **change,
            "side": "source"
        })

    combined_changes.sort(
        key=lambda item: (item["start"], item["end"])
    )

    accepted_changes = []
    conflicts = []

    for change in combined_changes:
        overlapping = None

        for accepted in accepted_changes:
            overlap = (
                change["start"] < accepted["end"]
                and accepted["start"] < change["end"]
            )

            same_insertion = (
                change["start"] == change["end"]
                and accepted["start"] == accepted["end"]
                and change["start"] == accepted["start"]
            )

            if overlap or same_insertion:
                overlapping = accepted
                break

        if overlapping is None:
            accepted_changes.append(change)
            continue

        if (
            change["start"] == overlapping["start"]
            and change["end"] == overlapping["end"]
            and change["replacement"] == overlapping["replacement"]
        ):
            continue

        conflicts.append({
            "conflict_id": str(uuid.uuid4()),
            "base_text": "".join(
                base_lines[
                    min(change["start"], overlapping["start"]):
                    max(change["end"], overlapping["end"])
                ]
            ),
            "target_text": (
                "".join(overlapping["replacement"])
                if overlapping["side"] == "target"
                else "".join(change["replacement"])
            ),
            "source_text": (
                "".join(change["replacement"])
                if change["side"] == "source"
                else "".join(overlapping["replacement"])
            ),
            "start_line": min(
                change["start"], overlapping["start"]
            ) + 1,
            "end_line": max(
                change["end"], overlapping["end"]
            )
        })

    if conflicts:
        return None, conflicts

    merged_lines = list(base_lines)

    for change in sorted(
        accepted_changes,
        key=lambda item: item["start"],
        reverse=True
    ):
        merged_lines[
            change["start"]:change["end"]
        ] = change["replacement"]

    return "".join(merged_lines), []


def get_current_merge_state(connection, merge):
    source = get_branch(
        connection,
        merge["source_branch_id"],
        merge["document_id"]
    )

    target = get_branch(
        connection,
        merge["target_branch_id"],
        merge["document_id"]
    )

    if not source or not target:
        raise HTTPException(
            409,
            "A merge branch is no longer active"
        )

    latest_source = get_latest_revision(
        connection, source["id"]
    )

    latest_target = get_latest_revision(
        connection, target["id"]
    )

    if not latest_source or not latest_target:
        raise HTTPException(
            409,
            "Branch revision missing"
        )

    if (
        latest_source["id"] != merge["source_revision_id"]
        or latest_target["id"] != merge["target_revision_id"]
    ):
        raise HTTPException(
            409,
            "Branch changed after preview. Create a new merge preview."
        )

    return source, target, latest_source, latest_target


@router.post(
    "/documents/{document_id}/merges/preview",
    status_code=201
)
def preview_merge(
    document_id: str,
    data: MergePreviewRequest,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(401, "Not authenticated")

    connection = sqlite3.connect(str(DATABASE_PATH))
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        document = connection.execute("""
            SELECT id, matter_id, is_active
            FROM documents
            WHERE id = ?
        """, (document_id,)).fetchone()

        if not document or not document["is_active"]:
            raise HTTPException(404, "Document not found")

        require_editor(user, document["matter_id"])

        source = get_branch(
            connection, data.source_branch_id, document_id
        )

        target = get_branch(
            connection, data.target_branch_id, document_id
        )

        if not source or not target:
            raise HTTPException(404, "Branch not found")

        if source["id"] == target["id"]:
            raise HTTPException(
                400,
                "Cannot merge a branch into itself"
            )

        if source["base_revision_id"] != target["base_revision_id"]:
            raise HTTPException(
                409,
                "Branches do not share the same base revision"
            )

        base = connection.execute("""
            SELECT id, content
            FROM document_revisions
            WHERE id = ? AND document_id = ?
        """, (
            source["base_revision_id"],
            document_id
        )).fetchone()

        if not base:
            raise HTTPException(
                409,
                "Common base revision not found"
            )

        source_revision = get_latest_revision(
            connection, source["id"]
        )

        target_revision = get_latest_revision(
            connection, target["id"]
        )

        if not source_revision or not target_revision:
            raise HTTPException(
                409,
                "Branch revision missing"
            )

        preview, conflicts = merge_three_way(
            base["content"],
            target_revision["content"],
            source_revision["content"]
        )

        merge_id = str(uuid.uuid4())

        connection.execute("""
            INSERT INTO merge_sessions (
                id,
                document_id,
                source_branch_id,
                target_branch_id,
                base_revision_id,
                source_revision_id,
                target_revision_id,
                preview_content,
                conflicts,
                created_by
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            merge_id,
            document_id,
            source["id"],
            target["id"],
            base["id"],
            source_revision["id"],
            target_revision["id"],
            preview,
            json.dumps(conflicts),
            user["id"]
        ))

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="merge_preview_created",
            description="Created a merge preview",
            entity_type="merge",
            entity_id=merge_id
        )

        return {
            "merge_id": merge_id,
            "source_branch_id": source["id"],
            "target_branch_id": target["id"],
            "source_revision_id": source_revision["id"],
            "target_revision_id": target_revision["id"],
            "base_revision_id": base["id"],
            "status": "conflicts_found" if conflicts else "ready",
            "preview_content": preview,
            "conflicts": conflicts,
            "conflict_count": len(conflicts)
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception as error:
        connection.rollback()
        print("MERGE PREVIEW ERROR:", repr(error))
        raise HTTPException(
            status_code=500,
            detail="Merge preview failed. Check backend terminal."
        )

    finally:
        connection.close()


@router.post("/merges/{merge_id}/approval")
def approve_merge(
    merge_id: str,
    data: MergeApprovalRequest,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(401, "Not authenticated")

    connection = sqlite3.connect(str(DATABASE_PATH))
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        merge = connection.execute("""
            SELECT *
            FROM merge_sessions
            WHERE id = ?
        """, (merge_id,)).fetchone()

        if not merge:
            raise HTTPException(404, "Merge session not found")

        if merge["status"] != "pending":
            raise HTTPException(
                409,
                "This merge session is no longer pending"
            )

        document = connection.execute("""
            SELECT matter_id, is_active
            FROM documents
            WHERE id = ?
        """, (merge["document_id"],)).fetchone()

        if not document or not document["is_active"]:
            raise HTTPException(404, "Document not found")

        require_partner(user, document["matter_id"])

        _, _, latest_source, latest_target = get_current_merge_state(
            connection, merge
        )

        if data.decision == "reject":
            connection.execute("""
                DELETE FROM merge_approvals
                WHERE merge_id = ?
            """, (merge_id,))

            connection.execute("""
                UPDATE merge_sessions
                SET status = 'rejected'
                WHERE id = ?
            """, (merge_id,))

            connection.commit()

            record_activity(
                matter_id=document["matter_id"],
                user_id=user["id"],
                action="merge_rejected",
                description="Partner rejected a merge",
                entity_type="merge",
                entity_id=merge_id
            )

            return {
                "message": "Merge rejected",
                "merge_id": merge_id,
                "status": "rejected",
                "comment": data.comment
            }

        approval_id = str(uuid.uuid4())

        connection.execute("""
            INSERT INTO merge_approvals (
                id,
                merge_id,
                approved_by,
                source_revision_id,
                target_revision_id
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(merge_id) DO UPDATE SET
                id = excluded.id,
                approved_by = excluded.approved_by,
                source_revision_id = excluded.source_revision_id,
                target_revision_id = excluded.target_revision_id,
                approved_at = CURRENT_TIMESTAMP
        """, (
            approval_id,
            merge_id,
            user["id"],
            latest_source["id"],
            latest_target["id"]
        ))

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="merge_approved",
            description="Partner approved a merge",
            entity_type="merge",
            entity_id=merge_id
        )

        return {
            "message": "Merge approved successfully",
            "merge_id": merge_id,
            "status": "approved",
            "approved_by": user["id"],
            "source_revision_id": latest_source["id"],
            "target_revision_id": latest_target["id"]
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception as error:
        connection.rollback()
        print("MERGE APPROVAL ERROR:", repr(error))
        raise HTTPException(
            status_code=500,
            detail="Merge approval failed. Check backend terminal."
        )

    finally:
        connection.close()


@router.post("/merges/{merge_id}/resolve")
def resolve_merge(
    merge_id: str,
    data: MergeResolveRequest,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(401, "Not authenticated")

    connection = sqlite3.connect(str(DATABASE_PATH))
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        merge = connection.execute("""
            SELECT *
            FROM merge_sessions
            WHERE id = ?
        """, (merge_id,)).fetchone()

        if not merge:
            raise HTTPException(404, "Merge session not found")

        if merge["status"] != "pending":
            raise HTTPException(
                409,
                "This merge session has already been resolved"
            )

        document = connection.execute("""
            SELECT matter_id, is_active
            FROM documents
            WHERE id = ?
        """, (merge["document_id"],)).fetchone()

        if not document or not document["is_active"]:
            raise HTTPException(404, "Document not found")

        require_partner(user, document["matter_id"])

        source, target, latest_source, latest_target = (
            get_current_merge_state(connection, merge)
        )

        approval = connection.execute("""
            SELECT *
            FROM merge_approvals
            WHERE merge_id = ?
        """, (merge_id,)).fetchone()

        if not approval:
            raise HTTPException(
                403,
                "Partner approval is required before merging"
            )

        if (
            approval["source_revision_id"] != latest_source["id"]
            or approval["target_revision_id"] != latest_target["id"]
        ):
            connection.execute("""
                DELETE FROM merge_approvals
                WHERE merge_id = ?
            """, (merge_id,))

            connection.commit()

            raise HTTPException(
                409,
                "Approval is stale because a branch changed. Create a new preview and obtain fresh approval."
            )

        conflicts = json.loads(merge["conflicts"])

        if not conflicts:
            if data.merged_content != merge["preview_content"]:
                raise HTTPException(
                    409,
                    "No conflicts exist. Use the generated merge preview."
                )

        next_version = connection.execute("""
            SELECT COALESCE(MAX(version_number), 0) + 1
            FROM branch_revisions
            WHERE branch_id = ?
        """, (target["id"],)).fetchone()[0]

        revision_id = str(uuid.uuid4())

        connection.execute("""
            INSERT INTO branch_revisions (
                id,
                branch_id,
                version_number,
                content,
                created_by,
                change_note,
                parent_revision_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            revision_id,
            target["id"],
            next_version,
            data.merged_content,
            user["id"],
            data.resolution_note,
            latest_target["id"]
        ))

        connection.execute("""
            UPDATE merge_sessions
            SET status = 'merged',
                merged_revision_id = ?
            WHERE id = ?
        """, (revision_id, merge_id))

        connection.commit()

        record_activity(
            matter_id=document["matter_id"],
            user_id=user["id"],
            action="merge_completed",
            description=f"Completed merge into branch '{target['name']}'",
            entity_type="merge",
            entity_id=merge_id
        )

        return {
            "message": "Merge resolved successfully",
            "merge_id": merge_id,
            "status": "merged",
            "target_branch_id": target["id"],
            "merged_revision_id": revision_id,
            "version_number": next_version
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception as error:
        connection.rollback()
        print("MERGE RESOLUTION ERROR:", repr(error))
        raise HTTPException(
            status_code=500,
            detail="Merge resolution failed. Check backend terminal."
        )

    finally:
        connection.close()
