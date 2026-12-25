
import json
import sqlite3
import hashlib
import secrets
from pathlib import Path

from database import DATABASE_PATH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SEED_FILE = PROJECT_ROOT / "project-data" / "seed_data.json"

DEMO_PASSWORD = "VaidhDemo!2026"


def hash_password(password):
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        600000
    )
    return salt.hex() + ":" + password_hash.hex()


def seed_database():
    if not SEED_FILE.exists():
        raise FileNotFoundError(f"Seed file not found: {SEED_FILE}")

    with open(SEED_FILE, "r", encoding="utf-8") as file:
        data = json.load(file)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        cursor = connection.cursor()

        for firm in data["firms"]:
            cursor.execute(
                "INSERT OR IGNORE INTO firms (id, name) VALUES (?, ?)",
                (firm["id"], firm["name"])
            )

        for client in data["clients"]:
            cursor.execute(
                """INSERT OR IGNORE INTO clients
                (id, firm_id, name) VALUES (?, ?, ?)""",
                (client["id"], client["firm_id"], client["name"])
            )

        for matter in data["matters"]:
            cursor.execute(
                """INSERT OR IGNORE INTO matters
                (id, firm_id, client_id, name)
                VALUES (?, ?, ?, ?)""",
                (
                    matter["id"],
                    matter["firm_id"],
                    matter["client_id"],
                    matter["name"]
                )
            )

        for user in data["users"]:
            cursor.execute(
                """INSERT OR IGNORE INTO users
                (id, name, email, role, password_hash)
                VALUES (?, ?, ?, ?, ?)""",
                (
                    user["id"],
                    user["name"],
                    user["email"],
                    user["role"],
                    hash_password(DEMO_PASSWORD)
                )
            )

        for membership in data["memberships"]:
            membership_id = (
                f"MEM-{membership['user_id']}-{membership['matter_id']}"
            )

            cursor.execute(
                """INSERT OR IGNORE INTO matter_memberships
                (id, user_id, matter_id, role)
                VALUES (?, ?, ?, ?)""",
                (
                    membership_id,
                    membership["user_id"],
                    membership["matter_id"],
                    membership["role"]
                )
            )

        connection.commit()

        print("Seed data imported successfully!")
        print("Firms:", cursor.execute("SELECT COUNT(*) FROM firms").fetchone()[0])
        print("Clients:", cursor.execute("SELECT COUNT(*) FROM clients").fetchone()[0])
        print("Matters:", cursor.execute("SELECT COUNT(*) FROM matters").fetchone()[0])
        print("Users:", cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        print(
            "Memberships:",
            cursor.execute("SELECT COUNT(*) FROM matter_memberships").fetchone()[0]
        )
        print("Temporary demo password for all users:", DEMO_PASSWORD)

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    seed_database()
