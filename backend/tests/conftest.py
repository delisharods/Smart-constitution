import asyncio
import os
import sys
from pathlib import Path

os.environ.setdefault("MONGODB_URL", "mongodb://localhost:27017")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("GROQ_API_KEY", "test-key")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bcrypt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

import app.db as dbm
from app.adaptive import adaptive_router, seed_question_bank
from app.admin import admin_router, public_router, ensure_default_admin
from app.admin_ext import ext_router, announcements_public
from app.auth import create_access_token


@pytest.fixture()
def db():
    dbm.client = AsyncMongoMockClient()
    database = dbm.client[dbm.settings.mongodb_db]
    asyncio.run(ensure_default_admin(database))
    asyncio.run(seed_question_bank(database))
    yield database
    dbm.client = None


@pytest.fixture()
def client(db):
    app = FastAPI()
    for r in (admin_router, ext_router, public_router, announcements_public, adaptive_router):
        app.include_router(r)
    return TestClient(app)


@pytest.fixture()
def admin_headers(client):
    r = client.post("/admin/login", json={"email": "admin@gameoflaw.in", "password": "Admin@1234"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture()
def make_user(db):
    def _make(email="stud@example.com", name="Stud"):
        pw = bcrypt.hashpw(b"pass1234", bcrypt.gensalt()).decode()
        res = asyncio.run(db.users.insert_one({"email": email, "username": name, "hashed_password": pw}))
        return str(res.inserted_id), {"Authorization": f"Bearer {create_access_token({'sub': email})}"}
    return _make
