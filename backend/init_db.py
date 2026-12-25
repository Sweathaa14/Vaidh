
import sqlite3
from database import DATABASE_PATH


def initialize_database():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.executescript("""
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS firms (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS clients (
            id TEXT PRIMARY KEY,
            firm_id TEXT NOT NULL,
            name TEXT NOT NULL,
            FOREIGN KEY (firm_id) REFERENCES firms(id)
        );

        CREATE TABLE IF NOT EXISTS matters (
            id TEXT PRIMARY KEY,
            firm_id TEXT NOT NULL,
            client_id TEXT NOT NULL,
            name TEXT NOT NULL,
            FOREIGN KEY (firm_id) REFERENCES firms(id),
            FOREIGN KEY (client_id) REFERENCES clients(id)
        );

        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            role TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS matter_memberships (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            matter_id TEXT NOT NULL,
            role TEXT NOT NULL,
            UNIQUE(user_id, matter_id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (matter_id) REFERENCES matters(id)
        );

        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY,
            matter_id TEXT NOT NULL,
            title TEXT NOT NULL,
            file_path TEXT NOT NULL,
            uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (matter_id) REFERENCES matters(id)
        );

        CREATE TABLE IF NOT EXISTS document_revisions (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            version_number TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            created_by TEXT NOT NULL,
            FOREIGN KEY (document_id) REFERENCES documents(id),
            FOREIGN KEY (created_by) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS branches (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            name TEXT NOT NULL,
            base_revision_id TEXT NOT NULL,
            created_by TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (document_id) REFERENCES documents(id),
            FOREIGN KEY (base_revision_id) REFERENCES document_revisions(id),
            FOREIGN KEY (created_by) REFERENCES users(id),
            UNIQUE(document_id, name)
        );

        CREATE TABLE IF NOT EXISTS branch_revisions (
            id TEXT PRIMARY KEY,
            branch_id TEXT NOT NULL,
            version_number INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_by TEXT NOT NULL,
            change_note TEXT,
            parent_revision_id TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (branch_id) REFERENCES branches(id),
            FOREIGN KEY (created_by) REFERENCES users(id),
            FOREIGN KEY (parent_revision_id) REFERENCES branch_revisions(id),
            UNIQUE(branch_id, version_number)
        );

        CREATE TABLE IF NOT EXISTS comments (
            id TEXT PRIMARY KEY,
            document_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            revision_id TEXT,
            content TEXT NOT NULL,
            is_resolved INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            resolved_at TEXT,
            FOREIGN KEY (document_id) REFERENCES documents(id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (revision_id) REFERENCES document_revisions(id)
        );

        CREATE TABLE IF NOT EXISTS approvals (
            id TEXT PRIMARY KEY,
            matter_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            approved_version TEXT NOT NULL,
            approved_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (matter_id) REFERENCES matters(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            token_hash TEXT UNIQUE NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            expires_at TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
        """)

        print("Vaidh database created successfully!")

    finally:
        connection.close()


def migrate_comments_table():
    connection = sqlite3.connect(DATABASE_PATH)

    try:
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(comments)"
            ).fetchall()
        }

        if "revision_id" not in columns:
            connection.execute(
                "ALTER TABLE comments ADD COLUMN revision_id TEXT"
            )

        if "is_resolved" not in columns:
            connection.execute(
                "ALTER TABLE comments ADD COLUMN is_resolved INTEGER DEFAULT 0"
            )

        if "resolved_at" not in columns:
            connection.execute(
                "ALTER TABLE comments ADD COLUMN resolved_at TEXT"
            )

        connection.commit()
        print("Comments table migration completed!")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
    migrate_comments_table()
