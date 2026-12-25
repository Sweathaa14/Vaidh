
import sqlite3
import uuid

from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Cookie
from pydantic import BaseModel, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access, require_editor


router = APIRouter(tags=["Folders"])


class FolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    parent_id: str | None = None


class FolderRename(BaseModel):
    name: str = Field(min_length=1, max_length=150)


class FolderMove(BaseModel):
    parent_id: str | None = None


def initialize_folder_table():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS folders (
                id TEXT PRIMARY KEY,
                matter_id TEXT NOT NULL,
                name TEXT NOT NULL,
                parent_id TEXT,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (matter_id) REFERENCES matters(id),
                FOREIGN KEY (parent_id) REFERENCES folders(id),
                FOREIGN KEY (created_by) REFERENCES users(id)
            )
        """)
        connection.commit()
    finally:
        connection.close()


initialize_folder_table()


def get_folder(folder_id):
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        folder = connection.execute("""
            SELECT id, matter_id, name, parent_id, created_by, created_at
            FROM folders
            WHERE id = ?
        """, (folder_id,)).fetchone()

        return dict(folder) if folder else None
    finally:
        connection.close()


def validate_parent(connection, matter_id, parent_id):
    if parent_id is None:
        return

    parent = connection.execute("""
        SELECT id
        FROM folders
        WHERE id = ? AND matter_id = ?
    """, (parent_id, matter_id)).fetchone()

    if not parent:
        raise HTTPException(
            status_code=404,
            detail="Parent folder not found in this matter"
        )


@router.post("/matters/{matter_id}/folders")
def create_folder(
    matter_id: str,
    data: FolderCreate,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    require_editor(user, matter_id)

    folder_id = str(uuid.uuid4())
    created_at = datetime.now(timezone.utc).isoformat()

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        validate_parent(connection, matter_id, data.parent_id)

        connection.execute("""
            INSERT INTO folders
            (id, matter_id, name, parent_id, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            folder_id,
            matter_id,
            data.name.strip(),
            data.parent_id,
            user["id"],
            created_at
        ))

        connection.commit()

        return {
            "message": "Folder created successfully",
            "folder_id": folder_id
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


@router.get("/matters/{matter_id}/folders")
def list_folders(
    matter_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    require_matter_access(user, matter_id)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        folders = connection.execute("""
            SELECT id, name, parent_id, created_by, created_at
            FROM folders
            WHERE matter_id = ?
            ORDER BY name COLLATE NOCASE
        """, (matter_id,)).fetchall()

        return {"folders": [dict(folder) for folder in folders]}
    finally:
        connection.close()


@router.patch("/folders/{folder_id}/rename")
def rename_folder(
    folder_id: str,
    data: FolderRename,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    folder = get_folder(folder_id)

    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")

    require_editor(user, folder["matter_id"])

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("""
            UPDATE folders
            SET name = ?
            WHERE id = ?
        """, (data.name.strip(), folder_id))

        connection.commit()

        return {"message": "Folder renamed successfully"}
    finally:
        connection.close()


@router.patch("/folders/{folder_id}/move")
def move_folder(
    folder_id: str,
    data: FolderMove,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    folder = get_folder(folder_id)

    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")

    matter_id = folder["matter_id"]
    require_editor(user, matter_id)

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        validate_parent(connection, matter_id, data.parent_id)

        if data.parent_id == folder_id:
            raise HTTPException(
                status_code=400,
                detail="A folder cannot be moved inside itself"
            )

        # Prevent moving a folder inside one of its descendants.
        current_parent = data.parent_id

        while current_parent is not None:
            if current_parent == folder_id:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot move a folder inside its descendant"
                )

            row = connection.execute("""
                SELECT parent_id
                FROM folders
                WHERE id = ? AND matter_id = ?
            """, (current_parent, matter_id)).fetchone()

            if not row:
                break

            current_parent = row["parent_id"]

        connection.execute("""
            UPDATE folders
            SET parent_id = ?
            WHERE id = ?
        """, (data.parent_id, folder_id))

        connection.commit()

        return {"message": "Folder moved successfully"}
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
