# app/admin_ext.py
# ─────────────────────────────────────────────────────────────────────────────
# Extended admin API (mounted at /admin/*, same auth as admin.py)
#
#   Analytics        GET  /admin/analytics
#   User management  GET  /admin/users                (list + learning stats)
#                    POST /admin/users/{id}/block
#                    POST /admin/users/{id}/reset-password
#                    GET  /admin/users/{id}/timeline
#   Moderation       POST /admin/questions/{id}/review      approve | reject | pending
#                    POST /admin/questions/bulk-review
#                    POST /admin/questions/generate         RAG-grounded AI drafts → pending
#   Import / export  POST /admin/questions/import?dry_run=  CSV upload with validation
#                    GET  /admin/questions/export
#   RAG console      GET  /admin/rag/stats | /search | /logs,  POST /admin/rag/reindex
#   PDF library      GET/POST /admin/pdfs,  DELETE /admin/pdfs/{name}
#   Audit log        GET  /admin/audit
#   Admin accounts   GET/POST/DELETE /admin/admins
#   Announcements    CRUD /admin/announcements,  public GET /announcements/active
#
# Roles:  super_admin  – everything
#         content_editor – questions, modules, moderation, import/export,
#                          PDF upload, announcements, analytics, RAG console
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import csv
import io
import re
import secrets
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import bcrypt
from bson import ObjectId
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field

from app import llm, rag
from app.admin import get_current_admin
from app.adaptive import DIFF_PRIOR, level_label, mastery_pct
from app.audit import audit
from app.db import get_database

ext_router = APIRouter(prefix="/admin", tags=["Admin (extended)"])
announcements_public = APIRouter(prefix="/announcements", tags=["Announcements"])

DIFFICULTIES = ("easy", "medium", "hard")
MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 2000


# ─── Role helpers ────────────────────────────────────────────────────────────
def admin_role(admin: dict) -> str:
    return admin.get("admin_role", "super_admin")


async def require_super(admin=Depends(get_current_admin)):
    if admin_role(admin) != "super_admin":
        raise HTTPException(status_code=403, detail="Super-admin permission required for this action.")
    return admin


def _oid(value: str, what: str = "ID") -> ObjectId:
    try:
        return ObjectId(value)
    except Exception:
        raise HTTPException(status_code=400, detail=f"Invalid {what}.")


