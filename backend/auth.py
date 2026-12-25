
import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from database import DATABASE_PATH

SESSION_DURATION_HOURS = 12

def verify_password(password, stored_hash):
    try:
        salt_hex, hash_hex = stored_hash.split(":")
        salt = bytes.fromhex(salt_hex)

        calculated_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            600000
        )

        return secrets.compare_digest(
            calculated_hash.hex(),
            hash_hex
        )
    except (ValueError, TypeError):
        return False

def create_session(user_id):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    session_id = secrets.token_hex(16)
    expires_at = (
        datetime.now(timezone.utc)
        + timedelta(hours=SESSION_DURATION_HOURS)
    ).isoformat()

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute(
            """
            INSERT INTO sessions
            (id, user_id, token_hash, expires_at)
            VALUES (?, ?, ?, ?)
            """,
            (session_id, user_id, token_hash, expires_at)
        )
        connection.commit()
    finally:
        connection.close()

    return token

def get_current_user(token):
    if not token:
        return None

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc).isoformat()

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        user = connection.execute(
            """
            SELECT users.id, users.name, users.email,
                   users.role, users.is_active
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = ?
              AND sessions.is_active = 1
              AND sessions.expires_at > ?
              AND users.is_active = 1
            """,
            (token_hash, now)
        ).fetchone()

        return dict(user) if user else None
    finally:
        connection.close()

def revoke_session(token):
    if not token:
        return

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        connection.execute(
            """
            UPDATE sessions
            SET is_active = 0
            WHERE token_hash = ?
            """,
            (token_hash,)
        )
        connection.commit()
    finally:
        connection.close()