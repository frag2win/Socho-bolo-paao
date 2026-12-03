"""Text normalization, tokenization, and lexical canonicalization helpers."""

from __future__ import annotations

import re
import unicodedata

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)

STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "being",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "for",
        "from",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "me",
        "more",
        "most",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "ours",
        "please",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "too",
        "us",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "which",
        "while",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
        "aap",
        "aapka",
        "aapki",
        "accept",
        "available",
        "batao",
        "bataiye",
        "chahiye",
        "hai",
        "hain",
        "hum",
        "ka",
        "ke",
        "ki",
        "ko",
        "kripya",
        "kya",
        "long",
        "many",
        "mein",
        "mera",
        "meri",
        "much",
        "mujhe",
        "take",
        "thoda",
        "where",
        "work",
    }
)

# Canonical forms are applied after light plural stemming, so documents and
# queries converge on the same vocabulary (e.g. "timings" -> "hours").
_CANONICAL: dict[str, str] = {
    "amount": "price",
    "appointment": "appointment",
    "bill": "payment",
    "billing": "payment",
    "book": "appointment",
    "booking": "appointment",
    "cancel": "cancellation",
    "cancellation": "cancellation",
    "card": "payment",
    "cash": "payment",
    "charge": "price",
    "child": "children",
    "close": "hours",
    "closed": "hours",
    "closing": "hours",
    "cost": "price",
    "dentist": "provider",
    "direction": "address",
    "doctor": "provider",
    "fee": "price",
    "hour": "hours",
    "hygienist": "provider",
    "insurance": "insurance",
    "kid": "children",
    "located": "address",
    "location": "address",
    "mediclaim": "insurance",
    "offer": "service",
    "open": "hours",
    "opening": "hours",
    "pay": "payment",
    "payment": "payment",
    "price": "price",
    "procedure": "service",
    "provide": "service",
    "provider": "provider",
    "rate": "price",
    "reschedule": "reschedule",
    "schedule": "hours",
    "service": "service",
    "specialist": "provider",
    "staff": "provider",
    "therapy": "service",
    "time": "hours",
    "timing": "hours",
    "treat": "service",
    "treatment": "service",
    "upi": "payment",
    "when": "hours",
    "who": "provider",
}


def normalize_text(value: str) -> str:
    """Normalize Unicode, case, ampersands, and whitespace."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = normalized.replace("&", " and ")
    return " ".join(normalized.split())


def tokenize(value: str) -> list[str]:
    """Split normalized text into word tokens without dropping stopwords."""
    return [match.group(0) for match in _TOKEN_RE.finditer(normalize_text(value))]


def stem(token: str) -> str:
    """Apply a deliberately small plural stemmer suitable for a curated KB."""
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("s") and not token.endswith("ss") and len(token) > 3:
        return token[:-1]
    return token


def canonical_token(token: str) -> str:
    """Map one token to its shared retrieval vocabulary."""
    stemmed = stem(token)
    return _CANONICAL.get(stemmed, _CANONICAL.get(token, stemmed))


def canonical_tokens(value: str) -> list[str]:
    """Tokenize, drop stopwords, and canonicalize for lexical retrieval."""
    tokens: list[str] = []
    for token in tokenize(value):
        stemmed = stem(token)
        if token in STOPWORDS or stemmed in STOPWORDS:
            continue
        canonical = _CANONICAL.get(stemmed, _CANONICAL.get(token, stemmed))
        if canonical and canonical not in STOPWORDS:
            tokens.append(canonical)
    return tokens


def normalize_key(value: str) -> str:
    """Normalize a name/id/alias for deterministic matching (keeps stopwords)."""
    return " ".join(tokenize(value))