def _hash(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", text.lower())).strip()


# ═════════════════════════════════════════════════════════════════════════════
# Question validation (shared by create / import / AI generation)
# ═════════════════════════════════════════════════════════════════════════════
def validate_question(raw: dict) -> tuple[Optional[dict], Optional[str]]:
    q = str(raw.get("question", "")).strip()
    opts = [str(o).strip() for o in (raw.get("options") or [])]
    if len(q) < 10 or len(q) > 600:
        return None, "Question must be 10–600 characters."
    if len(opts) != 4 or any(not o for o in opts):
        return None, "Exactly 4 non-empty options are required."
    if len({o.lower() for o in opts}) != 4:
        return None, "Options must all be different."
    try:
        correct = int(raw.get("correct"))
    except (TypeError, ValueError):
        return None, "'correct' must be 0–3 (A–D)."
    if correct not in range(4):
        return None, "'correct' must be 0–3 (A–D)."
    cat = str(raw.get("category", "")).strip()[:40] or "General"
    diff = str(raw.get("difficulty", "medium")).strip().lower()
    if diff not in DIFFICULTIES:
        diff = "medium"
    return {
        "question": q, "options": opts, "correct": correct, "category": cat,
        "difficulty": diff, "explanation": str(raw.get("explanation", "")).strip()[:600],
    }, None


async def _existing_keys(db) -> set:
    docs = await db.quiz_questions.find({}, {"question": 1}).to_list(length=20000)
    return {_norm(d["question"]) for d in docs}


def _new_doc(clean: dict, admin_email: str, status: str, source: str, extra: Optional[dict] = None) -> dict:
    d = {**clean, "status": status, "source": source, "irt_b": DIFF_PRIOR[clean["difficulty"]],
         "attempts": 0, "correct_count": 0, "created_at": datetime.utcnow(), "created_by": admin_email}
    d.update(extra or {})
    return d


# ═════════════════════════════════════════════════════════════════════════════
# Analytics
# ═════════════════════════════════════════════════════════════════════════════
@ext_router.get("/analytics")
async def analytics(admin=Depends(get_current_admin), db=Depends(get_database)):
    now = datetime.utcnow()
    since = now - timedelta(days=13)
    since_day = since.replace(hour=0, minute=0, second=0, microsecond=0)

    users_total = await db.users.count_documents({})
    blocked = await db.users.count_documents({"blocked": True})
    q_by_status = {"approved": 0, "pending": 0, "rejected": 0}
    for d in await db.quiz_questions.find({}, {"status": 1}).to_list(length=50000):
        q_by_status[d.get("status", "approved")] = q_by_status.get(d.get("status", "approved"), 0) + 1

    attempts = await db.adaptive_attempts.find({}, {"user_id": 1, "topic": 1, "correct": 1, "ts": 1}).to_list(length=100000)
    total_attempts = len(attempts)
    accuracy = round(100 * sum(a["correct"] for a in attempts) / total_attempts) if total_attempts else None

    # Daily active users = distinct users with any logged activity or adaptive answer
    day_users: Dict[str, set] = defaultdict(set)
    for a in attempts:
        if a["ts"] >= since_day:
            day_users[a["ts"].date().isoformat()].add(a["user_id"])
    for ua in await db.user_activity.find({"last_activity_date": {"$gte": since_day}}).to_list(length=5000):
        for act in ua.get("activities", []):
            ts = act.get("timestamp")
            if isinstance(ts, datetime) and ts >= since_day:
                day_users[ts.date().isoformat()].add(ua["user_id"])
    dau = []
    for i in range(14):
        day = (since_day + timedelta(days=i)).date().isoformat()
        dau.append({"date": day, "users": len(day_users.get(day, ()))})

    # Per-topic accuracy + average mastery
    topic_stats: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"attempts": 0, "correct": 0, "learners": set()})
    for a in attempts:
        t = topic_stats[a["topic"]]
        t["attempts"] += 1
        t["correct"] += 1 if a["correct"] else 0
        t["learners"].add(a["user_id"])
    thetas: Dict[str, List[float]] = defaultdict(list)
    for lm in await db.learner_models.find({}, {"topics": 1}).to_list(length=5000):
        for st in lm.get("topics", {}).values():
            if st.get("n", 0) > 0:
                thetas[st.get("name", "")].append(st["theta"])
    topics = []
    for name, t in sorted(topic_stats.items()):
        th = thetas.get(name, [])
        topics.append({
            "topic": name, "attempts": t["attempts"], "learners": len(t["learners"]),
            "accuracy": round(100 * t["correct"] / t["attempts"]),
            "avg_mastery": mastery_pct(sum(th) / len(th)) if th else None,
        })

    hardest = []
    cursor = db.quiz_questions.find({"attempts": {"$gte": 3}, "status": {"$ne": "rejected"}})
    for d in await cursor.to_list(length=5000):
        hardest.append({"id": str(d["_id"]), "question": d["question"], "category": d.get("category", ""),
                        "attempts": d["attempts"], "accuracy": round(100 * d.get("correct_count", 0) / d["attempts"]),
                        "difficulty_b": round(d.get("irt_b", 0.0), 2)})
    hardest.sort(key=lambda x: x["accuracy"])

    chat = await db.chat_logs.find({}).sort("ts", -1).to_list(length=500)
    week_ago = now - timedelta(days=7)
    rag_stats = {
        "questions_total": await db.chat_logs.count_documents({}),
        "questions_7d": sum(1 for c in chat if c["ts"] >= week_ago),
        "low_confidence_pct": round(100 * sum(1 for c in chat if c.get("low_confidence")) / len(chat)) if chat else None,
        "avg_latency_ms": round(sum(c.get("latency_ms", 0) for c in chat) / len(chat)) if chat else None,
        "top_sources": Counter(c.get("top_doc", "") for c in chat if c.get("top_doc")).most_common(5),
    }
    return {
        "totals": {"users": users_total, "blocked": blocked, "questions": q_by_status,
                   "attempts": total_attempts, "accuracy": accuracy,
                   "pdf_quizzes": await db.pdf_quizzes.count_documents({})},
        "dau": dau, "topics": topics, "hardest": hardest[:8], "rag": rag_stats,
    }


