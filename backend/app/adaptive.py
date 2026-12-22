# app/adaptive.py
# ─────────────────────────────────────────────────────────────────────────────
# Adaptive quizzing engine.
#
# Student model  : one ability value θ per topic (Rasch / 1-parameter IRT)
# Item model     : every question has a difficulty b (logit scale), calibrated
#                  online from everyone's answers
#
#     P(correct) = σ(θ − b),      σ(x) = 1 / (1 + e^−x)
#
# After every answer (x = 1 correct, 0 wrong) both sides take a stochastic-
# gradient step on the log-likelihood (this is the Elo / online-Rasch update):
#
#     θ ← θ + K_u · (x − P)         b ← b − K_q · (x − P)
#
# K shrinks as evidence accumulates (large steps while we know little).
#
# Item selection : choose the question whose predicted success probability is
#                  closest to TARGET_P = 0.70 ("desirable difficulty": hard enough
#                  to learn from, easy enough to stay motivated), with bonuses
#                  for due reviews and unexplored questions.
# Topic selection: weakest / least-explored topic first.
# Spaced repeat  : wrong answers enter an SM-2 review schedule (1d → 6d → ×EF …)
#
# Collections: quiz_questions, learner_models, adaptive_attempts
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import json
import math
import random
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.auth import get_current_user
from app.db import get_database

adaptive_router = APIRouter(prefix="/adaptive", tags=["Adaptive Quiz"])

TARGET_P = 0.70
THETA_MIN, THETA_MAX = -3.0, 3.0
B_MIN, B_MAX = -3.0, 3.0
DIFF_PRIOR = {"easy": -1.0, "medium": 0.0, "hard": 1.0}
RECENT_WINDOW = 8
SEEN_LIMIT = 500
APPROVED = {"$or": [{"status": "approved"}, {"status": {"$exists": False}}]}


# ═════════════════════════════════════════════════════════════════════════════
# Pure model functions (unit-tested in tests/test_adaptive.py)
# ═════════════════════════════════════════════════════════════════════════════
def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def p_correct(theta: float, b: float) -> float:
    return sigmoid(theta - b)


def user_step(n_answered: int) -> float:
    return max(0.12, 0.6 / math.sqrt(1 + n_answered / 4))


def item_step(n_attempts: int) -> float:
    return max(0.03, 0.25 / math.sqrt(1 + n_attempts / 10))


def update_ratings(theta: float, b: float, n_user: int, n_item: int, correct: bool) -> Tuple[float, float, float]:
    """Returns (theta_new, b_new, p_expected)."""
    p = p_correct(theta, b)
    x = 1.0 if correct else 0.0
    theta_new = clamp(theta + user_step(n_user) * (x - p), THETA_MIN, THETA_MAX)
    b_new = clamp(b - item_step(n_item) * (x - p), B_MIN, B_MAX)
    return theta_new, b_new, p


def mastery_pct(theta: float) -> int:
    """Expected accuracy on an average-difficulty (b = 0) question, as a percent."""
    return round(100 * sigmoid(theta))


def level_label(theta: float) -> str:
    if theta < -1.0:
        return "Beginner"
    if theta < -0.2:
        return "Developing"
    if theta < 0.6:
        return "Proficient"
    if theta < 1.4:
        return "Advanced"
    return "Expert"


