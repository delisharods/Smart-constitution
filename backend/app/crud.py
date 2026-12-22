from datetime import datetime

import bcrypt
from app.db import get_database


def user_helper(user_doc):
    """Convert a MongoDB user document into the shape used by auth/routes."""
    if not user_doc:
        return None

    return {
        "id": str(user_doc["_id"]),
        "email": user_doc["email"],
        "username": user_doc.get("username", ""),
        "hashed_password": user_doc.get("hashed_password"),
        "created_at": user_doc.get("created_at"),
        "last_active_date": user_doc.get("last_active_date"),
        "blocked": bool(user_doc.get("blocked", False)),
    }


async def get_user_by_email(email: str):
    db = await get_database()
    doc = await db.users.find_one({"email": email})
    return user_helper(doc) if doc else None


async def create_user(user):
    db = await get_database()

    password = user.password
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must be 72 UTF-8 bytes or fewer.")

    hashed = bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")

    user_dict = {
        "email": user.email,
        "username": user.username,
        "hashed_password": hashed,
        "created_at": datetime.utcnow(),
        "last_active_date": datetime.utcnow(),
    }

    result = await db.users.insert_one(user_dict)
    created = await db.users.find_one({"_id": result.inserted_id})
    return user_helper(created)
