import asyncio
import io
import json

from bson import ObjectId

from app import llm


def _q(db, **flt):
    return asyncio.run(db.quiz_questions.find_one(flt))


# ── Auth & roles ─────────────────────────────────────────────────────────────
def test_admin_login_and_wrong_password(client):
    assert client.post("/admin/login", json={"email": "ADMIN@gameoflaw.in ", "password": "Admin@1234"}).status_code == 200
    assert client.post("/admin/login", json={"email": "admin@gameoflaw.in", "password": "nope"}).status_code == 401


def test_endpoints_require_token(client):
    for path in ("/admin/analytics", "/admin/users", "/admin/audit", "/admin/pdfs", "/admin/rag/stats"):
        assert client.get(path).status_code == 401


def test_role_based_access(client, admin_headers):
    r = client.post("/admin/admins", headers=admin_headers,
                    json={"email": "editor@gameoflaw.in", "name": "Ed Itor", "password": "editor-pass-1", "admin_role": "content_editor"})
    assert r.status_code == 201, r.text
    tok = client.post("/admin/login", json={"email": "editor@gameoflaw.in", "password": "editor-pass-1"}).json()
    assert tok["admin_role"] == "content_editor"
    eh = {"Authorization": f"Bearer {tok['token']}"}
    assert client.get("/admin/analytics", headers=eh).status_code == 200            # allowed
    assert client.get("/admin/questions", headers=eh).status_code == 200            # allowed
    assert client.get("/admin/users", headers=eh).status_code == 403                # super only
    assert client.get("/admin/audit", headers=eh).status_code == 403
    assert client.post("/admin/admins", headers=eh, json={"email": "x@y.in", "name": "xx", "password": "12345678"}).status_code == 403
    assert client.get("/admin/users", headers=admin_headers).status_code == 200


def test_cannot_delete_self(client, admin_headers):
    me = next(a for a in client.get("/admin/admins", headers=admin_headers).json() if a["email"] == "admin@gameoflaw.in")
    assert client.delete(f"/admin/admins/{me['id']}", headers=admin_headers).status_code == 400


# ── Question CRUD, moderation, generation ────────────────────────────────────
def test_create_question_validation_and_audit(client, admin_headers):
    bad = {"question": "Which article is it?", "options": ["a", "a", "b", "c"], "correct": 1, "category": "Preamble"}
    assert client.post("/admin/questions", json=bad, headers=admin_headers).status_code == 400
    good = {"question": "Which Article abolishes untouchability?", "options": ["Article 15", "Article 16", "Article 17", "Article 18"],
            "correct": 2, "category": "Fundamental Rights", "difficulty": "easy", "explanation": "Article 17."}
    r = client.post("/admin/questions", json=good, headers=admin_headers)
    assert r.status_code == 201 and r.json()["status"] == "approved"
    log = client.get("/admin/audit?action=question.create", headers=admin_headers).json()
    assert log and log[0]["admin"] == "admin@gameoflaw.in"


def test_ai_generation_goes_to_pending_and_moderation_gates_adaptive_pool(client, admin_headers, db, make_user, monkeypatch):
    fake = [{"question": "Under which Article can a Proclamation of Emergency be issued on grounds of war?",
             "options": ["Article 352", "Article 356", "Article 360", "Article 370"], "correct": 0,
             "explanation": "Article 352.", "source": 1},
            {"question": "bad", "options": ["x"], "correct": 9}]
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "Here you go:\n```json\n" + json.dumps(fake) + "\n```")
    r = client.post("/admin/questions/generate", json={"topic": "Emergency", "difficulty": "hard", "count": 2}, headers=admin_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["created"]) == 1 and body["skipped"] == 1
    new_id = body["created"][0]["id"]
    assert _q(db, _id=ObjectId(new_id))["status"] == "pending"
    assert body["created"][0]["source_ref"]["doc"]                      # grounded: remembers which PDF/page it came from

    _, uh = make_user()
    topics = [t["topic"] for t in client.get("/adaptive/topics", headers=uh).json()]
    emergency = next(t for t in client.get("/adaptive/topics", headers=uh).json() if t["topic"] == "Emergency")
    assert emergency["questions"] == 2                                  # seed has 2; the pending one is hidden

    assert client.post(f"/admin/questions/{new_id}/review", json={"action": "approve"}, headers=admin_headers).status_code == 200
    emergency = next(t for t in client.get("/adaptive/topics", headers=uh).json() if t["topic"] == "Emergency")
    assert emergency["questions"] == 3
    assert client.get("/admin/questions?status=pending", headers=admin_headers).json() == []


def test_bulk_review_reject(client, admin_headers, db):
    ids = [str(d["_id"]) for d in asyncio.run(db.quiz_questions.find({"category": "Preamble"}).to_list(10))]
    r = client.post("/admin/questions/bulk-review", json={"ids": ids, "action": "reject"}, headers=admin_headers)
    assert r.json()["updated"] == len(ids)


