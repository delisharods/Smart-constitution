import asyncio
import random
from datetime import datetime, timedelta

from app import adaptive as ad


# ── Model maths ──────────────────────────────────────────────────────────────
def test_probability_is_logistic():
    assert abs(ad.p_correct(0, 0) - 0.5) < 1e-9
    assert ad.p_correct(2, 0) > 0.85 > 0.15 > ad.p_correct(-2, 0)


def test_update_direction():
    th, b, p = ad.update_ratings(0.0, 1.0, 0, 0, correct=True)   # got a hard one right
    assert th > 0.0 and b < 1.0 and 0 < p < 0.5
    th, b, p = ad.update_ratings(0.0, -1.0, 0, 0, correct=False)  # missed an easy one
    assert th < 0.0 and b > -1.0 and p > 0.5


def test_item_difficulty_calibrates_from_responses():
    """Starting from a wrong prior (b=0), online updates should move b towards the true value (1.0)."""
    rng = random.Random(7)
    b, attempts = 0.0, 0
    for _ in range(600):
        theta = rng.gauss(0, 1)
        correct = rng.random() < ad.p_correct(theta, 1.0)
        _, b, _ = ad.update_ratings(theta, b, 20, attempts, correct)
        attempts += 1
    assert 0.45 < b < 1.6


def test_adaptive_loop_recovers_true_ability():
    """Simulated student (true θ=1.2) answers 60 questions chosen by the engine; estimate should converge."""
    rng = random.Random(3)
    bank = [{"_id": i, "irt_b": -2.5 + 5 * i / 59, "attempts": 10} for i in range(60)]
    true_theta, est, n, recent, seen = 1.2, 0.0, 0, [], {}
    chosen_p = []
    for _ in range(60):
        q, info = ad.select_question(bank, est, recent, {}, seen, datetime.utcnow(), rng)
        chosen_p.append(info["expected_p"])
        correct = rng.random() < ad.p_correct(true_theta, q["irt_b"])
        est, _, _ = ad.update_ratings(est, q["irt_b"], n, 99, correct)
        n += 1
        recent.append(str(q["_id"])); seen[str(q["_id"])] = 1
    assert abs(est - true_theta) < 0.7, est
    late = chosen_p[20:]
    assert 0.55 < sum(late) / len(late) < 0.85          # engine keeps questions near the 70 % target


def test_due_reviews_are_prioritised():
    bank = [{"_id": i, "irt_b": 0.0, "attempts": 10} for i in range(6)]
    now = datetime.utcnow()
    reviews = {"4": {"due": now - timedelta(hours=1), "interval": 1}}
    picks = {ad.select_question(bank, 0.0, [], reviews, {str(i): 1 for i in range(6)}, now, random.Random(s))[0]["_id"]
             for s in range(30)}
    assert 4 in picks
    assert ad.select_question(bank, 0.0, [], reviews, {str(i): 1 for i in range(6)}, now, random.Random(1))[1]["mode"] in ("review", "practice")


def test_sm2_schedule():
    now = datetime(2026, 1, 1)
    s = ad.sm2_update(None, correct=False, fast=False, now=now)
    assert s["interval"] == 1 and s["reps"] == 0
    s = ad.sm2_update(s, True, False, now); assert s["interval"] == 1
    s = ad.sm2_update(s, True, False, now); assert s["interval"] == 6
    s = ad.sm2_update(s, True, True, now);  assert s["interval"] > 6
    s = ad.sm2_update(s, False, False, now); assert s["interval"] == 1 and s["ef"] >= 1.3


def test_shuffle_is_deterministic_and_a_permutation():
    q = {"_id": "abc", "options": ["w", "x", "y", "z"]}
    o1, p1 = ad.shuffled_options(q, "u1", 0)
    o2, p2 = ad.shuffled_options(q, "u1", 0)
    assert o1 == o2 and p1 == p2 and sorted(p1) == [0, 1, 2, 3]
    assert [q["options"][i] for i in p1] == o1


# ── API flow ─────────────────────────────────────────────────────────────────
def test_seed_bank_loaded(db):
    assert asyncio.run(db.quiz_questions.count_documents({})) >= 60


def test_requires_auth(client):
    assert client.post("/adaptive/next", json={}).status_code == 401


def _answer(client, h, qdoc_id, db, right):
    q = asyncio.run(db.quiz_questions.find_one({"_id": __import__("bson").ObjectId(qdoc_id)}))
    return q


def test_full_adaptive_flow(client, db, make_user):
    uid, h = make_user()
    r = client.post("/adaptive/next", json={"topic": "Fundamental Rights"}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert "correct" not in body["question"]                       # answer key never leaves the server
    assert body["question"]["topic"] == "Fundamental Rights" and len(body["question"]["options"]) == 4

    from bson import ObjectId
    q = asyncio.run(db.quiz_questions.find_one({"_id": ObjectId(body["question"]["id"])}))
    right_text = q["options"][q["correct"]]
    right_idx = body["question"]["options"].index(right_text)     # options are shuffled per user
    res = client.post("/adaptive/answer", json={"question_id": body["question"]["id"], "selected": right_idx}, headers=h).json()
    assert res["correct"] is True and res["ability_delta"] > 0 and res["correct_index"] == right_idx

    # wrong answer → queued for spaced review
    nxt = client.post("/adaptive/next", json={"topic": "Fundamental Rights"}, headers=h).json()["question"]
    q2 = asyncio.run(db.quiz_questions.find_one({"_id": ObjectId(nxt["id"])}))
    wrong_idx = next(i for i, t in enumerate(nxt["options"]) if t != q2["options"][q2["correct"]])
    res2 = client.post("/adaptive/answer", json={"question_id": nxt["id"], "selected": wrong_idx}, headers=h).json()
    assert res2["correct"] is False and res2["ability_delta"] < 0 and "review" in res2["review"].lower()

    prof = client.get("/adaptive/profile", headers=h).json()
    fr = next(t for t in prof["topics"] if t["topic"] == "Fundamental Rights")
    assert fr["attempts"] == 2 and prof["attempts"] == 2 and prof["reviews_total"] == 1
    stats = asyncio.run(db.quiz_questions.find_one({"_id": ObjectId(body["question"]["id"])}))
    assert stats["attempts"] == 1 and stats["correct_count"] == 1


def test_auto_topic_prefers_unexplored_then_weak(client, make_user):
    _, h = make_user()
    seen = set()
    for _ in range(4):
        r = client.post("/adaptive/next", json={}, headers=h).json()
        seen.add(r["question"]["topic"])
        client.post("/adaptive/answer", json={"question_id": r["question"]["id"], "selected": 0}, headers=h)
    assert len(seen) >= 3          # explores several topics before drilling one


def test_pending_questions_are_never_served(client, db, make_user):
    _, h = make_user()
    asyncio.run(db.quiz_questions.update_many({}, {"$set": {"status": "pending"}}))
    assert client.post("/adaptive/next", json={}, headers=h).status_code == 404
