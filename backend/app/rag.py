# app/rag.py
# ─────────────────────────────────────────────────────────────────────────────
# Retrieval-Augmented Generation (RAG) layer for the Constitution chatbot.
#
#   PDFs  ──►  article-aware chunking  ──►  index  ──►  retrieve top-k  ──►  LLM
#
# Retrieval is HYBRID:
#   1. BM25 (lexical)           – pure Python, no extra dependencies, always on
#   2. Dense embeddings (opt.)  – sentence-transformers + cosine similarity.
#      Enabled with  RAG_DENSE=1  and  pip install sentence-transformers numpy
#   3. Article-ID boost         – "Article 21" in the query pins Article 21 on top
#   Results of 1 and 2 are merged with Reciprocal Rank Fusion (RRF).
#
# The index is cached in app/rag_cache/ and rebuilt automatically when the PDF
# folder changes (add / remove / replace a PDF).
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional

PDF_DIR = Path(__file__).resolve().parent / "pdf"
CACHE_DIR = Path(__file__).resolve().parent / "rag_cache"

MAX_CHUNK_CHARS = 1200
CHUNK_OVERLAP = 150
BM25_K1 = 1.4
BM25_B = 0.75
RRF_K = 60

# ─── Text utilities ──────────────────────────────────────────────────────────
STOP = set(
    """a an the and or of to in on for with by is are was were be been being as at from that this these
    those it its which who whom whose what when where why how do does did can could should would may might
    shall will not no nor but if then than so such into over under between about against during before after
    i you he she we they me him her us them my your his our their there here also any each more most other
    some tell explain please give meaning define describe article articles""".split()
)
_WORD = re.compile(r"[a-z0-9]+")


def _stem(w: str) -> str:
    if len(w) > 5 and w.endswith("ies"):
        return w[:-3] + "y"
    for suf in ("ations", "ation", "ments", "ment", "ings", "ing", "ed", "es", "s", "ly"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def tokenize(text: str) -> List[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in STOP]


def _doc_label(filename: str) -> str:
    stem = Path(filename).stem
    if "constitution_of_india" in stem.lower():
        return "Constitution of India"
    stem = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", stem)  # DirectivePrinciples -> Directive Principles
    return re.sub(r"[_\-]+", " ", stem).strip().title()


# ─── PDF → chunks ────────────────────────────────────────────────────────────
_ARTICLE_HEADING = re.compile(
    r"(?m)^(?:\d{1,3}\[)?(\d{1,3}-?[A-Z]{0,2})\.\s+([A-Z][^\n]{2,200}?)\.[—–-]"
)
_SCHEDULE_HEADING = re.compile(
    r"(?m)^(?:\d{1,3}\[)?(FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH|ELEVENTH|TWELFTH) SCHEDULE\b[^\n]{0,80}$"
)
_FOOTNOTE = re.compile(
    r"(?m)^\s*\d{1,3}\.\s+(Subs\.|Ins\.|Added|Rep\.|Omitted|Re-?numbered|The words|The entry|Clause)[^\n]*\n?"
)
_PAGE_ONLY = re.compile(r"(?m)^\s*\d{1,3}\s*$\n?")


def _clean(text: str) -> str:
    text = _FOOTNOTE.sub("", text)
    text = _PAGE_ONLY.sub("", text)
    return re.sub(r"[ \t]+", " ", text)


def _split_long(text: str) -> List[str]:
    """Split text into <= MAX_CHUNK_CHARS pieces on sentence boundaries, with overlap."""
    text = text.strip()
    if len(text) <= MAX_CHUNK_CHARS:
        return [text] if text else []
    pieces, start = [], 0
    while start < len(text):
        end = min(start + MAX_CHUNK_CHARS, len(text))
        if end < len(text):
            cut = max(text.rfind(". ", start, end), text.rfind("; ", start, end), text.rfind("\n", start, end))
            if cut > start + MAX_CHUNK_CHARS // 2:
                end = cut + 1
        pieces.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - CHUNK_OVERLAP, start + 1)
        nxt = text.find(" ", start)  # never start a chunk in the middle of a word
        if 0 <= nxt < end:
            start = nxt + 1
    return [p for p in pieces if p]


