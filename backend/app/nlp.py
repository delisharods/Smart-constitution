
"""Extractive NLP utilities for the Constitution Learning Platform."""

import math
import random
import re

from collections import Counter


STOP = set("""
a an and any are as at be been being but by can could did do does
for from had has have he her his how if in into is it its may might
more most must no nor not of on or other our out over shall she
should so some such than that the their them then there these they
this those to under up upon was we were what when where which who
whom why will with within would you your all also each only same
very between after before about nothing anything every article
clause sub part person made make
""".split())


def clean(text):
    if not text:
        return ""

    # Remove broken line hyphenation
    text = re.sub(r"-\s*\n\s*", "", text)

    # Remove common PDF headers and formatting fragments
    text = re.sub(
        r"THE CONSTITUTION OF INDIA",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"\(Part\s+[IVX]+\)",
        "",
        text,
        flags=re.IGNORECASE
    )

    # Remove excessive whitespace
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def sentences(text):

    text = clean(text)

    if not text:
        return []

    parts = re.split(
        r"(?<=[.!?])\s+(?=[A-Z\"“(\d\[])",
        text
    )

    parts = [
        re.sub(r"^[\d\[\]().* ]+", "", part).strip()
        for part in parts
    ]

    return [
        part for part in dict.fromkeys(parts)
        if 7 <= len(part.split()) <= 70
    ]


def stem(word):

    for suffix in ("ing", "ed", "es", "s"):

        if (
            word.endswith(suffix)
            and len(word) - len(suffix) >= 4
        ):
            return word[:-len(suffix)]

    return word


def words(text):

    return [
        word
        for word in re.findall(r"[a-z]{3,}", text.lower())
        if word not in STOP
    ]


def summarize(text, n=6):
    """Extractive TextRank summarisation."""

    sents = sentences(text)[:400]

    if not sents:
        return []

    if len(sents) <= n:
        return sents

    docs = [
        Counter(map(stem, words(sentence)))
        for sentence in sents
    ]

    df = Counter(
        term
        for document in docs
        for term in document
    )

    vecs = [
        {
            term: count * math.log(
                1 + len(docs) / df[term]
            )
            for term, count in document.items()
        }
        for document in docs
    ]

    norms = [
        math.sqrt(sum(value * value for value in vector.values())) or 1
        for vector in vecs
    ]

    size = len(sents)

    similarity = [
        [0.0] * size
        for _ in range(size)
    ]

    for i in range(size):

        for j in range(i + 1, size):

            dot = sum(
                value * vecs[j].get(term, 0)
                for term, value in vecs[i].items()
            )

            similarity[i][j] = similarity[j][i] = (
                dot / (norms[i] * norms[j])
            )

    outgoing = [
        sum(row) or 1
        for row in similarity
    ]

    rank = [1.0] * size

    for _ in range(30):

        rank = [
            0.15 + 0.85 * sum(
                similarity[j][i] / outgoing[j] * rank[j]
                for j in range(size)
            )
            for i in range(size)
        ]

    chosen = []

    for i in sorted(
        range(size),
        key=lambda index: -rank[index]
    ):

        if all(
            similarity[i][j] < 0.6
            for j in chosen
        ):
            chosen.append(i)

        if len(chosen) == n:
            break

    return [
        sents[i]
        for i in sorted(chosen)
    ]


def keywords(text, n=8):

    return [
        word
        for word, _ in Counter(
            words(clean(text))
        ).most_common(n)
    ]


def mindmap(text):

    sents = sentences(text)

    return [
        {
            "topic": keyword,
            "points": [
                sentence[:110] + (
                    "…" if len(sentence) > 110 else ""
                )
                for sentence in sents
                if keyword in words(sentence)
            ][:2]
        }
        for keyword in keywords(text, 6)
    ]


def quiz(text, n=5):

    keys = keywords(text, 20)

    used = set()
    output = []

    if len(keys) < 4:
        return output

    for sentence in summarize(text, 15):

        found = [
            keyword
            for keyword in keys
            if keyword in words(sentence)
            and keyword not in used
        ]

        if not found:
            continue

        answer = found[0]
        used.add(answer)

        options = random.sample(
            [key for key in keys if key != answer],
            3
        ) + [answer]

        random.shuffle(options)

        blank = re.sub(
            rf"\b{re.escape(answer)}\b",
            "_____",
            sentence,
            flags=re.I
        )

        output.append({
            "question": blank,
            "options": options,
            "answer": answer
        })

        if len(output) == n:
            break

    return output
