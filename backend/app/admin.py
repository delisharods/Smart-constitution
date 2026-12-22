# app/admin.py
# ─────────────────────────────────────────────────────────────────────────────
# Admin router — mounts at /admin/*
# Public router — mounts at /modules/* (no auth)
#
# Wire up in main.py:
#
#   from app.admin import admin_router, public_router
#   app.include_router(admin_router)
#   app.include_router(public_router)
#
# MongoDB collections used:
#   users           — existing, read-only from admin side
#   quiz_questions  — new, managed by admin
#   modules         — new, managed by admin
#   admin_users     — new, stores admin accounts
# ─────────────────────────────────────────────────────────────────────────────

from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from bson import ObjectId
from pydantic import BaseModel, EmailStr

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.db import get_database
from app.auth import create_access_token, verify_password
from app.audit import audit
from app.adaptive import DIFF_PRIOR
import os
import bcrypt

def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

# ─── Routers ──────────────────────────────────────────────────────────────────
admin_router  = APIRouter(prefix="/admin",   tags=["Admin"])
public_router = APIRouter(prefix="/modules", tags=["Modules"])  # no auth needed

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/admin/login")


# ═══════════════════════════════════════════════════════════════════════════════
# ── Schemas ───────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str

class AdminLoginResponse(BaseModel):
    token: str
    name: str
    email: str
    admin_role: str = "super_admin"

class QuizQuestionCreate(BaseModel):
    question: str
    options: List[str]
    correct: int
    category: str
    difficulty: Optional[str] = "medium"
    explanation: Optional[str] = ""

class QuizQuestionUpdate(BaseModel):
    question: Optional[str] = None
    options: Optional[List[str]] = None
    correct: Optional[int] = None
    category: Optional[str] = None
    difficulty: Optional[str] = None
    explanation: Optional[str] = None

class QuizQuestionOut(BaseModel):
    id: str
    question: str
    options: List[str]
    correct: int
    category: str
    created_at: datetime
    difficulty: str = "medium"
    explanation: str = ""
    status: str = "approved"
    source: str = "admin"
    attempts: int = 0
    accuracy: Optional[int] = None
    source_ref: Optional[Dict[str, Any]] = None


def question_out(d: dict) -> "QuizQuestionOut":
    att = d.get("attempts", 0)
    return QuizQuestionOut(
        id=str(d["_id"]), question=d["question"], options=d["options"], correct=d["correct"],
        category=d.get("category", "General"), created_at=d.get("created_at", datetime.utcnow()),
        difficulty=d.get("difficulty", "medium"), explanation=d.get("explanation", ""),
        status=d.get("status", "approved"), source=d.get("source", "admin"), attempts=att,
        accuracy=round(100 * d.get("correct_count", 0) / att) if att else None,
        source_ref=d.get("source_ref"),
    )

class ModuleCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    order: int = 1
    content: Optional[str] = ""

class ModuleUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    order: Optional[int] = None
    content: Optional[str] = None

class ModuleOut(BaseModel):
    id: str
    title: str
    description: str
    order: int
    content: str
    created_at: datetime


# ═══════════════════════════════════════════════════════════════════════════════
# ── Helpers ───────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

def object_id_str(doc: dict, key: str = "_id") -> str:
    return str(doc.get(key, ""))


async def get_current_admin(token: str = Depends(oauth2_scheme), db=Depends(get_database)):
    from jose import jwt, JWTError
    from app.config import settings
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        email: str = payload.get("sub")
        role: str  = payload.get("role")
        if not email or role != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired admin token")

    admin = await db.admin_users.find_one({"email": email})
    if not admin or admin.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin account not found")
    return admin


DEFAULT_ADMIN_EMAIL    = os.getenv("ADMIN_EMAIL", "admin@gameoflaw.in")
DEFAULT_ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@1234")


