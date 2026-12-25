import sqlite3
from fastapi import HTTPException

from database import DATABASE_PATH


def get_user_matter_role(user_id, matter_id):
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        result = connection.execute(
            """
            SELECT matter_memberships.role
            FROM matter_memberships
            JOIN users ON users.id = matter_memberships.user_id
            JOIN matters ON matters.id = matter_memberships.matter_id
            WHERE matter_memberships.user_id = ?
              AND matter_memberships.matter_id = ?
              AND users.is_active = 1
            """,
            (user_id, matter_id)
        ).fetchone()

        return result["role"] if result else None

    finally:
        connection.close()


def require_matter_access(user, matter_id):
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required"
        )

    role = get_user_matter_role(user["id"], matter_id)

    if not role:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this matter"
        )

    return role


def require_partner(user, matter_id):
    role = require_matter_access(user, matter_id)

    if role != "partner":
        raise HTTPException(
            status_code=403,
            detail="Only a matter partner can perform this action"
        )

    return role


def require_editor(user, matter_id):
    role = require_matter_access(user, matter_id)

    if role not in ("partner", "editor"):
        raise HTTPException(
            status_code=403,
            detail="Only partners and editors can modify documents"
        )

    return role