def _chunk_constitution_like(pages: List[str], doc: str, label: str) -> Optional[List[dict]]:
    """Article-aware chunking. Returns None if the PDF does not look like a constitution."""
    # Concatenate pages, remembering where each page starts
    full, offsets = "", []
    for i, t in enumerate(pages):
        offsets.append((len(full), i + 1))
        full += t + "\n"

    def page_at(pos: int) -> int:
        pg = 1
        for off, p in offsets:
            if off <= pos:
                pg = p
            else:
                break
        return pg

    heads, last_n = [], 0
    for m in _ARTICLE_HEADING.finditer(full):
        raw = m.group(1)
        n = int(re.match(r"\d+", raw).group())
        # Articles appear in increasing order; this rejects footnotes / clause numbers
        if last_n <= n <= last_n + 15:
            heads.append((m.start(), raw, m.group(2).strip()))
            last_n = n
    if len(heads) < 50:
        return None

    marks = [(pos, raw, title, "article") for pos, raw, title in heads]
    first_pos = heads[0][0]
    for m in _SCHEDULE_HEADING.finditer(full):
        if m.start() > first_pos:
            marks.append((m.start(), m.group(1).title() + " Schedule", "", "schedule"))
    marks.sort()

    chunks = []
    # Preamble sits just before Article 1
    pre = full.find("WE, THE PEOPLE OF INDIA")
    if 0 <= pre < first_pos:
        chunks.append({"doc": doc, "doc_label": label, "page": page_at(pre), "article": "Preamble",
                       "title": "Preamble", "text": _clean(full[pre:first_pos]).strip()})

    for i, (pos, ident, title, kind) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else len(full)
        body = _clean(full[pos:end])
        for j, piece in enumerate(_split_long(body)):
            chunks.append({
                "doc": doc, "doc_label": label, "page": page_at(pos),
                "article": ident if kind == "schedule" else ident,
                "title": title, "text": piece,
            })
    return chunks


def _chunk_generic(pages: List[str], doc: str, label: str) -> List[dict]:
    full, offsets = "", []
    for i, t in enumerate(pages):
        offsets.append((len(full), i + 1))
        full += _clean(t) + "\n"

    def page_at(pos: int) -> int:
        pg = 1
        for off, p in offsets:
            if off <= pos:
                pg = p
            else:
                break
        return pg

    chunks, cursor = [], 0
    for piece in _split_long(full):
        pos = full.find(piece[:60], cursor)
        pos = pos if pos >= 0 else cursor
        cursor = max(cursor, pos)
        am = re.match(r"\s*(?:Article|Art\.)\s+(\d+[A-Z]?)", piece)
        chunks.append({"doc": doc, "doc_label": label, "page": page_at(pos),
                       "article": am.group(1) if am else "", "title": "", "text": piece})
    return chunks


def extract_chunks(pdf_path: Path) -> List[dict]:
    try:
        import pymupdf as fitz  # newer name
    except ImportError:  # pragma: no cover
        import fitz  # type: ignore
    doc = fitz.open(str(pdf_path))
    try:
        pages = [p.get_text("text") for p in doc]
    finally:
        doc.close()
    label = _doc_label(pdf_path.name)
    chunks = _chunk_constitution_like(pages, pdf_path.name, label)
    if chunks is None:
        chunks = _chunk_generic(pages, pdf_path.name, label)
    return [c for c in chunks if len(c["text"]) > 40]


# ─── Index ───────────────────────────────────────────────────────────────────
def _signature(pdf_dir: Path) -> str:
    parts = []
    for p in sorted(pdf_dir.glob("*.pdf")):
        st = p.stat()
        parts.append(f"{p.name}:{st.st_size}:{int(st.st_mtime)}")
    parts.append(f"v2:{MAX_CHUNK_CHARS}:{CHUNK_OVERLAP}")
    return hashlib.sha1("|".join(parts).encode()).hexdigest()


