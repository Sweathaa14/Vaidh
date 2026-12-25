
import sqlite3

from fastapi import APIRouter, HTTPException, Cookie, Query

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access


router = APIRouter(tags=["Search"])


@router.get("/matters/{matter_id}/search")
def search_matter(
    matter_id: str,
    q: str = Query(min_length=2, max_length=200),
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
        search_term = f"%{q.strip()}%"

        results = connection.execute("""
            SELECT
                d.id AS document_id,
                d.title,
                d.matter_id,
                dr.id AS revision_id,
                dr.version_number,
                substr(dr.content, 1, 300) AS content_excerpt
            FROM documents d
            LEFT JOIN document_revisions dr
                ON dr.document_id = d.id
                AND dr.id = (
                    SELECT latest.id
                    FROM document_revisions latest
                    WHERE latest.document_id = d.id
                    ORDER BY CAST(latest.version_number AS INTEGER) DESC
                    LIMIT 1
                )
            WHERE d.matter_id = ?
              AND d.is_active = 1
              AND (
                    d.title LIKE ?
                    OR dr.content LIKE ?
              )
            ORDER BY d.uploaded_at DESC
            LIMIT 50
        """, (matter_id, search_term, search_term)).fetchall()

        return {
            "query": q,
            "matter_id": matter_id,
            "total_results": len(results),
            "results": [dict(row) for row in results]
        }

    finally:
        connection.close()