# ═════════════════════════════════════════════════════════════════════════════
# User management (super_admin)
# ═════════════════════════════════════════════════════════════════════════════
@ext_router.get("/users")
async def list_users(admin=Depends(require_super), db=Depends(get_database)):
    users = await db.users.find({}, {"hashed_password": 0}).to_list(length=5000)
    models = {m["user_id"]: m for m in await db.learner_models.find({}).to_list(length=5000)}
    out = []
    for u in users:
        uid = str(u["_id"])
        topics = (models.get(uid) or {}).get("topics", {})
        n = sum(t.get("n", 0) for t in topics.values())
        c = sum(t.get("correct", 0) for t in topics.values())
        active = [t["theta"] for t in topics.values() if t.get("n", 0) > 0]
        out.append({
            "id": uid, "name": u.get("username", ""), "email": u.get("email", ""),
            "blocked": bool(u.get("blocked")), "created_at": u.get("created_at"),
            "last_active": u.get("last_active_date"),
            "attempts": n, "accuracy": round(100 * c / n) if n else None,
            "mastery": mastery_pct(sum(active) / len(active)) if active else None,
            "reviews_pending": len((models.get(uid) or {}).get("reviews", {})),
        })
    out.sort(key=lambda r: (r["last_active"] or datetime.min), reverse=True)
    return out


class BlockBody(BaseModel):
    blocked: bool


@ext_router.post("/users/{user_id}/block")
async def block_user(user_id: str, body: BlockBody, admin=Depends(require_super), db=Depends(get_database)):
    oid = _oid(user_id, "user ID")
    user = await db.users.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    await db.users.update_one({"_id": oid}, {"$set": {"blocked": body.blocked}})
    await audit(db, admin, "user.block" if body.blocked else "user.unblock", "user", user_id, {"email": user.get("email")})
    return {"id": user_id, "blocked": body.blocked}


@ext_router.post("/users/{user_id}/reset-password")
async def reset_user_password(user_id: str, admin=Depends(require_super), db=Depends(get_database)):
    oid = _oid(user_id, "user ID")
    user = await db.users.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    temp = "Tmp-" + secrets.token_urlsafe(7)
    await db.users.update_one({"_id": oid}, {"$set": {"hashed_password": _hash(temp)}})
    await audit(db, admin, "user.reset_password", "user", user_id, {"email": user.get("email")})
    return {"email": user.get("email"), "temporary_password": temp,
            "note": "Shown once. Ask the user to change it after logging in."}


