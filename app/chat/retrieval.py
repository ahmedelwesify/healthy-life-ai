"""Small BM25 retriever over the curated nutrition knowledge base.

No embeddings, no API: 26 hand-written, sourced answers are enough for the
questions this project actually gets, and keyword BM25 is fully explainable. If
the base grows past a few hundred documents, swap this for a vector index behind
the same ``match()`` function.

Three rules keep a short, colloquial question from missing its own note:

* function words are dropped, so "المية بتاعتي كام" is scored as "مياه";
* a small synonym table maps Egyptian spellings onto the word the knowledge base
  already uses (هتمرن -> تمرين). A synonym only helps retrieval find an existing
  note; it never adds a fact;
* a document that carries the query word as one of its own tags, or that is in the
  topic the question is about, gets a boost, and a candidate is only accepted when
  it covers at least half of the question's meaningful words. That second rule is
  what stops a long question from being answered by whichever note happened to
  share one word with it.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
KB_PATH = DATA_DIR / "knowledge_base.jsonl"

ARABIC_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")
# Letters and digits only: the Arabic question mark (U+061F) and the Arabic
# comma sit inside the same Unicode block, and "الدايت؟" must not become a token
# that no note contains.
TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u0621-\u064A\u0660-\u0669]+")

# Words that carry no topic. Dropping them is what makes "المية بتاعتي كام" and
# "مياه" score the same note instead of being diluted by filler.
STOPWORDS = frozenset(
    """
    a an the is are was were do does did i me my you your it its this that these those
    of to for in on at and or but with about from by as be been can could should would
    will what how much many when where which who why today now please tell give show
    want need
    ايه إيه ايش كام كم عايز عاوز عايزه عاوزة محتاج محتاجه هو هي هما في من على عن مع ده دي
    دا دول اللي اللى ولا او أو و لو بس مش ما ان أن انا أنا احنا إحنا هل ليه ليش ازاي إزاي
    امتى فين قد النهارده النهاردة اليوم دلوقتي كمان برضو برضه بقي يعني عشان علشان عندي عندى
    بتاعي بتاعتي ممكن ياريت تمام طيب كل شويه شوية حاجه حاجة زي كده كدا برده
    كويس بحس اني كتير بسرعه سرعه بتحسب تحسب اعرف عارف بتقول اقول بينفع ينفع
    بيفيد يفيد مضر بتضر مينفعش دايت diet
    احسن أحسن افضل أفضل كويس وحش سيء مهم اكتر أكثر جدا قوي اوي أوي
    اكلت أكلت كلت شربت هشرب هكل خدت اخدت
    خير الخير حالك اخبارك أخبارك عامل بخير الحمد لله
    """.split()
)

# Egyptian spellings and everyday synonyms, mapped onto a word the knowledge base
# already uses. Keys are already normalised (see normalize()).
SYNONYMS = {
    # water
    "ميه": "مياه",
    "مياة": "مياه",
    "موية": "مياه",
    "سوائل": "مياه",
    # exercise and training
    "اتمرن": "تمرين",
    "هتمرن": "تمرين",
    "بتمرن": "تمرين",
    "تمرن": "تمرين",
    "جيم": "تمرين",
    "كارديو": "تمرين",
    "نادي": "تمرين",
    "مشي": "تمرين",
    "بمشي": "تمرين",
    "جري": "تمرين",
    "بجري": "تمرين",
    "حديد": "تمرين",
    "workout": "exercise",
    "workouts": "exercise",
    "training": "exercise",
    "gym": "exercise",
    "cardio": "exercise",
    "running": "exercise",
    "walking": "exercise",
    "lifting": "exercise",
    # sleep and hunger
    "بنام": "نوم",
    "نام": "نوم",
    "انام": "نوم",
    "نعسان": "نوم",
    "بجوع": "جوع",
    "جعان": "جوع",
    "جوعان": "جوع",
    # weight
    "اخس": "تخسيس",
    "خسيت": "تخسيس",
    "خساره": "تخسيس",
    "خسرت": "تخسيس",
    "رجيم": "دايت",
    "اوزن": "وزن",
    "اوزاني": "وزن",
    # food words people actually type
    "حلويات": "حلويات",
    "سكريات": "سكريات",
    "نشويات": "نشويات",
    "كارب": "كارب",
    "مكرونه": "مكرونه",
    "رز": "ارز",
    "عيش": "عيش",
    "مكرونة": "مكرونه",
}

# A bare topic word is a request for that topic, not a question.
TOPIC_ALIASES = {
    "dish": ("dish", "dishes", "اطباق", "طبق"),
    "water": ("water", "hydration", "مياه", "سوائل", "ميه"),
    "macros": ("macros", "macro", "ماكروز", "ماكرو"),
    "habits": ("habits", "habit", "عادات", "عاده"),
    "myths": ("myths", "myth", "خرافات", "شائعات"),
    "ramadan": ("ramadan", "رمضان", "صيام"),
    "safety": ("safety", "امان", "سلامه"),
    "weight": ("weight", "وزن"),
}

_ARABIC_PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ك", "ف")


def normalize(text: str) -> str:
    text = ARABIC_DIACRITICS.sub("", text.lower())
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ؤ", "و"), ("ئ", "ي")):
        text = text.replace(src, dst)
    return text


def _canonical(token: str) -> str:
    return SYNONYMS.get(token, token)


def _forms(token: str) -> list[str]:
    """A word and the same word with an Arabic prefix removed ("والكشري" -> "كشري").

    "ال" only needs two letters after it ("الرز" -> "رز"); the one-letter
    conjunctions need three, so "كلام" is left alone.
    """

    forms = [token]
    for prefix in _ARABIC_PREFIXES:
        rest = len(token) - len(prefix)
        if token.startswith(prefix) and (rest >= 2 if prefix in {"ال", "لل"} else rest > 2):
            forms.append(token[len(prefix) :])
            break
    return [_canonical(form) for form in forms]


@lru_cache(maxsize=1)
def _vocabulary() -> frozenset[str]:
    """Every word the knowledge base actually uses, before any prefix stripping.

    Built from the raw words on purpose: the stripped forms are guesses, and a
    guess must not make "فيتامين" look like the word "يتامين".
    """

    words: set[str] = set()
    for doc in documents():
        text = " ".join([doc.question_ar, doc.question_en, doc.answer_ar, doc.answer_en, doc.topic, " ".join(doc.tags)])
        words.update(_canonical(token) for token in TOKEN_RE.findall(normalize(text)) if len(token) > 1)
    return frozenset(words)


def tokenize(text: str) -> list[str]:
    tokens = [t for t in TOKEN_RE.findall(normalize(text)) if len(t) > 1]
    return [form for token in tokens for form in _forms(token)]


def content_tokens(text: str) -> list[str]:
    """The meaningful words of a question, in order, without repeats.

    The prefix-stripped form is preferred ("المية" -> "مياه"), and a word that is
    filler in any of its forms ("بتاعتي", "بتحسب") is dropped entirely.
    """

    seen: set[str] = set()
    out: list[str] = []
    for token in TOKEN_RE.findall(normalize(text)):
        if len(token) < 2:
            continue
        forms = _forms(token)
        # "ومش" and "بس" carry no topic either; the prefix rule above needs three
        # letters left over, so check the one-letter conjunctions here as well.
        if any(form in STOPWORDS for form in forms) or (len(token) > 2 and token[1:] in STOPWORDS):
            continue
        # Take the stripped form only when the knowledge base actually uses it:
        # "فيتامين" must not become "يتامين" because of the "ف" prefix.
        vocabulary = _vocabulary()
        # Take the prefix-stripped form when the knowledge base uses it
        # ("المية" -> "مياه"), and otherwise keep the word as typed, so
        # "فيتامين" never becomes "يتامين" because of its first letter.
        word = forms[-1] if forms[-1] in vocabulary else forms[0]
        if len(word) < 2 or word in seen:
            continue
        seen.add(word)
        out.append(word)
    return out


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


@dataclass(frozen=True)
class Match:
    """One candidate note and why it scored.

    ``coverage`` is the share of the question's meaningful words this note
    actually contains, and ``weight`` is the share of the question's rarity mass
    it contains. Coverage alone counts an everyday word ("مصر" in "ما هو افضل بنك
    في مصر") as half a question; weight asks whether the words a note matched are
    the ones the question was actually about. ``score`` is BM25 plus the tag and topic boosts, used only to
    order notes that cover the same words.
    """

    doc: Document
    score: float
    coverage: float
    focus: float
    matched: tuple[str, ...]
    tag_hits: int
    topic_hit: bool
    weight: float = 0.0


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


def documents_for_topic(topic: str) -> list[Document]:
    return [doc for doc in documents() if doc.topic == topic]


@lru_cache(maxsize=1)
def _index() -> tuple[list[list[str]], dict[str, int], float]:
    tokenized = [
        tokenize(" ".join([d.question_ar, d.question_en, d.answer_ar, d.answer_en, " ".join(d.tags), d.topic]))
        for d in documents()
    ]
    # Stopwords are dropped from the notes too, so the length normalisation
    # compares like with like.
    tokenized = [[t for t in tokens if t not in STOPWORDS] for tokens in tokenized]
    df: dict[str, int] = {}
    for tokens in tokenized:
        for token in set(tokens):
            df[token] = df.get(token, 0) + 1
    avg_len = sum(len(t) for t in tokenized) / max(len(tokenized), 1)
    return tokenized, df, avg_len


def _tag_words(doc: Document) -> set[str]:
    """The document's tags as whole words.

    A tag is a deliberate label ("بروتين" on the protein note), so it is compared
    whole: the supplements note carries "بروتين باودر" and must not answer a plain
    protein question on the strength of that one word.
    """

    return {_canonical(normalize(tag)) for tag in doc.tags}


@lru_cache(maxsize=512)
def match(query: str, k: int = 3) -> list[Match]:
    """Rank the notes for a question, best coverage first."""

    docs = documents()
    tokenized, df, avg_len = _index()
    n = len(docs)
    question = content_tokens(query)
    if not question:
        # A question made only of filler words ("عايز ايه") keeps its raw tokens so
        # it still gets a chance to match something.
        question = list(dict.fromkeys(tokenize(query)))
    if not question:
        return []

    def idf_of(token: str) -> float:
        return math.log(1 + (n - df.get(token, 0) + 0.5) / (df.get(token, 0) + 0.5))

    question_mass = sum(idf_of(token) for token in question) or 1.0

    k1, b = 1.5, 0.75
    matches: list[Match] = []
    for doc, tokens in zip(docs, tokenized):
        if not tokens:
            continue
        counts = Counter(tokens)
        length = len(tokens)
        bm25 = 0.0
        focus = 0.0
        matched: list[str] = []
        for token in question:
            frequency = counts.get(token, 0)
            if not frequency:
                continue
            matched.append(token)
            idf = math.log(1 + (n - df.get(token, 0) + 0.5) / (df.get(token, 0) + 0.5))
            # "focus" is how rare the words this note matched are: between two notes
            # that cover the question equally well, the one holding the unusual word
            # ("ارز" rather than the everyday "دايت") is the one being asked about.
            focus += idf
            bm25 += idf * (frequency * (k1 + 1)) / (frequency + k1 * (1 - b + b * length / avg_len))
        if not matched:
            continue
        tags = _tag_words(doc)
        tag_hits = sum(1 for token in question if token in tags)
        topic_hit = doc.topic in question
        score = bm25 + 2.5 * tag_hits + (1.5 if topic_hit else 0.0)
        matches.append(
            Match(
                doc=doc,
                score=round(score, 3),
                coverage=round(len(matched) / len(question), 3),
                focus=round(focus, 3),
                matched=tuple(matched),
                tag_hits=tag_hits,
                topic_hit=topic_hit,
                weight=round(focus / question_mass, 3),
            )
        )

    matches.sort(key=lambda item: (-item.coverage, -item.focus, -item.score))
    return matches[:k]


def retrieve(query: str, k: int = 3) -> list[tuple[Document, float]]:
    """The notes and their scores, kept for callers that only need the ranking."""

    return [(item.doc, item.score) for item in match(query, k=k)]


def best(
    query: str, min_coverage: float = 0.5, min_score: float = 1.0, min_weight: float = 0.5
) -> Match | None:
    """The note worth answering with, or None when nothing covers the question."""

    for item in match(query, k=3):
        if item.coverage >= min_coverage and item.score >= min_score and item.weight >= min_weight:
            return item
    return None


def topic_for(query: str) -> str | None:
    """The topic a bare topic word asks for ("habits", "العادات"), else None."""

    words = content_tokens(query)
    if len(words) != 1 or len(normalize(query).split()) > 2:
        # "المية بتاعتي كام" is a question about water, not a request for the topic
        # list; only a bare word (or a bare word with "ال") counts here.
        return None
    word = words[0]
    for topic, aliases in TOPIC_ALIASES.items():
        if word == topic or word in {normalize(alias) for alias in aliases}:
            return topic
    return None
