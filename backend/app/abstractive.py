"""Abstractive summarisation with a Hugging Face seq2seq model (app/abstractive.py)."""
import os
import re
import threading

from app import nlp

# Change via env var if you want a stronger model, e.g. facebook/bart-large-cnn
MODEL_NAME = os.getenv("SUMMARY_MODEL", "sshleifer/distilbart-cnn-12-6")
CHUNK_WORDS = 550       # about 750 tokens, safely under the 1024-token limit
MAX_CHUNKS = 8          # caps CPU time on very long PDFs
MAX_FINAL_WORDS = 350   # the model gets worse beyond this length
MAX_KEY_POINTS = 8

_tokenizer = None
_model = None
_device = "cpu"
_load_lock = threading.Lock()
_gen_lock = threading.Lock()   # one generation at a time, so parallel requests don't thrash the CPU


def _load():
    """Load the model once. Safe to call from several threads."""
    global _tokenizer, _model, _device
    if _model is None:
        with _load_lock:
            if _model is None:
                import torch
                from transformers import AutoTokenizer, AutoModelForSeq2SeqLM

                _device = "cuda" if torch.cuda.is_available() else "cpu"
                tok = AutoTokenizer.from_pretrained(MODEL_NAME)
                model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME).to(_device)
                model.eval()
                _tokenizer = tok
                _model = model      # assigned last, so the check above stays safe
    return _tokenizer, _model


def preload():
    """Call at server start-up so the first user request is not slow."""
    _load()


def _tidy(text: str) -> str:
    """Remove spacing problems and cut off a half-finished last sentence."""
    text = re.sub(r"\s+", " ", text).strip()
    if text and text[-1] not in ".!?":
        cut = max(text.rfind(". "), text.rfind("! "), text.rfind("? "))
        text = text[:cut + 1] if cut > len(text) * 0.5 else text + "."
    return text


def _generate(text: str, max_words: int, min_words: int) -> str:
    import torch
    tok, model = _load()

    inputs = tok(
        text, return_tensors="pt", truncation=True, max_length=1024
    ).to(_device)

    # ~1.35 tokens per English word
    max_len = max(30, int(max_words * 1.35))
    min_len = max(10, min(int(min_words * 1.35), max_len - 5))

    with _gen_lock, torch.inference_mode():
        ids = model.generate(
            **inputs,
            num_beams=4,
            max_length=max_len,
            min_length=min_len,
            no_repeat_ngram_size=3,
            length_penalty=2.0,
            early_stopping=True,
        )
    return _tidy(tok.decode(ids[0], skip_special_tokens=True))


def _chunk(sents, size=CHUNK_WORDS):
    chunks, current, count = [], [], 0
    for s in sents:
        n = len(s.split())
        if current and count + n > size:
            chunks.append(" ".join(current))
            current, count = [], 0
        current.append(s)
        count += n
    if current:
        chunks.append(" ".join(current))
    return chunks


def _sentence_split(text: str):
    """Split generated text into sentences and drop duplicates."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return list(dict.fromkeys(parts))


def _to_sections(final: str):
    """Turn the generated summary into overview / key points / conclusion."""
    parts = _sentence_split(final)
    if len(parts) >= 4:
        overview = " ".join(parts[:2])
        key_points = parts[2:-1][:MAX_KEY_POINTS]
        conclusion = parts[-1]
    elif len(parts) >= 2:
        overview, key_points, conclusion = parts[0], parts[1:-1], parts[-1]
    else:
        overview, key_points, conclusion = final, [], ""
    return overview, key_points, conclusion


def summarize_abstractive(text: str, word_limit: int = 300, title: str = "") -> dict:
    all_sents = nlp.sentences(text)
    if not all_sents:
        raise ValueError("No readable text found")

    sents = all_sents
    final_words = min(word_limit, MAX_FINAL_WORDS)

    # Very long document: let TextRank keep the most important sentences first
    total_words = sum(len(s.split()) for s in sents)
    if total_words > MAX_CHUNKS * CHUNK_WORDS:
        keep = (MAX_CHUNKS * CHUNK_WORDS) // 25      # ~25 words per sentence
        sents = nlp.summarize(text, keep) or sents

    chunks = _chunk(sents)

    if len(chunks) == 1:
        words_in = len(chunks[0].split())
        final = _generate(
            chunks[0],
            max_words=min(final_words, max(40, words_in // 2)),
            min_words=min(final_words // 2, words_in // 4),
        )
    else:
        # Map: summarise each chunk.  Reduce: summarise the summaries.
        partials = [
            _generate(c, max_words=110, min_words=30)
            for c in chunks if len(c.split()) >= 40
        ]
        combined = " ".join(partials)
        if len(combined.split()) <= final_words:
            final = combined
        else:
            final = _generate(
                combined, max_words=final_words, min_words=final_words // 2
            )

    overview, key_points, conclusion = _to_sections(final)

    terms = [
        {
            "term": k.title(),
            "definition": next(
                (s[:300] for s in all_sents if k in nlp.words(s)), ""
            ),
        }
        for k in nlp.keywords(text, 5)
    ]

    return {
        "title": title,
        "overview": overview,
        "key_points": key_points,
        "important_terms": terms,
        "conclusion": conclusion,
    }