class RagIndex:
    def __init__(self, chunks: List[dict]):
        self.chunks = chunks
        self.doc_tokens: List[List[str]] = []
        self.postings: Dict[str, List[tuple]] = defaultdict(list)
        self.df: Counter = Counter()
        self.lengths: List[int] = []
        for i, c in enumerate(chunks):
            c["id"] = i
            # Article titles are strong signals: weight them x3
            toks = tokenize(c.get("title", "")) * 3 + tokenize(c["text"])
            self.doc_tokens.append(toks)
            self.lengths.append(len(toks))
            for term, tf in Counter(toks).items():
                self.postings[term].append((i, tf))
                self.df[term] += 1
        self.N = len(chunks)
        self.avgdl = (sum(self.lengths) / self.N) if self.N else 1.0
        self.article_map: Dict[str, List[int]] = defaultdict(list)
        for i, c in enumerate(chunks):
            if c.get("article"):
                self.article_map[c["article"].upper()].append(i)
        self.embeddings = None
        self._encoder = None

    # ---- lexical ----
    def _idf(self, term: str) -> float:
        n = self.df.get(term, 0)
        return math.log(1 + (self.N - n + 0.5) / (n + 0.5))

    def bm25(self, query_terms: List[str]) -> Dict[int, float]:
        scores: Dict[int, float] = defaultdict(float)
        for term in set(query_terms):
            idf = self._idf(term)
            for i, tf in self.postings.get(term, ()):
                dl = self.lengths[i]
                denom = tf + BM25_K1 * (1 - BM25_B + BM25_B * dl / self.avgdl)
                scores[i] += idf * (tf * (BM25_K1 + 1)) / denom
        return scores

    # ---- dense (optional) ----
    def enable_dense(self, cache_file: Path) -> bool:
        try:
            import numpy as np
            from sentence_transformers import SentenceTransformer
        except ImportError:
            return False
        self._encoder = SentenceTransformer(os.getenv("RAG_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2"))
        if cache_file.exists():
            emb = np.load(cache_file)
            if emb.shape[0] == self.N:
                self.embeddings = emb
                return True
        emb = self._encoder.encode([c["text"] for c in self.chunks], batch_size=64,
                                   normalize_embeddings=True, show_progress_bar=False)
        np.save(cache_file, emb)
        self.embeddings = emb
        return True

    def dense(self, query: str, top: int = 50) -> List[int]:
        import numpy as np
        q = self._encoder.encode([query], normalize_embeddings=True)[0]
        sims = self.embeddings @ q
        return [int(i) for i in np.argsort(-sims)[:top]]

    # ---- public search ----
    def search(self, query: str, k: int = 4) -> List[dict]:
        if not self.N or not query.strip():
            return []
        q_terms = tokenize(query)
        lex = self.bm25(q_terms)
        lex_rank = sorted(lex, key=lex.get, reverse=True)[:50]

        fused: Dict[int, float] = defaultdict(float)
        for r, i in enumerate(lex_rank):
            fused[i] += 1.0 / (RRF_K + r + 1)
        method = "bm25"
        if self.embeddings is not None and self._encoder is not None:
            method = "hybrid(bm25+dense)"
            for r, i in enumerate(self.dense(query)):
                fused[i] += 1.0 / (RRF_K + r + 1)

        # Article-ID boost: "Article 21", "art. 19(1)(a)", "article 21A"
        wanted = {m.upper() for m in re.findall(r"(?:article|art\.?)\s+(\d{1,3}-?[A-Za-z]{0,2})", query, flags=re.I)}
        boosted = []
        for art in wanted:
            for i in self.article_map.get(art, [])[:2]:
                fused[i] += 1.0  # dominates any RRF score (max ≈ 0.033)
                boosted.append(i)

        order = sorted(fused, key=fused.get, reverse=True)[:k]
        qset = set(q_terms)
        results = []
        for i in order:
            c = self.chunks[i]
            hit = qset & set(self.doc_tokens[i]) if qset else set()
            results.append({
                "id": i, "doc": c["doc"], "doc_label": c["doc_label"], "page": c["page"],
                "article": c.get("article", ""), "title": c.get("title", ""),
                "text": c["text"], "snippet": _best_snippet(c["text"], qset),
                "score": round(lex.get(i, 0.0), 3),
                "coverage": round(len(hit) / len(qset), 2) if qset else 0.0,
                "article_match": i in boosted, "method": method,
            })
        return results