def sm2_update(state: Optional[dict], correct: bool, fast: bool, now: datetime) -> dict:
    """SuperMemo-2. quality: wrong=2, correct=4, correct-and-fast=5."""
    st = dict(state or {"ef": 2.5, "reps": 0, "interval": 0})
    q = 2 if not correct else (5 if fast else 4)
    if q < 3:
        st["reps"], st["interval"] = 0, 1
    else:
        st["reps"] += 1
        if st["reps"] == 1:
            st["interval"] = 1
        elif st["reps"] == 2:
            st["interval"] = 6
        else:
            st["interval"] = max(1, round(st["interval"] * st["ef"]))
    st["ef"] = max(1.3, st["ef"] + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    st["due"] = now + timedelta(days=st["interval"])
    return st


def slug(topic: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_") or "general"


def shuffled_options(question: dict, user_id: str, salt: int) -> Tuple[List[str], List[int]]:
    """Deterministic per-(user, question, attempt-count) shuffle. perm[i] = original index of displayed option i."""
    rng = random.Random(f"{user_id}:{question['_id']}:{salt}")
    perm = list(range(len(question["options"])))
    rng.shuffle(perm)
    return [question["options"][i] for i in perm], perm


def choose_topic(topics: List[str], learner: dict, due_by_topic: Dict[str, int], counts: Dict[str, int]) -> str:
    """Weakest + least-explored topic first."""
    best, best_score = topics[0], -1e9
    for t in topics:
        st = learner.get("topics", {}).get(slug(t), {})
        theta, n = st.get("theta", 0.0), st.get("n", 0)
        weakness = 1.0 - sigmoid(theta)
        explore = 0.6 / (1 + n)
        review = 0.1 * due_by_topic.get(t, 0)
        pool_ok = 0.0 if counts.get(t, 0) >= 3 else -0.2   # avoid topics with a tiny pool
        score = weakness + explore + review + pool_ok
        if score > best_score:
            best, best_score = t, score
    return best


def select_question(cands: List[dict], theta: float, recent: List[str], reviews: Dict[str, dict],
                    seen: Dict[str, int], now: datetime, rng: Optional[random.Random] = None) -> Tuple[dict, dict]:
    rng = rng or random
    pool = [q for q in cands if str(q["_id"]) not in recent[-RECENT_WINDOW:]] or cands
    scored = []
    for q in pool:
        qid = str(q["_id"])
        b = q.get("irt_b", DIFF_PRIOR.get(q.get("difficulty", "medium"), 0.0))
        p = p_correct(theta, b)
        score = -abs(p - TARGET_P)
        due = qid in reviews and reviews[qid].get("due") and reviews[qid]["due"] <= now
        if due:
            score += 0.5
        if qid not in seen:
            score += 0.08
        if q.get("attempts", 0) < 5:
            score += 0.03
        scored.append((score, q, p, bool(due)))
    scored.sort(key=lambda t: t[0], reverse=True)
    top = scored[:3]
    weights = [0.6, 0.25, 0.15][: len(top)]
    score, q, p, due = rng.choices(top, weights=weights, k=1)[0]
    return q, {"expected_p": round(p, 2), "mode": "review" if due else "practice"}


# ═════════════════════════════════════════════════════════════════════════════
# DB helpers
# ═════════════════════════════════════════════════════════════════════════════
async def seed_question_bank(db) -> int:
    """Insert the bundled question bank the first time the server runs."""
    if await db.quiz_questions.count_documents({"source": "seed"}) > 0:
        return 0   # already seeded once – never re-add questions an admin deleted
    path = Path(__file__).resolve().parent / "seed_questions.json"
    if not path.exists():
        return 0
    rows = json.loads(path.read_text(encoding="utf-8"))
    now = datetime.utcnow()
    norm = lambda t: re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", t.lower())).strip()
    existing = {norm(d["question"]) for d in await db.quiz_questions.find({}, {"question": 1}).to_list(length=20000)}
    rows = [r for r in rows if norm(r["question"]) not in existing]
    docs = [{
        "question": r["question"], "options": r["options"], "correct": r["correct"],
        "category": r["category"], "difficulty": r.get("difficulty", "medium"),
        "explanation": r.get("explanation", ""), "status": "approved", "source": "seed",
        "irt_b": DIFF_PRIOR.get(r.get("difficulty", "medium"), 0.0), "attempts": 0, "correct_count": 0,
        "created_at": now, "created_by": "seed",
    } for r in rows]
    if docs:
        await db.quiz_questions.insert_many(docs)
    return len(docs)


async def ensure_indexes(db) -> None:
    try:
        await db.learner_models.create_index("user_id", unique=True)
        await db.adaptive_attempts.create_index([("user_id", 1), ("ts", -1)])
        await db.adaptive_attempts.create_index("question_id")
        await db.quiz_questions.create_index([("status", 1), ("category", 1)])
        await db.audit_logs.create_index([("ts", -1)])
        await db.chat_logs.create_index([("ts", -1)])
    except Exception as exc:  # indexes are an optimisation, never fatal
        print(f"Warning: could not create adaptive indexes: {exc}")


async def _learner(db, user_id: str) -> dict:
    doc = await db.learner_models.find_one({"user_id": user_id})
    if not doc:
        doc = {"user_id": user_id, "topics": {}, "reviews": {}, "recent": [], "seen": {}, "created_at": datetime.utcnow()}
    doc.setdefault("topics", {}); doc.setdefault("reviews", {}); doc.setdefault("recent", []); doc.setdefault("seen", {})
    return doc


async def _save_learner(db, doc: dict) -> None:
    doc["updated_at"] = datetime.utcnow()
    doc["recent"] = doc["recent"][-30:]
    if len(doc["seen"]) > SEEN_LIMIT:
        for k in list(doc["seen"])[: len(doc["seen"]) - SEEN_LIMIT]:
            doc["seen"].pop(k, None)
    payload = {k: v for k, v in doc.items() if k != "_id"}
    await db.learner_models.update_one({"user_id": doc["user_id"]}, {"$set": payload}, upsert=True)


# ═════════════════════════════════════════════════════════════════════════════
# API
# ═════════════════════════════════════════════════════════════════════════════
class NextRequest(BaseModel):
    topic: Optional[str] = None


class AnswerRequest(BaseModel):
    question_id: str
    selected: int
    time_ms: Optional[int] = None


@adaptive_router.get("/topics")
async def list_topics(user=Depends(get_current_user), db=Depends(get_database)):
    pipeline_topics = await db.quiz_questions.distinct("category", APPROVED)
    out = []
    for t in sorted(pipeline_topics):
        n = await db.quiz_questions.count_documents({"$and": [APPROVED, {"category": t}]})
        out.append({"topic": t, "questions": n})
    return out


@adaptive_router.post("/next")
async def next_question(body: NextRequest, user=Depends(get_current_user), db=Depends(get_database)):
    uid = user["id"]
    now = datetime.utcnow()
    learner = await _learner(db, uid)

    topics = await db.quiz_questions.distinct("category", APPROVED)
    if not topics:
        raise HTTPException(status_code=404, detail="No approved questions available yet.")
    counts = {t: await db.quiz_questions.count_documents({"$and": [APPROVED, {"category": t}]}) for t in topics}

    due_by_topic: Dict[str, int] = {}
    if learner["reviews"]:
        for qid, st in learner["reviews"].items():
            if st.get("due") and st["due"] <= now:
                try:
                    q = await db.quiz_questions.find_one({"_id": ObjectId(qid)}, {"category": 1})
                except Exception:
                    q = None
                if q:
                    due_by_topic[q["category"]] = due_by_topic.get(q["category"], 0) + 1

    if body.topic and body.topic in topics:
        topic, auto = body.topic, False
    else:
        topic, auto = choose_topic(topics, learner, due_by_topic, counts), True

    cands = await db.quiz_questions.find({"$and": [APPROVED, {"category": topic}]}).to_list(length=1000)
    theta = learner["topics"].get(slug(topic), {}).get("theta", 0.0)
    q, info = select_question(cands, theta, learner["recent"], learner["reviews"], learner["seen"], now)

    qid = str(q["_id"])
    options, _perm = shuffled_options(q, uid, learner["seen"].get(qid, 0))
    st = learner["topics"].get(slug(topic), {})
    return {
        "question": {"id": qid, "question": q["question"], "options": options, "topic": topic,
                     "difficulty": q.get("difficulty", "medium")},
        "mode": info["mode"], "expected_p": info["expected_p"], "auto_topic": auto,
        "topic_mastery": mastery_pct(theta), "topic_level": level_label(theta), "topic_attempts": st.get("n", 0),
        "reviews_due": sum(1 for s in learner["reviews"].values() if s.get("due") and s["due"] <= now),
    }


@adaptive_router.post("/answer")
async def submit_answer(body: AnswerRequest, user=Depends(get_current_user), db=Depends(get_database)):
    uid = user["id"]
    now = datetime.utcnow()
    try:
        oid = ObjectId(body.question_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid question id.")
    q = await db.quiz_questions.find_one({"_id": oid})
    if not q:
        raise HTTPException(status_code=404, detail="Question not found.")

    learner = await _learner(db, uid)
    qid = str(oid)
    _opts, perm = shuffled_options(q, uid, learner["seen"].get(qid, 0))
    if not (0 <= body.selected < len(perm)):
        raise HTTPException(status_code=400, detail="Invalid option index.")
    correct = perm[body.selected] == q["correct"]
    correct_display = perm.index(q["correct"])

    topic = q.get("category", "General")
    key = slug(topic)
    st = learner["topics"].get(key, {"theta": 0.0, "n": 0, "correct": 0, "name": topic})
    b = q.get("irt_b", DIFF_PRIOR.get(q.get("difficulty", "medium"), 0.0))
    theta_new, b_new, p_exp = update_ratings(st["theta"], b, st["n"], q.get("attempts", 0), correct)

    before = st["theta"]
    st.update({"theta": theta_new, "n": st["n"] + 1, "correct": st["correct"] + (1 if correct else 0), "name": topic})
    learner["topics"][key] = st
    learner["recent"].append(qid)
    learner["seen"][qid] = learner["seen"].get(qid, 0) + 1

    # Spaced repetition: wrong answers are queued; correct answers to queued items advance the schedule
    review_msg = None
    fast = bool(body.time_ms and body.time_ms < 8000)
    if not correct:
        learner["reviews"][qid] = sm2_update(learner["reviews"].get(qid), False, False, now)
        review_msg = "Scheduled for review tomorrow."
    elif qid in learner["reviews"]:
        new = sm2_update(learner["reviews"][qid], True, fast, now)
        if new["interval"] >= 21:
            learner["reviews"].pop(qid, None)
            review_msg = "Mastered – removed from your review queue."
        else:
            learner["reviews"][qid] = new
            review_msg = f"Next review in {new['interval']} day(s)."
    await _save_learner(db, learner)

    await db.quiz_questions.update_one(
        {"_id": oid},
        {"$set": {"irt_b": b_new}, "$inc": {"attempts": 1, "correct_count": 1 if correct else 0}},
    )
    await db.adaptive_attempts.insert_one({
        "user_id": uid, "question_id": qid, "topic": topic, "correct": correct,
        "theta_before": round(before, 4), "theta_after": round(theta_new, 4), "p_expected": round(p_exp, 4),
        "b_before": round(b, 4), "time_ms": body.time_ms, "ts": now,
    })
    return {
        "correct": correct, "correct_index": correct_display, "explanation": q.get("explanation", ""),
        "topic": topic, "mastery": mastery_pct(theta_new), "level": level_label(theta_new),
        "ability_delta": round(theta_new - before, 3), "p_expected": round(p_exp, 2),
        "review": review_msg,
    }


@adaptive_router.get("/profile")
async def my_profile(user=Depends(get_current_user), db=Depends(get_database)):
    uid = user["id"]
    now = datetime.utcnow()
    learner = await _learner(db, uid)
    topics_all = await db.quiz_questions.distinct("category", APPROVED)
    rows = []
    for t in sorted(set(topics_all) | {v.get("name", k) for k, v in learner["topics"].items()}):
        st = learner["topics"].get(slug(t), {})
        n = st.get("n", 0)
        theta = st.get("theta", 0.0)
        rows.append({
            "topic": t, "mastery": mastery_pct(theta), "level": level_label(theta) if n else "Not started",
            "attempts": n, "accuracy": round(100 * st.get("correct", 0) / n) if n else None,
            "theta": round(theta, 2),
        })
    attempts = await db.adaptive_attempts.find({"user_id": uid}).sort("ts", -1).to_list(length=200)
    total = len(attempts)
    acc = round(100 * sum(1 for a in attempts if a["correct"]) / total) if total else None
    due = sum(1 for s in learner["reviews"].values() if s.get("due") and s["due"] <= now)
    history = [{"ts": a["ts"], "topic": a["topic"], "correct": a["correct"], "theta": a["theta_after"]}
               for a in reversed(attempts[:30])]
    return {"topics": rows, "attempts": total, "accuracy": acc, "reviews_due": due,
            "reviews_total": len(learner["reviews"]), "history": history}
