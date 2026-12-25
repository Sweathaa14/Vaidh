
import sqlite3

from database import DATABASE_PATH


def migrate_invitations():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS invitations (
                id TEXT PRIMARY KEY,
                matter_id TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE,
                role TEXT NOT NULL
                    CHECK (role IN ('editor', 'invited_reviewer')),
                token_hash TEXT NOT NULL UNIQUE,
                invited_by TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                expires_at TEXT NOT NULL,
                accepted_at TEXT,
                revoked_at TEXT,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN (
                        'pending',
                        'accepted',
                        'revoked'
                    )),

                FOREIGN KEY (matter_id)
                    REFERENCES matters(id),

                FOREIGN KEY (invited_by)
                    REFERENCES users(id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_invitations_matter_email
            ON invitations(matter_id, email)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_invitations_status_expiry
            ON invitations(status, expires_at)
        """)

        connection.commit()

        print("Invitation migration completed successfully.")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    migrate_invitations()