@ext_router.get("/users/{user_id}/timeline")
async def user_timeline(user_id: str, admin=Depends(require_super), db=Depends(get_database)):
    oid = _oid(user_id, "user ID")
    user = await db.users.find_one({"_id": oid}, {"hashed_password": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    events = []
    ua = await db.user_activity.find_one({"user_id": user_id}) or {}
    for a in ua.get("activities", [])[-60:]:
        events.append({"ts": a.get("timestamp"), "type": a.get("action", "activity"), "detail": ""})
    for a in await db.adaptive_attempts.find({"user_id": user_id}).sort("ts", -1).to_list(length=60):
        events.append({"ts": a["ts"], "type": "adaptive_answer",
                       "detail": f"{a['topic']} — {'correct' if a['correct'] else 'wrong'} (θ {a['theta_before']:+.2f} → {a['theta_after']:+.2f})"})
    events = [e for e in events if isinstance(e["ts"], datetime)]
    events.sort(key=lambda e: e["ts"], reverse=True)
    lm = await db.learner_models.find_one({"user_id": user_id}) or {}
    topics = [{"topic": t.get("name", k), "mastery": mastery_pct(t["theta"]), "level": level_label(t["theta"]),
               "attempts": t["n"]} for k, t in lm.get("topics", {}).items() if t.get("n", 0) > 0]
    return {"user": {"id": user_id, "name": user.get("username"), "email": user.get("email"),
                     "blocked": bool(user.get("blocked"))},
            "topics": topics, "events": events[:80]}


# ═════════════════════════════════════════════════════════════════════════════
# Moderation
# ═════════════════════════════════════════════════════════════════════════════
class ReviewBody(BaseModel):
    action: Literal["approve", "reject", "pending"]


class BulkReviewBody(BaseModel):
    ids: List[str]
    action: Literal["approve", "reject", "pending"]


_STATUS = {"approve": "approved", "reject": "rejected", "pending": "pending"}


@ext_router.post("/questions/{question_id}/review")
async def review_question(question_id: str, body: ReviewBody, admin=Depends(get_current_admin), db=Depends(get_database)):
    oid = _oid(question_id, "question ID")
    res = await db.quiz_questions.update_one(
        {"_id": oid},
        {"$set": {"status": _STATUS[body.action], "reviewed_by": admin["email"], "reviewed_at": datetime.utcnow()}},
    )
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Question not found.")
    await audit(db, admin, f"question.{body.action}", "question", question_id)
    return {"id": question_id, "status": _STATUS[body.action]}


@ext_router.post("/questions/bulk-review")
async def bulk_review(body: BulkReviewBody, admin=Depends(get_current_admin), db=Depends(get_database)):
    if not body.ids or len(body.ids) > 500:
        raise HTTPException(status_code=400, detail="Provide 1–500 question IDs.")
    oids = [_oid(i, "question ID") for i in body.ids]
    res = await db.quiz_questions.update_many(
        {"_id": {"$in": oids}},
        {"$set": {"status": _STATUS[body.action], "reviewed_by": admin["email"], "reviewed_at": datetime.utcnow()}},
    )
    await audit(db, admin, f"question.bulk_{body.action}", "question", "", {"count": res.modified_count})
    return {"updated": res.modified_count, "status": _STATUS[body.action]}


class GenerateBody(BaseModel):
    topic: str = Field(min_length=3, max_length=80)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    count: int = Field(default=5, ge=1, le=10)


@ext_router.post("/questions/generate")
async def generate_questions(body: GenerateBody, admin=Depends(get_current_admin), db=Depends(get_database)):
    """RAG-grounded drafting: questions are written from retrieved constitutional text, saved as 'pending'."""
    results = await run_in_threadpool(rag.retrieve, f"{body.topic} Indian Constitution", 5)
    if not results:
        raise HTTPException(status_code=422, detail="No source text found – upload PDFs in the PDF Library first.")
    context = rag.build_context(results, max_chars=6000)
    prompt = f"""You are an examiner writing multiple-choice questions on the Indian Constitution.
Write {body.count} {body.difficulty}-level questions on "{body.topic}" using ONLY the numbered source excerpts below.
Every question must be answerable from the excerpts. Distractors must be plausible but clearly wrong.

Return ONLY a JSON array, no commentary. Each item:
{{"question": "...", "options": ["A","B","C","D"], "correct": 0, "explanation": "one sentence", "source": 1}}
"correct" is the 0-based index of the right option; "source" is the [n] of the excerpt used.

SOURCES:
{context}"""
    try:
        raw = await run_in_threadpool(llm.complete, [{"role": "user", "content": prompt}], 0.4, 3000)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI generation failed: {exc}")
    items = llm.extract_json(raw)
    if not isinstance(items, list):
        raise HTTPException(status_code=502, detail="The AI reply could not be parsed. Try again.")

    keys = await _existing_keys(db)
    created, rejected = [], []
    for it in items:
        if not isinstance(it, dict):
            continue
        clean, err = validate_question({**it, "category": body.topic, "difficulty": body.difficulty})
        if err or _norm(clean["question"]) in keys:
            rejected.append(err or "duplicate")
            continue
        n = it.get("source")
        ref = results[n - 1] if isinstance(n, int) and 1 <= n <= len(results) else results[0]
        doc = _new_doc(clean, admin["email"], "pending", "ai-rag", {
            "source_ref": {"doc": ref["doc_label"], "page": ref["page"], "article": ref.get("article", "")}})
        res = await db.quiz_questions.insert_one(doc)
        keys.add(_norm(clean["question"]))
        created.append({"id": str(res.inserted_id), **clean, "source_ref": doc["source_ref"]})
    await audit(db, admin, "question.generate", "question", "", {"topic": body.topic, "created": len(created)})
    return {"created": created, "skipped": len(rejected), "status": "pending"}


# ═════════════════════════════════════════════════════════════════════════════
# CSV import / export
# ═════════════════════════════════════════════════════════════════════════════
_LETTERS = {"a": 0, "b": 1, "c": 2, "d": 3, "1": 0, "2": 1, "3": 2, "4": 3}


def _parse_csv(content: bytes) -> List[dict]:
    text = content.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV is empty.")
    reader.fieldnames = [f.strip().lower() for f in reader.fieldnames]
    need = {"question", "option_a", "option_b", "option_c", "option_d", "correct"}
    missing = need - set(reader.fieldnames)
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing column(s): {', '.join(sorted(missing))}")
    rows = []
    for i, r in enumerate(reader, start=2):  # row 1 = header
        if i - 1 > MAX_CSV_ROWS:
            raise HTTPException(status_code=400, detail=f"Too many rows (max {MAX_CSV_ROWS}).")
        rows.append((i, r))
    return rows


@ext_router.post("/questions/import")
async def import_questions(
    file: UploadFile = File(...),
    dry_run: bool = Query(True),
    admin=Depends(get_current_admin),
    db=Depends(get_database),
):
    content = await file.read()
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV too large (max 2 MB).")
    rows = _parse_csv(content)
    keys = await _existing_keys(db)
    valid, errors, duplicates = [], [], []
    for line, r in rows:
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        letter = r.get("correct", "").lower()
        if letter not in _LETTERS:
            errors.append({"row": line, "error": "'correct' must be A, B, C or D (or 1–4)."})
            continue
        clean, err = validate_question({
            "question": r.get("question"), "options": [r.get("option_a"), r.get("option_b"), r.get("option_c"), r.get("option_d")],
            "correct": _LETTERS[letter], "category": r.get("category"), "difficulty": r.get("difficulty"),
            "explanation": r.get("explanation"),
        })
        if err:
            errors.append({"row": line, "error": err})
            continue
        k = _norm(clean["question"])
        if k in keys:
            duplicates.append({"row": line, "question": clean["question"][:80]})
            continue
        keys.add(k)
        valid.append(clean)

    inserted = 0
    if not dry_run and valid:
        docs = [_new_doc(c, admin["email"], "approved", "csv-import") for c in valid]
        await db.quiz_questions.insert_many(docs)
        inserted = len(docs)
        await audit(db, admin, "question.import", "question", "", {"file": file.filename, "inserted": inserted})
    return {"dry_run": dry_run, "total_rows": len(rows), "valid": len(valid), "inserted": inserted,
            "errors": errors[:50], "duplicates": duplicates[:50],
            "preview": [{"question": c["question"], "category": c["category"], "difficulty": c["difficulty"]} for c in valid[:5]]}


@ext_router.get("/questions/export")
async def export_questions(status: Optional[str] = None, admin=Depends(get_current_admin), db=Depends(get_database)):
    flt: Dict[str, Any] = {}
    if status in ("approved", "pending", "rejected"):
        flt["status"] = status
    docs = await db.quiz_questions.find(flt).sort("category", 1).to_list(length=50000)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["question", "option_a", "option_b", "option_c", "option_d", "correct", "category", "difficulty", "explanation", "status"])
    for d in docs:
        o = d["options"]
        w.writerow([d["question"], *o, "ABCD"[d["correct"]], d.get("category", ""), d.get("difficulty", "medium"),
                    d.get("explanation", ""), d.get("status", "approved")])
    await audit(db, admin, "question.export", "question", "", {"rows": len(docs)})
    data = io.BytesIO(("\ufeff" + buf.getvalue()).encode("utf-8"))
    return StreamingResponse(data, media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="quiz_questions.csv"'})


# ═════════════════════════════════════════════════════════════════════════════
# RAG console
# ═════════════════════════════════════════════════════════════════════════════
@ext_router.get("/rag/stats")
async def rag_stats(admin=Depends(get_current_admin)):
    return await run_in_threadpool(rag.index_stats)


@ext_router.get("/rag/search")
async def rag_search(q: str = Query(min_length=2, max_length=300), k: int = Query(5, ge=1, le=10),
                     admin=Depends(get_current_admin)):
    results = await run_in_threadpool(rag.retrieve, q, k)
    return [{k_: v for k_, v in r.items() if k_ != "text"} | {"text": r["text"][:900]} for r in results]


@ext_router.post("/rag/reindex")
async def rag_reindex(admin=Depends(get_current_admin), db=Depends(get_database)):
    await run_in_threadpool(rag.build_index, True)
    await audit(db, admin, "rag.reindex", "rag")
    return rag.index_stats()


@ext_router.get("/rag/logs")
async def rag_logs(limit: int = Query(40, ge=1, le=200), only_low: bool = False,
                   admin=Depends(get_current_admin), db=Depends(get_database)):
    flt = {"low_confidence": True} if only_low else {}
    docs = await db.chat_logs.find(flt).sort("ts", -1).to_list(length=limit)
    return [{"id": str(d["_id"]), "ts": d["ts"], "question": d["question"], "top_doc": d.get("top_doc", ""),
             "top_article": d.get("top_article", ""), "coverage": d.get("coverage"),
             "low_confidence": d.get("low_confidence", False), "latency_ms": d.get("latency_ms")} for d in docs]


# ═════════════════════════════════════════════════════════════════════════════
# PDF library
# ═════════════════════════════════════════════════════════════════════════════
def _safe_pdf_name(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]", "_", Path(name or "").name)
    if not base.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf files are allowed.")
    return base[:120]


def _pdf_pages(path: Path) -> int:
    try:
        import pymupdf as fitz
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore
    with fitz.open(str(path)) as d:
        return d.page_count


@ext_router.get("/pdfs")
async def list_pdfs(admin=Depends(get_current_admin)):
    stats = await run_in_threadpool(rag.index_stats)
    per_doc = stats.get("documents", {})
    out = []
    for p in sorted(rag.PDF_DIR.glob("*.pdf")):
        try:
            pages = await run_in_threadpool(_pdf_pages, p)
        except Exception:
            pages = None
        out.append({"name": p.name, "size_kb": round(p.stat().st_size / 1024), "pages": pages,
                    "chunks": per_doc.get(p.name, 0), "modified": datetime.utcfromtimestamp(p.stat().st_mtime)})
    return out


@ext_router.post("/pdfs", status_code=201)
async def upload_pdf(file: UploadFile = File(...), admin=Depends(get_current_admin), db=Depends(get_database)):
    name = _safe_pdf_name(file.filename)
    content = await file.read()
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="PDF too large (max 25 MB).")
    if not content.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="That file is not a valid PDF.")
    target = rag.PDF_DIR / name
    rag.PDF_DIR.mkdir(parents=True, exist_ok=True)
    replaced = target.exists()
    target.write_bytes(content)
    try:
        chunks = await run_in_threadpool(rag.extract_chunks, target)
    except Exception:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The PDF could not be read.")
    if sum(len(c["text"]) for c in chunks) < 200:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="No extractable text – scanned PDFs need OCR first.")
    stats = await run_in_threadpool(rag.build_index, True)
    await audit(db, admin, "pdf.replace" if replaced else "pdf.upload", "pdf", name, {"chunks": len(chunks)})
    return {"name": name, "chunks": len(chunks), "replaced": replaced, "total_chunks": rag.index_stats()["chunks"]}


