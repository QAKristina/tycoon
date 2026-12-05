"""Content rules for AI-written text: kind, fictional, short.

A language model can say anything, so every reasoning string is checked before it
is shown on a projector. The blocklist is deliberately simple and conservative:
the game is fictional and needs no nationalities, ethnic groups, religions,
politics or insults. Anything that trips it is rejected, and the planner's
template text is used instead.
"""

from __future__ import annotations

import re

from app.ai.schemas import MAX_REASONING

# Matched at the start of a word ("serb" also catches "serbian").
BLOCKED_STEMS: tuple[str, ...] = (
    # nationalities / regions / groups - the setting is a fictional university
    "montenegr", "serb", "croat", "bosnia", "albania", "balkan", "sloven", "macedonia",
    "kosov", "russia", "ukrain", "americ", "german", "italian", "turk", "gypsy",
    "jew", "muslim", "christian", "islam", "catholic", "orthodox",
    # politics and real institutions
    "politic", "president", "minister", "government", "election",
    "donja gorica", "eurocc",
    # insults and crude language
    "stupid", "idiot", "moron", "dumb", "ugly", "hate", "kill", "shit", "fuck",
    "bitch", "bastard", "drunk", "racis", "sexis",
)  # fmt: skip
# Matched as whole words only ("hell" must not block "hello").
BLOCKED_WORDS: tuple[str, ...] = ("udg", "roma", "hell", "damn", "crap", "sex", "fat", "die")

_STEMS = "|".join(re.escape(stem) for stem in BLOCKED_STEMS)
_WORDS = "|".join(re.escape(word) for word in BLOCKED_WORDS)
_BLOCKED = re.compile(rf"\b(?:{_STEMS}|(?:{_WORDS})\b)", re.IGNORECASE)
_SPACES = re.compile(r"\s+")
_DAY_PREFIX = re.compile(r"^\s*day\s+\d+\s*[.:,!-]?", re.IGNORECASE)
_NUMBER = re.compile(r"[$€£]|\d[\d,.]{2,}")  # money signs or numbers with 3+ characters


def clean(text: str, limit: int = MAX_REASONING) -> str:
    """Collapse whitespace and cut to ``limit`` characters (on a word boundary)."""
    text = _SPACES.sub(" ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def violation(text: str) -> str | None:
    """Return the offending fragment, or None if the text is acceptable."""
    match = _BLOCKED.search(text)
    return match.group(0) if match else None


def invented_number(text: str) -> str | None:
    """The engine owns the numbers: reasoning may not quote amounts (except "Day 12.")."""
    match = _NUMBER.search(_DAY_PREFIX.sub("", text, count=1))
    return match.group(0) if match else None
