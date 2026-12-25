
import hashlib
import secrets
import sqlite3
import uuid

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, HTTPException
from pydantic import BaseModel, EmailStr, Field

from database import DATABASE_PATH
from auth import get_current_user
from permissions import require_matter_access, require_partner
from audit import record_activity


router = APIRouter(tags=["Memberships"])


ALLOWED_ROLES = ("editor", "invited_reviewer")
INVITATION_VALIDITY_DAYS = 7


class InvitationCreate(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(editor|invited_reviewer)$")


class MemberRoleUpdate(BaseModel):
    role: str = Field(pattern="^(editor|invited_reviewer)$")


def get_authenticated_user(token):
    user = get_current_user(token)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated"
        )

    return user


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def get_matter(connection, matter_id):
    matter = connection.execute(
        """
        SELECT id, name, firm_id
        FROM matters
        WHERE id = ?
        """,
        (matter_id,)
    ).fetchone()

    if not matter:
        raise HTTPException(
            status_code=404,
            detail="Matter not found"
        )

    return matter


def ensure_not_last_partner(connection, matter_id, user_id):
    partner_count = connection.execute(
        """
        SELECT COUNT(*) AS total
        FROM matter_memberships
        WHERE matter_id = ? AND role = 'partner'
        """,
        (matter_id,)
    ).fetchone()["total"]

    target = connection.execute(
        """
        SELECT role
        FROM matter_memberships
        WHERE matter_id = ? AND user_id = ?
        """,
        (matter_id, user_id)
    ).fetchone()

    if target and target["role"] == "partner" and partner_count <= 1:
        raise HTTPException(
            status_code=409,
            detail="The last partner cannot be removed or demoted"
        )