async def ensure_default_admin(db) -> str:
    """
    Called on every server start. Creates the default admin if missing, and
    repairs it (role / password hash) if it exists but is broken, so admin
    login works without having to call /admin/seed manually.
    """
    email = DEFAULT_ADMIN_EMAIL.strip().lower()
    existing = await db.admin_users.find_one({"email": email})
    if not existing:
        await db.admin_users.insert_one({
            "email": email,
            "name": "Super Admin",
            "hashed_password": get_password_hash(DEFAULT_ADMIN_PASSWORD),
            "role": "admin",
            "admin_role": "super_admin",
            "created_at": datetime.utcnow(),
        })
        return "created"
    fixes = {}
    if not existing.get("admin_role"):
        fixes["admin_role"] = "super_admin"
    if existing.get("role") != "admin":
        fixes["role"] = "admin"
    if not existing.get("hashed_password") or not verify_password(DEFAULT_ADMIN_PASSWORD, existing["hashed_password"]):
        # Only reset the password if the env var was explicitly set
        if os.getenv("ADMIN_PASSWORD") or not existing.get("hashed_password"):
            fixes["hashed_password"] = get_password_hash(DEFAULT_ADMIN_PASSWORD)
    if fixes:
        await db.admin_users.update_one({"_id": existing["_id"]}, {"$set": fixes})
        return "repaired"
    return "ok"


# ═══════════════════════════════════════════════════════════════════════════════
# ── Seed ──────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

@admin_router.post("/seed", include_in_schema=False)
async def seed_admin(db=Depends(get_database)):
    status_ = await ensure_default_admin(db)
    return {"message": f"Admin {status_}. Use /admin/login to sign in.", "email": DEFAULT_ADMIN_EMAIL}


# ═══════════════════════════════════════════════════════════════════════════════
# ── Auth ──────────────────────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