def _best_snippet(text: str, qset: set, width: int = 300) -> str:
    flat = " ".join(text.split())
    if len(flat) <= width:
        return flat
    sentences = [x for x in re.split(r"(?<=[.;:])\s+", flat) if len(x) > 25] or [flat]
    best, best_score = sentences[0], -1
    for s in sentences:
        score = len(qset & set(tokenize(s)))
        if score > best_score:
            best, best_score = s, score
    return best[:width] + ("…" if len(best) > width else "")


# ─── Singleton management ────────────────────────────────────────────────────
_lock = threading.RLock()
_index: Optional[RagIndex] = None
_meta: dict = {}


def build_index(force: bool = False) -> RagIndex:
    """Build (or load from cache) the global index. Thread-safe."""
    global _index, _meta
    with _lock:
        PDF_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        sig = _signature(PDF_DIR)
        cache_json = CACHE_DIR / "chunks.json"
        t0 = time.time()
        chunks = None
        source = "built"
        if not force and cache_json.exists():
            try:
                cached = json.loads(cache_json.read_text(encoding="utf-8"))
                if cached.get("signature") == sig:
                    chunks, source = cached["chunks"], "cache"
            except Exception:
                chunks = None
        if chunks is None:
            chunks = []
            for pdf in sorted(PDF_DIR.glob("*.pdf")):
                try:
                    chunks.extend(extract_chunks(pdf))
                except Exception as exc:  # a corrupt PDF must not take the chatbot down
                    print(f"[rag] could not index {pdf.name}: {exc}")
            cache_json.write_text(json.dumps({"signature": sig, "chunks": chunks}), encoding="utf-8")
        idx = RagIndex(chunks)
        dense_on = False
        if os.getenv("RAG_DENSE") == "1":
            try:
                dense_on = idx.enable_dense(CACHE_DIR / f"emb_{sig[:10]}.npy")
            except Exception as exc:
                print(f"[rag] dense retrieval unavailable: {exc}")
        per_doc = Counter(c["doc"] for c in chunks)
        _index = idx
        _meta = {
            "signature": sig, "chunks": len(chunks), "documents": dict(per_doc),
            "dense": dense_on, "source": source,
            "build_seconds": round(time.time() - t0, 2),
            "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        return idx


def get_index() -> RagIndex:
    with _lock:
        if _index is None:
            return build_index()
        return _index


def index_stats() -> dict:
    get_index()
    return dict(_meta)


def retrieve(query: str, k: int = 4) -> List[dict]:
    return get_index().search(query, k=k)


def build_context(results: List[dict], max_chars: int = 7000) -> str:
    parts, used = [], 0
    for n, r in enumerate(results, 1):
        where = r["doc_label"]
        if r.get("article"):
            where += f" — {'Art. ' + r['article'] if r['article'][0].isdigit() else r['article']}"
        if r.get("title"):
            where += f" ({r['title']})"
        block = f"[{n}] {where}, p.{r['page']}\n{r['text']}"
        if used + len(block) > max_chars:
            block = block[: max(0, max_chars - used)]
        parts.append(block)
        used += len(block)
        if used >= max_chars:
            break
    return "\n\n".join(parts)


def public_source(r: dict, n: int) -> dict:
    """Shape sent to the browser (no full chunk text)."""
    return {
        "n": n, "doc": r["doc_label"], "page": r["page"], "article": r.get("article", ""),
        "title": r.get("title", ""), "snippet": r["snippet"], "coverage": r["coverage"],
    }


def conversation_query(messages: List[dict]) -> str:
    """Retrieval query = latest user question; short follow-ups are expanded with the previous one."""
    users = [m["content"] for m in messages if m.get("role") == "user"]
    if not users:
        return ""
    latest = users[-1]
    if len(latest.split()) < 6 and len(users) > 1:
        return f"{users[-2]} {latest}"
    return latest