@ext_router.delete("/pdfs/{name}", status_code=204)
async def delete_pdf(name: str, admin=Depends(require_super), db=Depends(get_database)):
    safe = _safe_pdf_name(name)
    target = (rag.PDF_DIR / safe).resolve()
    if target.parent != rag.PDF_DIR.resolve() or not target.exists():
        raise HTTPException(status_code=404, detail="PDF not found.")
    target.unlink()
    await run_in_threadpool(rag.build_index, True)
    await audit(db, admin, "pdf.delete", "pdf", safe)


# ═════════════════════════════════════════════════════════════════════════════
# Audit log + admin accounts (super_admin)
# ═════════════════════════════════════════════════════════════════════════════
@ext_router.get("/audit")
async def audit_log(limit: int = Query(100, ge=1, le=500), action: Optional[str] = None,
                    admin=Depends(require_super), db=Depends(get_database)):
    flt = {"action": {"$regex": f"^{re.escape(action)}"}} if action else {}
    docs = await db.audit_logs.find(flt).sort("ts", -1).to_list(length=limit)
    return [{"id": str(d["_id"]), "ts": d["ts"], "admin": d["admin"], "role": d.get("admin_role"),
             "action": d["action"], "target_type": d.get("target_type", ""), "target_id": d.get("target_id", ""),
             "details": d.get("details", {})} for d in docs]