@router.get("/matters/{matter_id}/members")
def list_members(
    matter_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_authenticated_user(vaidh_session)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        require_matter_access(user, matter_id)
        get_matter(connection, matter_id)

        members = connection.execute(
            """
            SELECT
                users.id,
                users.name,
                users.email,
                matter_memberships.role
            FROM matter_memberships
            JOIN users ON users.id = matter_memberships.user_id
            WHERE matter_memberships.matter_id = ?
              AND users.is_active = 1
            ORDER BY users.name
            """,
            (matter_id,)
        ).fetchall()

        return {
            "matter_id": matter_id,
            "total_members": len(members),
            "members": [dict(member) for member in members]
        }

    finally:
        connection.close()


@router.post("/matters/{matter_id}/invitations", status_code=201)
def create_invitation(
    matter_id: str,
    data: InvitationCreate,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_authenticated_user(vaidh_session)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        require_partner(user, matter_id)
        matter = get_matter(connection, matter_id)

        email = str(data.email).lower()

        existing_user = connection.execute(
            """
            SELECT id
            FROM users
            WHERE LOWER(email) = ? AND is_active = 1
            """,
            (email,)
        ).fetchone()

        if existing_user:
            existing_membership = connection.execute(
                """
                SELECT id
                FROM matter_memberships
                WHERE matter_id = ? AND user_id = ?
                """,
                (matter_id, existing_user["id"])
            ).fetchone()

            if existing_membership:
                raise HTTPException(
                    status_code=409,
                    detail="This user is already a matter member"
                )

        connection.execute("BEGIN IMMEDIATE")

        connection.execute(
            """
            UPDATE invitations
            SET status = 'revoked',
                revoked_at = CURRENT_TIMESTAMP
            WHERE matter_id = ?
              AND email = ?
              AND status = 'pending'
            """,
            (matter_id, email)
        )

        invitation_id = str(uuid.uuid4())
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_token(raw_token)

        expires_at = (
            datetime.now(timezone.utc)
            + timedelta(days=INVITATION_VALIDITY_DAYS)
        ).isoformat()

        connection.execute(
            """
            INSERT INTO invitations (
                id, matter_id, email, role,
                token_hash, invited_by, expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                invitation_id,
                matter_id,
                email,
                data.role,
                token_hash,
                user["id"],
                expires_at
            )
        )

        connection.commit()

        record_activity(
            matter_id=matter_id,
            user_id=user["id"],
            action="invitation_created",
            description=f"Created an invitation for role: {data.role}",
            entity_type="invitation",
            entity_id=invitation_id
        )

        return {
            "message": "Invitation created successfully",
            "invitation_id": invitation_id,
            "matter_id": matter_id,
            "matter_name": matter["name"],
            "email": email,
            "role": data.role,
            "expires_at": expires_at,
            "invitation_token": raw_token
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.get("/invitations/{token}")
def validate_invitation(token: str):
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        invitation = connection.execute(
            """
            SELECT
                invitations.id,
                invitations.email,
                invitations.role,
                invitations.status,
                invitations.expires_at,
                matters.name AS matter_name,
                firms.name AS firm_name
            FROM invitations
            JOIN matters ON matters.id = invitations.matter_id
            JOIN firms ON firms.id = matters.firm_id
            WHERE invitations.token_hash = ?
            """,
            (hash_token(token),)
        ).fetchone()

        if not invitation:
            raise HTTPException(
                status_code=404,
                detail="Invitation not found"
            )

        if invitation["status"] != "pending":
            raise HTTPException(
                status_code=410,
                detail="Invitation is no longer valid"
            )

        expiry = datetime.fromisoformat(
            invitation["expires_at"]
        )

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) >= expiry:
            connection.execute(
                """
                UPDATE invitations
                SET status = 'revoked',
                    revoked_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'pending'
                """,
                (invitation["id"],)
            )
            connection.commit()

            raise HTTPException(
                status_code=410,
                detail="Invitation has expired"
            )

        return {
            "valid": True,
            "email": invitation["email"],
            "role": invitation["role"],
            "matter_name": invitation["matter_name"],
            "firm_name": invitation["firm_name"],
            "expires_at": invitation["expires_at"]
        }

    finally:
        connection.close()


@router.post("/invitations/{token}/accept")
def accept_invitation(
    token: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_authenticated_user(vaidh_session)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        connection.execute("BEGIN IMMEDIATE")

        invitation = connection.execute(
            """
            SELECT *
            FROM invitations
            WHERE token_hash = ?
            """,
            (hash_token(token),)
        ).fetchone()

        if not invitation:
            raise HTTPException(
                status_code=404,
                detail="Invitation not found"
            )

        if invitation["status"] != "pending":
            raise HTTPException(
                status_code=410,
                detail="Invitation has already been used or revoked"
            )

        expiry = datetime.fromisoformat(
            invitation["expires_at"]
        )

        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) >= expiry:
            connection.execute(
                """
                UPDATE invitations
                SET status = 'revoked',
                    revoked_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (invitation["id"],)
            )
            connection.commit()

            raise HTTPException(
                status_code=410,
                detail="Invitation has expired"
            )

        if user["email"].lower() != invitation["email"].lower():
            raise HTTPException(
                status_code=403,
                detail="This invitation belongs to another email address"
            )

        matter = get_matter(connection, invitation["matter_id"])

        other_firm_membership = connection.execute(
            """
            SELECT 1
            FROM matter_memberships mm
            JOIN matters m ON m.id = mm.matter_id
            WHERE mm.user_id = ?
              AND m.firm_id != ?
            LIMIT 1
            """,
            (user["id"], matter["firm_id"])
        ).fetchone()

        if other_firm_membership:
            raise HTTPException(
                status_code=403,
                detail="You cannot join a different firm's workspace"
            )

        existing = connection.execute(
            """
            SELECT id
            FROM matter_memberships
            WHERE matter_id = ? AND user_id = ?
            """,
            (invitation["matter_id"], user["id"])
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="You are already a member of this matter"
            )

        connection.execute(
            """
            INSERT INTO matter_memberships (
                id, user_id, matter_id, role
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                user["id"],
                invitation["matter_id"],
                invitation["role"]
            )
        )

        connection.execute(
            """
            UPDATE invitations
            SET status = 'accepted',
                accepted_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'pending'
            """,
            (invitation["id"],)
        )

        connection.commit()

        record_activity(
            matter_id=invitation["matter_id"],
            user_id=user["id"],
            action="invitation_accepted",
            description=f"Joined the matter with role: {invitation['role']}",
            entity_type="invitation",
            entity_id=invitation["id"]
        )

        return {
            "message": "Invitation accepted successfully",
            "matter_id": invitation["matter_id"],
            "role": invitation["role"]
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.patch("/matters/{matter_id}/members/{user_id}")
def update_member_role(
    matter_id: str,
    user_id: str,
    data: MemberRoleUpdate,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_authenticated_user(vaidh_session)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        require_partner(user, matter_id)
        get_matter(connection, matter_id)

        connection.execute("BEGIN IMMEDIATE")

        member = connection.execute(
            """
            SELECT id, role
            FROM matter_memberships
            WHERE matter_id = ? AND user_id = ?
            """,
            (matter_id, user_id)
        ).fetchone()

        if not member:
            raise HTTPException(
                status_code=404,
                detail="Matter member not found"
            )

        ensure_not_last_partner(connection, matter_id, user_id)

        old_role = member["role"]

        connection.execute(
            """
            UPDATE matter_memberships
            SET role = ?
            WHERE matter_id = ? AND user_id = ?
            """,
            (data.role, matter_id, user_id)
        )

        connection.commit()

        record_activity(
            matter_id=matter_id,
            user_id=user["id"],
            action="member_role_updated",
            description=f"Changed a member's role from {old_role} to {data.role}",
            entity_type="membership",
            entity_id=member["id"]
        )

        return {
            "message": "Member role updated successfully",
            "user_id": user_id,
            "role": data.role
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


@router.delete("/matters/{matter_id}/members/{user_id}")
def remove_member(
    matter_id: str,
    user_id: str,
    vaidh_session: str | None = Cookie(default=None)
):
    user = get_authenticated_user(vaidh_session)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        require_partner(user, matter_id)
        get_matter(connection, matter_id)

        connection.execute("BEGIN IMMEDIATE")

        member = connection.execute(
            """
            SELECT id, role
            FROM matter_memberships
            WHERE matter_id = ? AND user_id = ?
            """,
            (matter_id, user_id)
        ).fetchone()

        if not member:
            raise HTTPException(
                status_code=404,
                detail="Matter member not found"
            )

        ensure_not_last_partner(connection, matter_id, user_id)

        connection.execute(
            """
            DELETE FROM matter_memberships
            WHERE matter_id = ? AND user_id = ?
            """,
            (matter_id, user_id)
        )

        connection.commit()

        record_activity(
            matter_id=matter_id,
            user_id=user["id"],
            action="member_removed",
            description=f"Removed a matter member with role: {member['role']}",
            entity_type="membership",
            entity_id=member["id"]
        )

        return {
            "message": "Member access removed successfully",
            "user_id": user_id,
            "matter_id": matter_id
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
