"""Small BM25 retriever over the curated nutrition knowledge base.

No embeddings, no API: 26 hand-written, sourced answers are enough for the
questions this project actually gets, and keyword BM25 is fully explainable. If
the base grows past a few hundred documents, swap this for a vector index behind
the same ``retrieve()`` function.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
KB_PATH = DATA_DIR / "knowledge_base.jsonl"

ARABIC_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")
TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


def normalize(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text.lower())
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        text = text.replace(src, dst)
    return text


def tokenize(text: str) -> list[str]:
    tokens = [t for t in TOKEN_RE.findall(normalize(text)) if len(t) > 1]
    # Arabic prefixes: "والكشري" -> also index "كشري"
    expanded: list[str] = []
    for token in tokens:
        expanded.append(token)
        for prefix in ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ك", "ف"):
            if token.startswith(prefix) and len(token) - len(prefix) > 2:
                expanded.append(token[len(prefix) :])
                break
    return expanded


@dataclass(frozen=True)
class Document:
    id: str
    topic: str
    tags: tuple[str, ...]
    question_ar: str
    question_en: str
    answer_ar: str
    answer_en: str
    sources: tuple[dict, ...]

    def answer(self, lang: str) -> str:
        return self.answer_ar if lang == "ar" else self.answer_en

    def question(self, lang: str) -> str:
        return self.question_ar if lang == "ar" else self.question_en


@lru_cache(maxsize=1)
def documents() -> list[Document]:
    docs: list[Document] = []
    with KB_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            docs.append(
                Document(
                    id=row["id"],
                    topic=row["topic"],
                    tags=tuple(row["tags"]),
                    question_ar=row["q_ar"],
                    question_en=row["q_en"],
                    answer_ar=row["a_ar"],
                    answer_en=row["a_en"],
                    sources=tuple(row.get("sources", [])),
                )
            )
    return docs


@lru_cache(maxsize=1)
def _index() -> tuple[list[list[str]], dict[str, int], float]:
    tokenized = [
        tokenize(" ".join([d.question_ar, d.question_en, d.answer_ar, d.answer_en, " ".join(d.tags), d.topic]))
        for d in documents()
    ]
    df: dict[str, int] = {}
    for tokens in tokenized:
        for token in set(tokens):
            df[token] = df.get(token, 0) + 1
    avg_len = sum(len(t) for t in tokenized) / max(len(tokenized), 1)
    return tokenized, df, avg_len


def retrieve(query: str, k: int = 3) -> list[tuple[Document, float]]:
    docs = documents()
    tokenized, df, avg_len = _index()
    n = len(docs)
    q_tokens = tokenize(query)
    if not q_tokens:
        return []

    k1, b = 1.5, 0.75
    scores: list[tuple[float, Document]] = []
    for doc, tokens in zip(docs, tokenized):
        if not tokens:
            continue
        length = len(tokens)
        score = 0.0
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        for token in q_tokens:
            if token not in counts:
                continue
            idf = math.log(1 + (n - df.get(token, 0) + 0.5) / (df.get(token, 0) + 0.5))
            tf = counts[token]
            score += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * length / avg_len))
        if score > 0:
            scores.append((score, doc))

    scores.sort(key=lambda item: -item[0])
    return [(doc, round(score, 3)) for score, doc in scores[:k]]
