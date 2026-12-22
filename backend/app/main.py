# ─── Standard Library ───────────────────────────────────────────────────────
import os
import json
import re
import traceback
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import List
from fastapi.concurrency import run_in_threadpool
from app import abstractive
import asyncio
import hashlib
import time

# ─── Third-Party ─────────────────────────────────────────────────────────────
import fitz
from groq import Groq
from bson import ObjectId
from pydantic import BaseModel

# ─── FastAPI ─────────────────────────────────────────────────────────────────
from fastapi import (
    FastAPI, HTTPException, Depends, Request,
    File, UploadFile, Form
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from motor.motor_asyncio import AsyncIOMotorDatabase

# ─── Local App Modules ───────────────────────────────────────────────────────
from app import nlp, rag
from app.config import settings
from app.db import connect_to_mongo, close_mongo_connection, get_database
from app.models import (
    UserCreate, Token, UserPublic,
    LogActivityRequest, UserActivity, UserActivityItem
)
from app.crud import get_user_by_email, create_user
from app.auth import authenticate_user, create_access_token, get_current_user


# ─── Groq AI Setup ──────────────────────────────────────────────────────────
api_key = settings.groq_api_key or os.getenv("GROQ_API_KEY")
GROQ_MODEL = "openai/gpt-oss-20b"

if not api_key:
    raise RuntimeError(
        "GROQ_API_KEY is not set. Add it to your .env file."
    )

groq_client = Groq(api_key=api_key)


# ─── Pydantic Schemas ────────────────────────────────────────────────────────
class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[ChatMessage]


# ─── Helper: Safe Groq Call ──────────────────────────────────────────────────
def safe_groq_call(prompt: str) -> str:
    try:
        response = groq_client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=2048,
        )
        return response.choices[0].message.content

    except Exception as e:
        error_str = str(e).lower()

        if "quota" in error_str or "429" in error_str or "rate_limit" in error_str:
            raise HTTPException(
                status_code=429,
                detail="AI quota exceeded. Please wait a moment and try again."
            )

        raise HTTPException(
            status_code=500,
            detail=f"AI generation error: {str(e)}"
        )


# ─── Constitutional PDF Loader ───────────────────────────────────────────────
PDF_FOLDER = os.path.join(os.path.dirname(__file__), "pdf")   # was ".../app/app/pdf" (never existed)


def load_pdf_text(filename: str, max_chars: int = 8000) -> str:
    filepath = os.path.join(PDF_FOLDER, filename)

    if not os.path.exists(filepath):
        return ""

    doc = fitz.open(filepath)

    try:
        full_text = ""
        for page in doc:
            full_text += page.get_text("text") + " "

        return " ".join(full_text.split())[:max_chars]
    finally:
        doc.close()


def search_pdfs_for_context(query: str, max_chars_per_pdf: int = 3000) -> str:
    pdf_files = {
        "the_constitution_of_india.pdf": "Constitution of India",
        "Fundamental_rights.pdf": "Fundamental Rights",
        "DirectivePrinciples.pdf": "Directive Principles of State Policy",
        "the_nagaland_state_council_of_high.pdf": "Nagaland State Council",
    }

    query_lower = query.lower()
    context_parts = []
    priority_pdfs = []

    if any(kw in query_lower for kw in [
        "fundamental right", "article 14", "article 19",
        "article 21", "equality", "freedom", "right to"
    ]):
        priority_pdfs.append("Fundamental_rights.pdf")

    if any(kw in query_lower for kw in [
        "directive", "dpsp", "state policy",
        "article 36", "article 37", "article 38", "article 39"
    ]):
        priority_pdfs.append("DirectivePrinciples.pdf")

    if any(kw in query_lower for kw in [
        "nagaland", "state council", "tribal"
    ]):
        priority_pdfs.append("the_nagaland_state_council_of_high.pdf")

    if not priority_pdfs or any(kw in query_lower for kw in [
        "constitution", "article", "amendment",
        "parliament", "president", "preamble"
    ]):
        priority_pdfs.insert(0, "the_constitution_of_india.pdf")

    if not priority_pdfs:
        priority_pdfs = list(pdf_files.keys())

    for pdf_file in priority_pdfs[:2]:
        label = pdf_files.get(pdf_file, pdf_file)
        text = load_pdf_text(pdf_file, max_chars=max_chars_per_pdf)

        if text:
            context_parts.append(f"[Source: {label}]\n{text}")

    return "\n\n---\n\n".join(context_parts)

