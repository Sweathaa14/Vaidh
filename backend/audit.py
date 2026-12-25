
import sqlite3
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, HTTPException, Query

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access

router = APIRouter(tags=["Activity History"])


def initialize_audit_table():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                matter_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT,
                entity_id TEXT,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (matter_id) REFERENCES matters(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        connection.commit()
    finally:
        connection.close()


def record_activity(
    matter_id,
    user_id,
    action,
    description,
    entity_type=None,
    entity_id=None
):
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("""
            INSERT INTO audit_logs (
                id, matter_id, user_id, action,
                entity_type, entity_id, description, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(uuid.uuid4()),
            matter_id,
            user_id,
            action,
            entity_type,
            entity_id,
            description,
            datetime.now(timezone.utc).isoformat()
        ))

        connection.commit()
    finally:
        connection.close()


@router.get("/matters/{matter_id}/activity")
def get_matter_activity(
    matter_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Please log in."
        )

    require_matter_access(user, matter_id)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        rows = connection.execute("""
            SELECT
                audit_logs.id,
                audit_logs.matter_id,
                users.name AS user_name,
                audit_logs.action,
                audit_logs.entity_type,
                audit_logs.entity_id,
                audit_logs.description,
                audit_logs.created_at
            FROM audit_logs
            JOIN users ON users.id = audit_logs.user_id
            WHERE audit_logs.matter_id = ?
            ORDER BY audit_logs.created_at DESC
            LIMIT ?
        """, (matter_id, limit)).fetchall()

        return {
            "matter_id": matter_id,
            "total": len(rows),
            "activity": [dict(row) for row in rows]
        }

    finally:
        connection.close()


initialize_audit_table()