# ── CSV import / export ──────────────────────────────────────────────────────
CSV = ("question,option_a,option_b,option_c,option_d,correct,category,difficulty,explanation\n"
       "Which Article guarantees freedom of speech?,Article 14,Article 19,Article 21,Article 32,B,Fundamental Rights,easy,Art 19\n"
       "Which Article guarantees freedom of speech?,Article 14,Article 19,Article 21,Article 32,B,Fundamental Rights,easy,dup in file\n"
       "Too short,a,b,c,d,A,Preamble,easy,\n"
       "Which Part contains the Directive Principles?,Part II,Part III,Part IV,Part V,Z,DPSP,medium,bad letter\n"
       "Which Part contains the Directive Principles?,Part II,Part III,Part IV,Part V,C,DPSP,medium,Part IV\n")


def test_csv_import_dry_run_then_commit(client, admin_headers, db):
    files = {"file": ("q.csv", io.BytesIO(CSV.encode()), "text/csv")}
    before = asyncio.run(db.quiz_questions.count_documents({}))
    dry = client.post("/admin/questions/import?dry_run=true", files=files, headers=admin_headers).json()
    assert dry["valid"] == 2 and len(dry["errors"]) == 2 and len(dry["duplicates"]) == 1 and dry["inserted"] == 0
    assert asyncio.run(db.quiz_questions.count_documents({})) == before          # dry run writes nothing
    files = {"file": ("q.csv", io.BytesIO(CSV.encode()), "text/csv")}
    done = client.post("/admin/questions/import?dry_run=false", files=files, headers=admin_headers).json()
    assert done["inserted"] == 2
    assert asyncio.run(db.quiz_questions.count_documents({})) == before + 2


def test_csv_missing_columns_rejected(client, admin_headers):
    files = {"file": ("q.csv", io.BytesIO(b"question,option_a\nhi,there\n"), "text/csv")}
    assert client.post("/admin/questions/import", files=files, headers=admin_headers).status_code == 400


def test_csv_export_roundtrip(client, admin_headers):
    r = client.get("/admin/questions/export", headers=admin_headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].lstrip("\ufeff").startswith("question,option_a")
    assert len(r.text.splitlines()) > 60


# ── Users: block / reset / timeline ──────────────────────────────────────────
def test_block_user_and_reset_password(client, admin_headers, make_user):
    uid, uh = make_user()
    assert client.get("/adaptive/profile", headers=uh).status_code == 200
    assert client.post(f"/admin/users/{uid}/block", json={"blocked": True}, headers=admin_headers).status_code == 200
    assert client.get("/adaptive/profile", headers=uh).status_code == 403       # existing tokens stop working
    assert client.post(f"/admin/users/{uid}/block", json={"blocked": False}, headers=admin_headers).status_code == 200
    assert client.get("/adaptive/profile", headers=uh).status_code == 200
    tmp = client.post(f"/admin/users/{uid}/reset-password", headers=admin_headers).json()
    assert tmp["temporary_password"].startswith("Tmp-")
    assert client.get(f"/admin/users/{uid}/timeline", headers=admin_headers).status_code == 200


# ── Analytics, announcements, RAG console ────────────────────────────────────
def test_analytics_reflects_learning_activity(client, admin_headers, make_user):
    _, uh = make_user()
    for _ in range(3):
        q = client.post("/adaptive/next", json={}, headers=uh).json()["question"]
        client.post("/adaptive/answer", json={"question_id": q["id"], "selected": 0}, headers=uh)
    a = client.get("/admin/analytics", headers=admin_headers).json()
    assert a["totals"]["attempts"] == 3 and a["totals"]["users"] == 1
    assert len(a["dau"]) == 14 and a["dau"][-1]["users"] == 1
    assert a["totals"]["questions"]["approved"] >= 60 and a["topics"]


def test_announcement_lifecycle(client, admin_headers):
    r = client.post("/admin/announcements", headers=admin_headers,
                    json={"title": "Quiz week", "message": "Adaptive quizzes are live!", "level": "success"})
    assert r.status_code == 201
    assert [a["title"] for a in client.get("/announcements/active").json()] == ["Quiz week"]       # public, no auth
    aid = r.json()["id"]
    client.put(f"/admin/announcements/{aid}", headers=admin_headers,
               json={"title": "Quiz week", "message": "Adaptive quizzes are live!", "active": False})
    assert client.get("/announcements/active").json() == []
    assert client.delete(f"/admin/announcements/{aid}", headers=admin_headers).status_code == 204


def test_rag_console_search_and_stats(client, admin_headers):
    s = client.get("/admin/rag/stats", headers=admin_headers).json()
    assert s["chunks"] > 800 and "the_constitution_of_india.pdf" in s["documents"]
    hits = client.get("/admin/rag/search?q=Article 21 right to life", headers=admin_headers).json()
    assert hits[0]["article"] == "21"


def test_pdf_upload_validation_and_path_safety(client, admin_headers):
    bad = client.post("/admin/pdfs", headers=admin_headers, files={"file": ("x.pdf", io.BytesIO(b"not a pdf"), "application/pdf")})
    assert bad.status_code == 400
    notpdf = client.post("/admin/pdfs", headers=admin_headers, files={"file": ("x.txt", io.BytesIO(b"%PDF-1.4"), "text/plain")})
    assert notpdf.status_code == 400
    assert client.delete("/admin/pdfs/..%2F..%2Fmain.py", headers=admin_headers).status_code in (400, 404, 405)