async def _warm_up_summarizer():
    try:
        await run_in_threadpool(abstractive.preload)
        print("Summarisation model ready.")
    except Exception as e:
        print(f"Summarisation model could not be loaded: {e}")


# ─── MongoDB Lifecycle ───────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await connect_to_mongo()
        print("Application started with MongoDB connected.")
        from app.admin import ensure_default_admin
        from app.adaptive import seed_question_bank, ensure_indexes
        db = await get_database()
        print(f"Default admin: {await ensure_default_admin(db)}")
        await ensure_indexes(db)
        seeded = await seed_question_bank(db)
        if seeded:
            print(f"Seeded {seeded} quiz questions into the question bank.")
    except Exception as e:
        print(f"MongoDB startup error: {e}")
        raise
    asyncio.create_task(_warm_up_summarizer())
    asyncio.create_task(run_in_threadpool(rag.build_index))   # build/load the RAG index in the background
    yield
    await close_mongo_connection()
    print("Application shutdown completed.")


# ─── App Initialization ───────────────────────────────────────────────────────
app = FastAPI(
    title="Constitution Learning Platform API",
    lifespan=lifespan
)

from app.admin import admin_router, public_router
from app.admin_ext import ext_router, announcements_public
from app.adaptive import adaptive_router
app.include_router(admin_router)
app.include_router(ext_router)
app.include_router(public_router)
app.include_router(announcements_public)
app.include_router(adaptive_router)


# ─── CORS ────────────────────────────────────────────────────────────────────
# Add your deployed frontend URL here when you host the project.
origins = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:5000",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "http://127.0.0.1:5000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["*"],
    max_age=600,
)


# ─── Health / Root ───────────────────────────────────────────────────────────
@app.get("/")
async def read_root():
    return {
        "message": "Welcome to the Constitution Learning Platform API"
    }


# ─── Authentication ──────────────────────────────────────────────────────────
@app.post("/register", response_model=UserPublic)
async def register(user: UserCreate):
    existing = await get_user_by_email(user.email)

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    created = await create_user(user)
    return UserPublic(**created)