class AdminCreate(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=8, max_length=72)
    admin_role: Literal["super_admin", "content_editor"] = "content_editor"


@ext_router.get("/admins")
async def list_admins(admin=Depends(require_super), db=Depends(get_database)):
    docs = await db.admin_users.find({}).to_list(length=200)
    return [{"id": str(d["_id"]), "email": d["email"], "name": d.get("name", ""),
             "admin_role": d.get("admin_role", "super_admin"), "created_at": d.get("created_at")} for d in docs]


@ext_router.post("/admins", status_code=201)
async def create_admin(body: AdminCreate, admin=Depends(require_super), db=Depends(get_database)):
    email = body.email.strip().lower()
    if await db.admin_users.find_one({"email": email}):
        raise HTTPException(status_code=409, detail="An admin with this email already exists.")
    res = await db.admin_users.insert_one({
        "email": email, "name": body.name.strip(), "hashed_password": _hash(body.password),
        "role": "admin", "admin_role": body.admin_role, "created_at": datetime.utcnow(), "created_by": admin["email"],
    })
    await audit(db, admin, "admin.create", "admin", str(res.inserted_id), {"email": email, "admin_role": body.admin_role})
    return {"id": str(res.inserted_id), "email": email, "admin_role": body.admin_role}


@ext_router.delete("/admins/{admin_id}", status_code=204)
async def delete_admin(admin_id: str, admin=Depends(require_super), db=Depends(get_database)):
    oid = _oid(admin_id, "admin ID")
    target = await db.admin_users.find_one({"_id": oid})
    if not target:
        raise HTTPException(status_code=404, detail="Admin not found.")
    if target["email"] == admin["email"]:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")
    await db.admin_users.delete_one({"_id": oid})
    await audit(db, admin, "admin.delete", "admin", admin_id, {"email": target["email"]})


