import sqlite3
from database import DATABASE_PATH


def migrate():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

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

        connection.execute("""
            UPDATE document_sources
            SET revision_id = (
                SELECT r.id
                FROM document_revisions r
                WHERE r.document_id = document_sources.document_id
                  AND r.version_number = document_sources.source_version
                ORDER BY r.created_at ASC
                LIMIT 1
            )
            WHERE revision_id IS NULL
        """)

        connection.commit()

        print("Source revision migration completed!")

        rows = connection.execute("""
            SELECT
                original_filename,
                revision_id
            FROM document_sources
            ORDER BY original_filename
        """).fetchall()

        for row in rows:
            print(row)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    migrate()