@admin_router.post("/login", response_model=AdminLoginResponse)
async def admin_login(body: AdminLoginRequest, db=Depends(get_database)):
    email = body.email.strip().lower()
    admin = await db.admin_users.find_one({"email": email})
    if not admin or not verify_password(body.password, admin["hashed_password"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin credentials")
    if admin.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account does not have admin privileges")
    token = create_access_token({"sub": admin["email"], "role": "admin"})
    return AdminLoginResponse(token=token, name=admin.get("name", "Admin"), email=admin["email"],
                              admin_role=admin.get("admin_role", "super_admin"))


# ═══════════════════════════════════════════════════════════════════════════════
# ── Quiz Questions CRUD ───────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

@admin_router.get("/questions", response_model=List[QuizQuestionOut])
async def list_questions(status: Optional[str] = None, admin=Depends(get_current_admin), db=Depends(get_database)):
    flt: Dict[str, Any] = {}
    if status == "approved":
        flt = {"$or": [{"status": "approved"}, {"status": {"$exists": False}}]}
    elif status in ("pending", "rejected"):
        flt = {"status": status}
    docs = await db.quiz_questions.find(flt).sort("created_at", -1).to_list(length=5000)
    return [question_out(d) for d in docs]


def _check_question(question: str, options: List[str], correct: int):
    if len(options) != 4 or any(not str(o).strip() for o in options):
        raise HTTPException(status_code=400, detail="Exactly 4 non-empty options required.")
    if len({str(o).strip().lower() for o in options}) != 4:
        raise HTTPException(status_code=400, detail="Options must all be different.")
    if correct not in range(4):
        raise HTTPException(status_code=400, detail="'correct' must be 0, 1, 2, or 3.")
    if len(question.strip()) < 10:
        raise HTTPException(status_code=400, detail="Question text is too short.")


@admin_router.post("/questions", response_model=QuizQuestionOut, status_code=201)
async def create_question(body: QuizQuestionCreate, admin=Depends(get_current_admin), db=Depends(get_database)):
    _check_question(body.question, body.options, body.correct)
    diff = body.difficulty if body.difficulty in DIFF_PRIOR else "medium"
    doc = {"question": body.question.strip(), "options": [o.strip() for o in body.options], "correct": body.correct,
           "category": body.category, "difficulty": diff, "explanation": body.explanation or "",
           "status": "approved", "source": "admin", "irt_b": DIFF_PRIOR[diff], "attempts": 0, "correct_count": 0,
           "created_at": datetime.utcnow(), "created_by": admin["email"]}
    result = await db.quiz_questions.insert_one(doc)
    doc["_id"] = result.inserted_id
    await audit(db, admin, "question.create", "question", str(result.inserted_id), {"category": body.category})
    return question_out(doc)


@admin_router.put("/questions/{question_id}", response_model=QuizQuestionOut)
async def update_question(question_id: str, body: QuizQuestionUpdate, admin=Depends(get_current_admin), db=Depends(get_database)):
    try:
        oid = ObjectId(question_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid question ID.")
    existing = await db.quiz_questions.find_one({"_id": oid})
    if not existing:
        raise HTTPException(status_code=404, detail="Question not found.")
    updates = {k: v for k, v in body.dict().items() if v is not None}
    _check_question(updates.get("question", existing["question"]), updates.get("options", existing["options"]),
                    updates.get("correct", existing["correct"]))
    if updates.get("difficulty") not in (None, *DIFF_PRIOR):
        updates["difficulty"] = "medium"
    if "difficulty" in updates and updates["difficulty"] != existing.get("difficulty") and existing.get("attempts", 0) < 5:
        updates["irt_b"] = DIFF_PRIOR[updates["difficulty"]]   # re-seed prior while data is thin
    updates["updated_at"] = datetime.utcnow()
    updates["updated_by"] = admin["email"]
    await db.quiz_questions.update_one({"_id": oid}, {"$set": updates})
    await audit(db, admin, "question.update", "question", question_id, {"fields": [k for k in updates if not k.startswith("updated")]})
    return question_out(await db.quiz_questions.find_one({"_id": oid}))


@admin_router.delete("/questions/{question_id}", status_code=204)
async def delete_question(question_id: str, admin=Depends(get_current_admin), db=Depends(get_database)):
    try:
        oid = ObjectId(question_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid question ID.")
    result = await db.quiz_questions.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Question not found.")
    await audit(db, admin, "question.delete", "question", question_id)


# ═══════════════════════════════════════════════════════════════════════════════
# ── Modules CRUD (admin) ──────────────────────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

@admin_router.get("/modules", response_model=List[ModuleOut])
async def list_modules(admin=Depends(get_current_admin), db=Depends(get_database)):
    cursor = db.modules.find().sort("order", 1)
    docs = await cursor.to_list(length=500)
    return [ModuleOut(id=object_id_str(d), title=d["title"], description=d.get("description", ""),
            order=d.get("order", 1), content=d.get("content", ""),
            created_at=d.get("created_at", datetime.utcnow())) for d in docs]


@admin_router.post("/modules", response_model=ModuleOut, status_code=201)
async def create_module(body: ModuleCreate, admin=Depends(get_current_admin), db=Depends(get_database)):
    doc = {"title": body.title, "description": body.description or "", "order": body.order,
           "content": body.content or "", "created_at": datetime.utcnow(), "created_by": admin["email"]}
    result = await db.modules.insert_one(doc)
    await audit(db, admin, "module.create", "module", str(result.inserted_id), {"title": body.title})
    return ModuleOut(id=str(result.inserted_id), title=doc["title"], description=doc["description"],
                     order=doc["order"], content=doc["content"], created_at=doc["created_at"])


@admin_router.put("/modules/{module_id}", response_model=ModuleOut)
async def update_module(module_id: str, body: ModuleUpdate, admin=Depends(get_current_admin), db=Depends(get_database)):
    try:
        oid = ObjectId(module_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid module ID.")
    existing = await db.modules.find_one({"_id": oid})
    if not existing:
        raise HTTPException(status_code=404, detail="Module not found.")
    updates = {k: v for k, v in body.dict().items() if v is not None}
    updates["updated_at"] = datetime.utcnow()
    updates["updated_by"] = admin["email"]
    await db.modules.update_one({"_id": oid}, {"$set": updates})
    await audit(db, admin, "module.update", "module", module_id)
    updated = await db.modules.find_one({"_id": oid})
    return ModuleOut(id=module_id, title=updated["title"], description=updated.get("description", ""),
                     order=updated.get("order", 1), content=updated.get("content", ""),
                     created_at=updated.get("created_at", datetime.utcnow()))


@admin_router.delete("/modules/{module_id}", status_code=204)
async def delete_module(module_id: str, admin=Depends(get_current_admin), db=Depends(get_database)):
    try:
        oid = ObjectId(module_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid module ID.")
    result = await db.modules.delete_one({"_id": oid})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Module not found.")
    await audit(db, admin, "module.delete", "module", module_id)


# ═══════════════════════════════════════════════════════════════════════════════
# ── Public Endpoints — no auth required ───────────────────────────────────────
# ═══════════════════════════════════════════════════════════════════════════════

@public_router.get("/public")
async def get_public_modules(db=Depends(get_database)):
    """
    Called by Modules.jsx to show admin-added modules to all users.
    No token required — public read endpoint.
    """
    cursor = db.modules.find().sort("order", 1)
    docs = await cursor.to_list(length=500)
    return [
        {
            "id":          str(d["_id"]),
            "title":       d["title"],
            "description": d.get("description", ""),
            "order":       d.get("order", 1),
            "content":     d.get("content", ""),
            "created_at":  d.get("created_at", None),
        }
        for d in docs
    ]