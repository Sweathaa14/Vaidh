from permissions import require_matter_access
from fastapi import FastAPI, HTTPException, Response, Cookie, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr
from documents import router as documents_router
from comments import router as comments_router
from branches import router as branches_router
from merges import router as merges_router
from source_documents import router as source_documents_router
from memberships import router as memberships_router
from folders import router as folders_router
from search import router as search_router
from audit import router as audit_router
import sqlite3
from collaboration import router as collaboration_router
from ai_proposals import router as ai_router
from database import DATABASE_PATH
from auth import verify_password, create_session, get_current_user, revoke_session


app = FastAPI(
    title="Vaidh - Legal Collaboration Workspace",
    description="A collaborative legal document management platform",
    version="1.0.0"
)
app.include_router(documents_router)
app.include_router(comments_router)
app.include_router(branches_router)
app.include_router(merges_router)
app.include_router(source_documents_router)
app.include_router(memberships_router)
app.include_router(folders_router)
app.include_router(search_router)
app.include_router(audit_router)
app.include_router(collaboration_router)
app.include_router(ai_router)

app.add_middleware(
    CORSMiddleware,
   allow_origins=[
    "http://localhost:3000",
    "http://127.0.0.1:3000",
],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


@app.get("/")
def home():
    return {
        "message": "Vaidh backend is running!",
        "application": "Legal Collaboration Workspace"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/auth/login")
def login(data: LoginRequest, response: Response):
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row

    try:
        user = connection.execute(
            """
            SELECT id, name, email, role, password_hash, is_active
            FROM users
            WHERE email = ?
            """,
            (data.email,)
        ).fetchone()
    finally:
        connection.close()

    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not verify_password(data.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_session(user["id"])

    response.set_cookie(
        key="vaidh_session",
        value=token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=12 * 60 * 60
    )

    return {
        "message": "Login successful",
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "role": user["role"]
        }
    }


@app.get("/auth/me")
def current_user(vaidh_session: str | None = Cookie(default=None)):
    user = get_current_user(vaidh_session)

    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    return {"user": user}


@app.post("/auth/logout")
def logout(
    response: Response,
    vaidh_session: str | None = Cookie(default=None)
):
    revoke_session(vaidh_session)
    response.delete_cookie("vaidh_session")

    return {"message": "Logged out successfully"}
@app.get("/matters/{matter_id}")
def get_matter(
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
        matter = connection.execute(
            """
            SELECT id, name, firm_id, client_id
            FROM matters
            WHERE id = ?
            """,
            (matter_id,)
        ).fetchone()

        if not matter:
            raise HTTPException(status_code=404, detail="Matter not found")

        return {"matter": dict(matter)}

    finally:
        connection.close()