# ═════════════════════════════════════════════════════════════════════════════
# Announcements
# ═════════════════════════════════════════════════════════════════════════════
class AnnouncementBody(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    message: str = Field(min_length=2, max_length=400)
    level: Literal["info", "success", "warning"] = "info"
    active: bool = True
    expires_at: Optional[datetime] = None


def _ann_out(d: dict) -> dict:
    return {"id": str(d["_id"]), "title": d["title"], "message": d["message"], "level": d.get("level", "info"),
            "active": d.get("active", True), "expires_at": d.get("expires_at"), "created_at": d.get("created_at")}


@ext_router.get("/announcements")
async def list_announcements(admin=Depends(get_current_admin), db=Depends(get_database)):
    return [_ann_out(d) for d in await db.announcements.find({}).sort("created_at", -1).to_list(length=200)]


@ext_router.post("/announcements", status_code=201)
async def create_announcement(body: AnnouncementBody, admin=Depends(get_current_admin), db=Depends(get_database)):
    doc = {**body.dict(), "created_at": datetime.utcnow(), "created_by": admin["email"]}
    res = await db.announcements.insert_one(doc)
    await audit(db, admin, "announcement.create", "announcement", str(res.inserted_id), {"title": body.title})
    return _ann_out({**doc, "_id": res.inserted_id})


@ext_router.put("/announcements/{ann_id}")
async def update_announcement(ann_id: str, body: AnnouncementBody, admin=Depends(get_current_admin), db=Depends(get_database)):
    oid = _oid(ann_id, "announcement ID")
    res = await db.announcements.update_one({"_id": oid}, {"$set": {**body.dict(), "updated_by": admin["email"]}})
    if res.matched_count == 0:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    await audit(db, admin, "announcement.update", "announcement", ann_id, {"active": body.active})
    return _ann_out(await db.announcements.find_one({"_id": oid}))


@ext_router.delete("/announcements/{ann_id}", status_code=204)
async def delete_announcement(ann_id: str, admin=Depends(get_current_admin), db=Depends(get_database)):
    oid = _oid(ann_id, "announcement ID")
    res = await db.announcements.delete_one({"_id": oid})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Announcement not found.")
    await audit(db, admin, "announcement.delete", "announcement", ann_id)


@announcements_public.get("/active")
async def active_announcements(db=Depends(get_database)):
    now = datetime.utcnow()
    docs = await db.announcements.find({"active": True}).sort("created_at", -1).to_list(length=20)
    return [_ann_out(d) for d in docs if not d.get("expires_at") or d["expires_at"] > now][:3]
