import pytest

from app import rag


def _toy():
    chunks = [
        {"doc": "c.pdf", "doc_label": "Constitution of India", "page": 1, "article": "21", "title": "Protection of life and personal liberty",
         "text": "No person shall be deprived of his life or personal liberty except according to procedure established by law."},
        {"doc": "c.pdf", "doc_label": "Constitution of India", "page": 2, "article": "14", "title": "Equality before law",
         "text": "The State shall not deny to any person equality before the law or the equal protection of the laws."},
        {"doc": "c.pdf", "doc_label": "Constitution of India", "page": 3, "article": "32", "title": "Remedies for enforcement of rights",
         "text": "The right to move the Supreme Court by appropriate proceedings for the enforcement of the rights is guaranteed."},
    ]
    return rag.RagIndex(chunks)


def test_tokenizer_stems_and_drops_stopwords():
    assert "the" not in rag.tokenize("the rights of citizens")
    assert rag.tokenize("rights") == rag.tokenize("right")


def test_bm25_ranks_relevant_chunk_first():
    idx = _toy()
    assert idx.search("equal protection of laws", k=1)[0]["article"] == "14"
    assert idx.search("move the Supreme Court for enforcement", k=1)[0]["article"] == "32"


def test_article_id_boost_pins_exact_article():
    idx = _toy()
    top = idx.search("Explain article 21", k=3)[0]
    assert top["article"] == "21" and top["article_match"] is True


def test_empty_query_and_no_hits():
    idx = _toy()
    assert idx.search("   ") == []
    assert idx.search("photosynthesis chloroplast")[0]["coverage"] == 0.0 if idx.search("photosynthesis chloroplast") else True


def test_conversation_query_expands_short_followups():
    msgs = [{"role": "user", "content": "What is Article 21 about?"}, {"role": "assistant", "content": "..."},
            {"role": "user", "content": "and its exceptions?"}]
    assert "Article 21" in rag.conversation_query(msgs)
    long = msgs[:2] + [{"role": "user", "content": "Tell me about the powers of the President in detail now"}]
    assert "Article 21" not in rag.conversation_query(long)


# ── Integration: real PDFs shipped with the project ─────────────────────────
@pytest.fixture(scope="module")
def real_index(tmp_path_factory):
    rag.CACHE_DIR = tmp_path_factory.mktemp("rag_cache")
    return rag.build_index(force=True)


@pytest.mark.parametrize("query,article", [
    ("Explain Article 21 - Right to Life", "21"),
    ("Article 21A right to education", "21A"),
    ("how can the President be impeached", "61"),
    ("Article 356 failure of constitutional machinery in States", "356"),
    ("Right to Constitutional Remedies writs Supreme Court", "32"),
    ("What are the Fundamental Duties", "51A"),
])
def test_real_pdf_retrieval_hits_correct_article(real_index, query, article):
    top3 = [r["article"] for r in real_index.search(query, k=3)]
    assert article in top3, top3


def test_real_pdf_has_preamble_and_schedules(real_index):
    arts = {c["article"] for c in real_index.chunks}
    assert "Preamble" in arts and "Tenth Schedule" in arts and len(arts) > 350