@app.post("/token", response_model=Token)
async def login_for_access_token(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    user = await authenticate_user(
        form_data.username,
        form_data.password
    )

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password"
        )
    if user.get("blocked"):
        raise HTTPException(
            status_code=403,
            detail="This account has been suspended. Please contact the administrator."
        )

    access_token = create_access_token({"sub": user["email"]})

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    current_time = datetime.utcnow()

    activity_item = UserActivityItem(
        action="user_login",
        details={
            "email": user["email"],
            "login_time": current_time.isoformat()
        },
        ip_address=client_ip,
        user_agent=user_agent,
        login_method="password"
    )

    await db.user_activity.update_one(
        {"user_id": user["id"]},
        {
            "$push": {"activities": activity_item.dict()},
            "$set": {"last_activity_date": current_time}
        },
        upsert=True
    )

    await db.users.update_one(
        {"_id": ObjectId(user["id"])},
        {"$set": {"last_active_date": current_time}}
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@app.get("/users/me", response_model=UserPublic)
async def read_users_me(current_user=Depends(get_current_user)):
    return UserPublic(**current_user)


# ─── Activity & Statistics ───────────────────────────────────────────────────
@app.post("/log-activity")
async def log_activity(
    request: LogActivityRequest,
    current_user=Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """Record learning activity without points, rewards, or XP."""

    try:
        activity_item = UserActivityItem(
            action=request.action,
            details=request.details,
            ip_address=request.ip_address,
            user_agent=request.user_agent,
            login_method=request.login_method,
            session_id=request.session_id
        )

        current_time = datetime.utcnow()

        await db.user_activity.update_one(
            {"user_id": current_user["id"]},
            {
                "$push": {"activities": activity_item.dict()},
                "$set": {"last_activity_date": current_time}
            },
            upsert=True
        )

        await db.users.update_one(
            {"_id": ObjectId(current_user["id"])},
            {"$set": {"last_active_date": current_time}}
        )

        return {"message": "Activity logged"}

    except Exception as e:
        print(f"Error in log_activity: {e}")
        print(traceback.format_exc())

        raise HTTPException(
            status_code=500,
            detail="Could not record activity"
        )


@app.get("/user-stats")
async def get_user_stats(
    current_user=Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database)
):
    """Return learning analytics only; no XP or user levels."""

    user = await db.users.find_one(
        {"_id": ObjectId(current_user["id"])}
    )

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    user_activity_doc = await db.user_activity.find_one(
        {"user_id": current_user["id"]}
    )

    activities = (user_activity_doc or {}).get("activities", [])

    recent_activities = sorted(
        activities,
        key=lambda item: item.get("timestamp") or datetime.min,
        reverse=True
    )[:20]

    streak_count = 0
    check_date = datetime.utcnow().date()

    while True:
        start_of_day = datetime.combine(
            check_date, datetime.min.time()
        )
        end_of_day = datetime.combine(
            check_date, datetime.max.time()
        )

        has_activity = any(
            isinstance(item.get("timestamp"), datetime)
            and start_of_day <= item["timestamp"] <= end_of_day
            for item in activities
        )

        if not has_activity:
            break

        streak_count += 1
        check_date -= timedelta(days=1)

    performance_analysis = analyze_user_performance(
        recent_activities
    )

    recommendations = generate_personalized_recommendations(
        user,
        recent_activities,
        performance_analysis
    )

    return {
        "recent_activities": recent_activities,
        "streak_count": streak_count,
        "suggested_difficulty": performance_analysis["suggested_difficulty"],
        "performance_analysis": performance_analysis,
        "personalized_recommendations": recommendations
    }


# ─── Performance Analysis ────────────────────────────────────────────────────
def analyze_user_performance(activities):

    if not activities:
        return {
            "suggested_difficulty": "easy",
            "accuracy_rate": 0,
            "activity_frequency": "low",
            "strengths": [],
            "weaknesses": ["No recent activity"],
            "engagement_level": "low"
        }

    correct_answers = sum(
        1 for act in activities
        if act.get("action") == "quiz_correct"
    )

    total_answers = sum(
        1 for act in activities
        if act.get("action") in ["quiz_correct", "quiz_attempted"]
    )

    accuracy_rate = (
        correct_answers / total_answers * 100
        if total_answers > 0 else 0
    )

    quiz_activities = total_answers

    lesson_activities = sum(
        1 for act in activities
        if act.get("action") in [
            "completed_lesson",
            "completed_module"
        ]
    )

    recent_days = 7

    activity_frequency = (
        "high" if len(activities) >= recent_days
        else "medium" if len(activities) >= recent_days // 2
        else "low"
    )

    engagement_score = len(activities) + lesson_activities * 3

    engagement_level = (
        "high" if engagement_score >= 15
        else "medium" if engagement_score >= 8
        else "low"
    )

    strengths = []
    weaknesses = []

    if accuracy_rate >= 80:
        strengths.append("Strong quiz performance")
    elif accuracy_rate < 50:
        weaknesses.append("Needs improvement in quiz accuracy")

    if lesson_activities >= 2:
        strengths.append("Good progress in learning modules")
    elif lesson_activities == 0:
        weaknesses.append("Hasn't completed learning modules")

    if accuracy_rate >= 80 and engagement_level == "high":
        suggested_difficulty = "hard"
    elif accuracy_rate >= 60 or engagement_level == "medium":
        suggested_difficulty = "medium"
    else:
        suggested_difficulty = "easy"

    return {
        "suggested_difficulty": suggested_difficulty,
        "accuracy_rate": round(accuracy_rate, 1),
        "activity_frequency": activity_frequency,
        "engagement_level": engagement_level,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "activity_breakdown": {
            "quiz_questions": quiz_activities,
            "lessons_completed": lesson_activities
        }
    }


# ─── Personalized Recommendations ────────────────────────────────────────────
def generate_personalized_recommendations(
    user,
    activities,
    performance_analysis
):
    recommendations = []

    if performance_analysis["accuracy_rate"] < 60:
        recommendations.append({
            "type": "improvement",
            "title": "Focus on Quiz Accuracy",
            "description": "Your quiz accuracy is below 60%. Try reviewing the learning modules before taking quizzes.",
            "action": "complete_learning_module",
            "priority": "high"
        })

    if performance_analysis["engagement_level"] == "low":
        recommendations.append({
            "type": "engagement",
            "title": "Increase Daily Activity",
            "description": "Try to study regularly and build a consistent learning habit.",
            "action": "daily_login",
            "priority": "medium"
        })

    if performance_analysis["activity_frequency"] == "low":
        recommendations.append({
            "type": "motivation",
            "title": "Build Learning Habits",
            "description": "Set aside 10-15 minutes daily to strengthen your understanding.",
            "action": "increase_frequency",
            "priority": "medium"
        })

    accuracy = performance_analysis["accuracy_rate"]

    if accuracy >= 80:
        recommendations.append({
            "type": "progression",
            "title": "Explore Advanced Topics",
            "description": "Your quiz accuracy is strong. Try a more challenging module or quiz.",
            "action": "advanced_learning",
            "priority": "medium"
        })
    else:
        recommendations.append({
            "type": "progression",
            "title": "Strengthen Your Foundation",
            "description": "Review fundamental concepts and practise with another quiz.",
            "action": "review_basics",
            "priority": "high"
        })

    priority_order = {
        "high": 0,
        "medium": 1,
        "low": 2
    }

    recommendations.sort(
        key=lambda x: priority_order.get(x["priority"], 3)
    )

    return recommendations[:5]


# ─── PDF Summary ─────────────────────────────────────────────────────────────

# ─── PDF Abstractive Summary using Hugging Face ──────────────────
@app.post("/ai/pdf-summary")
async def pdf_summary(
    file: UploadFile = File(...),
    word_limit: int = Form(300),
    mode: str = Form("abstractive"),
):
    word_limit = max(100, min(word_limit, 800))

    try:
        with fitz.open(stream=await file.read(), filetype="pdf") as doc:
            text = "\n".join(page.get_text("text") for page in doc)
    except Exception:
        raise HTTPException(status_code=400, detail="Could not open this file as a PDF.")

    if not nlp.sentences(text):
        raise HTTPException(status_code=400, detail="No readable text found in this PDF.")

    fallback_reason = None

    if mode == "abstractive":
        try:
            summary = await run_in_threadpool(
                abstractive.summarize_abstractive, text, word_limit, file.filename
            )
            return {"filename": file.filename, "summary": summary, "mode": "abstractive"}
        except Exception as e:
            fallback_reason = str(e)
            print(f"Abstractive summary failed, using extractive: {e}")

    picked = nlp.summarize(text, max(4, word_limit // 35))
    sents = nlp.sentences(text)
    terms = [
        {"term": k.title(),
         "definition": next((s for s in sents if k in nlp.words(s)), "")}
        for k in nlp.keywords(text, 5)
    ]

    return {
        "filename": file.filename,
        "mode": "extractive",
        "fallback_reason": fallback_reason,   # tells you why abstractive didn't run
        "summary": {
            "title": file.filename,
            "overview": " ".join(picked[:2]),
            "key_points": picked[2:-1],
            "important_terms": terms,
            "conclusion": picked[-1] if picked else "",
        },
    }
# ─── PDF Mindmap ─────────────────────────────────────────────────────────────
@app.post("/ai/pdf-mindmap")
async def pdf_mindmap(file: UploadFile = File(...)):

    contents = await file.read()

    with fitz.open(
        stream=contents,
        filetype="pdf"
    ) as doc:
        full_text = ""

        for page in doc:
            full_text += page.get_text("text") + " "

    full_text = " ".join(full_text.split())[:4000]

    prompt = f"""
You are a mindmap generator. Given the following text from a legal/educational PDF,
create a hierarchical mindmap as a JSON object.

STRICT FORMAT - return ONLY valid JSON, no markdown, no explanation:
{{
  "id": "root",
  "topic": "Main Topic Title",
  "children": [
    {{
      "id": "node0",
      "topic": "Key Concept 1",
      "children": [
        {{"id": "node0_0", "topic": "Sub point", "children": []}},
        {{"id": "node0_1", "topic": "Sub point", "children": []}}
      ]
    }}
  ]
}}

Rules:
- Maximum 6 main children
- Maximum 3 sub-children per node
- Keep topics short (under 60 characters)
- Extract the most important concepts
- Return ONLY the JSON object, nothing else

Text to analyze:
{full_text}
"""

    raw = safe_groq_call(prompt)
    raw = re.sub(r"```json|```", "", raw.strip()).strip()

    try:
        mindmap_data = json.loads(raw)

    except json.JSONDecodeError:
        sentences = [
            s.strip()
            for s in full_text.split(".")
            if len(s.strip()) > 20
        ][:8]

        mindmap_data = {
            "id": "root",
            "topic": file.filename.replace(".pdf", "").replace("_", " ").title(),
            "children": [
                {
                    "id": f"node{i}",
                    "topic": s[:60],
                    "children": []
                }
                for i, s in enumerate(sentences)
            ]
        }

    return {
        "mindmap": mindmap_data,
        "filename": file.filename
    }


# ─── PDF Quiz ────────────────────────────────────────────────────────────────
class QuizAttempt(BaseModel):
    quiz_id: str
    answers: List[int]
    score: int
    total: int


async def get_optional_user(request: Request):
    """Return the logged-in user if a valid token is sent, otherwise None."""
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    try:
        return await get_current_user(auth.split(" ", 1)[1])
    except Exception:
        return None


@app.post("/ai/pdf-quiz")
async def pdf_quiz(
    file: UploadFile = File(...),
    user=Depends(get_optional_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    contents = await file.read()
    file_hash = hashlib.sha256(contents).hexdigest()

    with fitz.open(stream=contents, filetype="pdf") as doc:
        full_text = ""
        for page in doc:
            full_text += page.get_text("text") + " "

    full_text = " ".join(full_text.split())[:4000]

    prompt = f"""
You are a quiz generator for law/civics students. Generate exactly 5 multiple choice questions
based on the following text.

STRICT FORMAT - return ONLY valid JSON array, no markdown, no explanation:
[
  {{
    "question": "Question text here?",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct": 0,
    "explanation": "Brief explanation of why this is correct."
  }}
]

Rules:
- correct is the INDEX (0-3) of the correct option
- Make questions clear and educational
- Cover different parts of the text
- Difficulty: medium
- Return ONLY the JSON array, nothing else

Text to analyze:
{full_text}
"""

    raw = safe_groq_call(prompt)
    raw = re.sub(r"```json|```", "", raw.strip()).strip()

    generated_ok = True
    try:
        questions = json.loads(raw)
        if (
            not isinstance(questions, list)
            or not questions
            or not all(
                isinstance(q, dict)
                and "question" in q
                and isinstance(q.get("options"), list)
                and isinstance(q.get("correct"), int)
                for q in questions
            )
        ):
            raise ValueError("Invalid quiz shape")
    except (json.JSONDecodeError, ValueError):
        generated_ok = False
        questions = [
            {
                "question": "What is the main subject of this document?",
                "options": [
                    "Constitutional Law",
                    "Criminal Law",
                    "Civil Law",
                    "Tax Law"
                ],
                "correct": 0,
                "explanation": "Based on the document content."
            }
        ]

    # Save only real, AI-generated quizzes (not the generic fallback)
    quiz_id = None
    if generated_ok:
        try:
            result = await db.pdf_quizzes.insert_one({
                "user_id": user["id"] if user else None,
                "filename": file.filename,
                "file_hash": file_hash,
                "questions": questions,
                "created_at": datetime.utcnow(),
            })
            quiz_id = str(result.inserted_id)
        except Exception as e:
            print(f"Could not save quiz: {e}")

    return {
        "quiz_id": quiz_id,
        "questions": questions,
        "filename": file.filename
    }


@app.post("/ai/pdf-quiz/attempt")
async def save_quiz_attempt(
    attempt: QuizAttempt,
    user=Depends(get_optional_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    await db.pdf_quiz_attempts.insert_one({
        "user_id": user["id"] if user else None,
        "quiz_id": attempt.quiz_id,
        "answers": attempt.answers,
        "score": attempt.score,
        "total": attempt.total,
        "created_at": datetime.utcnow(),
    })
    return {"message": "Attempt saved"}


@app.get("/ai/pdf-quizzes")
async def my_pdf_quizzes(
    current_user=Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
):
    docs = await db.pdf_quizzes.find(
        {"user_id": current_user["id"]}
    ).sort("created_at", -1).to_list(20)

    return [
        {
            "quiz_id": str(d["_id"]),
            "filename": d["filename"],
            "question_count": len(d["questions"]),
            "created_at": d["created_at"],
        }
        for d in docs
    ]


# ─── PDF Flashcards ──────────────────────────────────────────────────────────
@app.post("/ai/pdf-flashcards")
async def pdf_flashcards(file: UploadFile = File(...)):

    contents = await file.read()

    with fitz.open(
        stream=contents,
        filetype="pdf"
    ) as doc:
        full_text = ""

        for page in doc:
            full_text += page.get_text("text") + " "

    full_text = " ".join(full_text.split())[:4000]

    prompt = f"""
You are a flashcard generator for law/civics students. Generate exactly 10 flashcards
based on the following legal/constitutional text.

STRICT FORMAT - return ONLY valid JSON array, no markdown, no explanation:
[
  {{
    "term": "Short term or concept (under 6 words)",
    "definition": "Clear, simple explanation in 1-2 sentences that a student can understand."
  }}
]

Rules:
- Pick the 10 most important legal terms, articles, or concepts from the text
- Keep "term" short and memorable
- Keep "definition" simple and educational
- Cover a variety of topics from the text
- Return ONLY the JSON array, nothing else

Text to analyze:
{full_text}
"""

    raw = safe_groq_call(prompt)
    raw = re.sub(r"```json|```", "", raw.strip()).strip()

    try:
        flashcards = json.loads(raw)

    except json.JSONDecodeError:
        flashcards = [
            {
                "term": "Constitution",
                "definition": "The supreme law of India that defines the framework of the government and fundamental rights of citizens."
            },
            {
                "term": "Fundamental Rights",
                "definition": "Basic rights guaranteed under Part III (Articles 12-35) of the Constitution."
            }
        ]

    return {
        "flashcards": flashcards,
        "filename": file.filename
    }


# ─── Constitution Chat ────────────────────────────────────────────────────────
CONSTITUTION_SYSTEM_PROMPT = """You are Samvidhan Mitra, an expert Constitutional Learning Assistant
for the "Game of Law" educational platform. You teach students about the Indian Constitution.

Your knowledge covers:
- All Articles of the Indian Constitution (1-395+)
- All 12 Schedules of the Constitution
- Fundamental Rights (Part III, Articles 12-35)
- Directive Principles of State Policy (Part IV, Articles 36-51)
- Fundamental Duties (Article 51A)
- Constitutional Amendments (1st to 106th)
- Preamble and its significance
- Nagaland special provisions and state-specific constitutional matters
- Landmark Supreme Court cases on constitutional law

Your teaching style:
- Explain like a friendly professor to college students
- Always cite the exact Article number or Schedule when relevant
- Break down complex constitutional concepts into simple language
- Use examples from everyday life
- Explain reasonable restrictions when discussing rights
- Use bold for Article numbers and key constitutional terms
- Explain scope, exceptions, and relevant cases
- Keep answers educational and structured

Important: Base your answers on the constitutional documents provided in context.
Always end complex answers with: "📖 Source: Constitution of India"
"""


RAG_INSTRUCTIONS = """

HOW TO ANSWER (retrieval-augmented):
- You are given numbered SOURCE EXCERPTS retrieved from the constitutional documents.
- Ground every factual claim in those excerpts and cite them inline like [1] or [2][3].
- Quote Article numbers exactly as they appear in the excerpts.
- If the excerpts do not contain the answer, say "This is not covered in the uploaded documents" and then
  answer briefly from general knowledge, clearly marked as such. Never invent Article numbers.
- Do not add a separate "Source:" footer; the app shows the source list to the student."""


@app.post("/ai/constitution-chat")
async def constitution_chat(data: ChatRequest, db: AsyncIOMotorDatabase = Depends(get_database)):
    started = time.time()
    try:
        # Only user/assistant turns are accepted from the browser (blocks injected "system" messages)
        history = [{"role": m.role, "content": m.content[:2000]} for m in data.messages
                   if m.role in ("user", "assistant")][-12:]
        query = rag.conversation_query(history)

        results = await run_in_threadpool(rag.retrieve, query, 4)
        top = results[0] if results else None
        low_conf = top is None or (top["coverage"] < 0.34 and not top["article_match"])

        system_prompt = CONSTITUTION_SYSTEM_PROMPT.replace(
            'Always end complex answers with: "📖 Source: Constitution of India"', ""
        ) + RAG_INSTRUCTIONS
        if results:
            system_prompt += (
                "\n\n--- SOURCE EXCERPTS ---\n" + rag.build_context(results, max_chars=6500) + "\n--- END EXCERPTS ---"
            )
        else:
            system_prompt += "\n\n(No relevant excerpts were retrieved for this question.)"

        def _call():
            return groq_client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "system", "content": system_prompt}, *history],
                temperature=0.3,
                max_tokens=1024,
            )

        response = await run_in_threadpool(_call)
        reply = response.choices[0].message.content
        latency_ms = round((time.time() - started) * 1000)
        sources = [rag.public_source(r, n) for n, r in enumerate(results, 1)]

        try:
            await db.chat_logs.insert_one({
                "ts": datetime.utcnow(),
                "question": (query or "")[:300],
                "n_sources": len(results),
                "top_doc": top["doc_label"] if top else "",
                "top_article": top["article"] if top else "",
                "coverage": top["coverage"] if top else 0.0,
                "low_confidence": low_conf,
                "latency_ms": latency_ms,
            })
        except Exception as log_err:   # logging must never break the chat
            print(f"chat_logs write failed: {log_err}")

        return {
            "reply": reply,
            "sources": sources,
            "grounded": not low_conf,
            "retrieval": {"method": top["method"] if top else "none", "latency_ms": latency_ms},
        }

    except Exception as e:
        error_str = str(e).lower()

        if "quota" in error_str or "429" in error_str or "rate_limit" in error_str:
            raise HTTPException(
                status_code=429,
                detail="AI quota exceeded. Please wait a moment and try again."
            )

        raise HTTPException(
            status_code=500,
            detail=f"Constitution chat error: {str(e)}"
        )


# ─── Quiz Level Prompts ──────────────────────────────────────────────────────
QUIZ_LEVEL_PROMPTS = {
    "beginner": """You are a constitutional law quiz master. Generate 5 beginner-level multiple choice questions about the Indian Constitution.
Focus on: basic articles (like Article 14, 19, 21, 32), Preamble, Fundamental Rights names, simple facts about Parliament structure.
Questions should be factual and straightforward with one clearly correct answer.""",

    "intermediate": """You are a constitutional law quiz master. Generate 5 intermediate-level multiple choice questions about the Indian Constitution.
Focus on: landmark constitutional amendments (42nd, 44th, 73rd, 86th), landmark Supreme Court cases (Kesavananda Bharati, Maneka Gandhi, Golaknath), DPSPs, emergency provisions, and inter-article relationships.
Questions should require some reasoning beyond simple recall.""",

    "pro": """You are a constitutional law quiz master. Generate 5 pro-level multiple choice questions about the Indian Constitution.
Focus on: constitutional doctrines (basic structure, harmonious construction, colourable legislation), nuanced interpretations, minority/conflicting SC judgments, Schedule provisions, comparative constitutional law, and tricky distinctions between similar articles or provisions.
Questions should be challenging even for law graduates."""
}


@app.post("/ai/quiz-questions")
async def get_quiz_questions(request: Request):

    body = await request.json()
    level = body.get("level", "beginner")

    if level not in QUIZ_LEVEL_PROMPTS:
        raise HTTPException(
            status_code=400,
            detail="Invalid level. Must be beginner, intermediate, or pro."
        )

    base_prompt = QUIZ_LEVEL_PROMPTS[level]

    prompt = f"""{base_prompt}

Return ONLY a valid JSON array with exactly 5 objects. No markdown, no explanation, no backticks.
Each object must have:
{{
  "question": "string",
  "options": ["A text", "B text", "C text", "D text"],
  "correct": 0,
  "explanation": "one-sentence explanation of the correct answer"
}}
"correct" is the 0-based index of the correct option in the options array."""

    raw = safe_groq_call(prompt)
    raw = re.sub(r"```json|```", "", raw.strip()).strip()

    try:
        questions = json.loads(raw)

        if not isinstance(questions, list) or len(questions) == 0:
            raise ValueError("Invalid response shape")

    except (json.JSONDecodeError, ValueError):

        fallbacks = {
            "beginner": [
                {
                    "question": "Which article guarantees the Right to Equality?",
                    "options": ["Article 12", "Article 14", "Article 19", "Article 21"],
                    "correct": 1,
                    "explanation": "Article 14 guarantees equality before law and equal protection of laws."
                },
                {
                    "question": "What does the Preamble describe India as?",
                    "options": ["Federal Republic", "Sovereign Socialist Secular Democratic Republic", "Democratic Monarchy", "Union of States"],
                    "correct": 1,
                    "explanation": "The Preamble describes India as a Sovereign Socialist Secular Democratic Republic."
                },
                {
                    "question": "Which article protects the Right to Life?",
                    "options": ["Article 19", "Article 21", "Article 32", "Article 14"],
                    "correct": 1,
                    "explanation": "Article 21 protects life and personal liberty."
                },
                {
                    "question": "How many Fundamental Rights are there?",
                    "options": ["5", "6", "7", "8"],
                    "correct": 1,
                    "explanation": "There are 6 Fundamental Rights under Part III."
                },
                {
                    "question": "Which article is called the Heart and Soul of the Constitution?",
                    "options": ["Article 14", "Article 19", "Article 21", "Article 32"],
                    "correct": 3,
                    "explanation": "Dr. B.R. Ambedkar called Article 32 the heart and soul of the Constitution."
                }
            ],

            "intermediate": [
                {
                    "question": "The 42nd Amendment added which words to the Preamble?",
                    "options": ["Sovereign, Democratic", "Socialist, Secular", "Federal, Republic", "Unity, Integrity"],
                    "correct": 1,
                    "explanation": "The 42nd Amendment added Socialist and Secular."
                },
                {
                    "question": "Kesavananda Bharati case established which doctrine?",
                    "options": ["Doctrine of Severability", "Basic Structure Doctrine", "Doctrine of Eclipse", "Colourable Legislation"],
                    "correct": 1,
                    "explanation": "The judgment established the Basic Structure Doctrine."
                },
                {
                    "question": "Which writ is used against illegal detention?",
                    "options": ["Mandamus", "Certiorari", "Habeas Corpus", "Quo Warranto"],
                    "correct": 2,
                    "explanation": "Habeas Corpus is used to challenge unlawful detention."
                },
                {
                    "question": "The 73rd Amendment relates to which institution?",
                    "options": ["Parliament", "State Legislature", "Panchayati Raj", "Judiciary"],
                    "correct": 2,
                    "explanation": "The 73rd Amendment gave constitutional status to Panchayati Raj institutions."
                },
                {
                    "question": "DPSPs are contained in which Part of the Constitution?",
                    "options": ["Part II", "Part III", "Part IV", "Part V"],
                    "correct": 2,
                    "explanation": "Directive Principles of State Policy are in Part IV."
                }
            ],

            "pro": [
                {
                    "question": "Which case held that Fundamental Rights cannot be amended by Parliament?",
                    "options": ["Kesavananda Bharati", "Golak Nath", "Maneka Gandhi", "Minerva Mills"],
                    "correct": 1,
                    "explanation": "Golak Nath v. State of Punjab held that Parliament could not amend Fundamental Rights."
                },
                {
                    "question": "Maneka Gandhi case expanded which article's scope?",
                    "options": ["Article 14", "Article 19", "Article 21", "Article 32"],
                    "correct": 2,
                    "explanation": "Maneka Gandhi expanded Article 21 and connected it with Articles 14 and 19."
                },
                {
                    "question": "Which doctrine prevents colourable legislation?",
                    "options": ["Pith and Substance", "Harmonious Construction", "Colourable Legislation", "Occupied Field"],
                    "correct": 2,
                    "explanation": "The doctrine prevents a legislature from doing indirectly what it cannot do directly."
                },
                {
                    "question": "SR Bommai case is significant for which provision?",
                    "options": ["Article 356", "Article 370", "Article 352", "Article 360"],
                    "correct": 0,
                    "explanation": "The case laid down conditions for imposing President's Rule under Article 356."
                },
                {
                    "question": "Basic Structure Doctrine was definitively established in which case?",
                    "options": ["Shankari Prasad", "Sajjan Singh", "Golak Nath", "Kesavananda Bharati"],
                    "correct": 3,
                    "explanation": "The doctrine was established in Kesavananda Bharati v. State of Kerala."
                }
            ]
        }

        questions = fallbacks.get(
            level,
            fallbacks["beginner"]
        )

    return {
        "questions": questions,
        "level": level
    }


# ─── Scenario Prompts per Age Group ──────────────────────────────────────────
# Your supplied main.py ended at this section. Add any scenario endpoints below.