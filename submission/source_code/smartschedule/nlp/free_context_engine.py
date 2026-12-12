"""
Free Lazy-Loaded Context & Negation Helper (`smartschedule.nlp.free_context_engine`, Pattern P12b & P10).

Detects Vietnamese/English negation cues (`không`, `đừng`, `tránh`, `né`, `trừ`, `avoid`, `not in`)
before time-of-day windows (`avoid_windows`), prerequisite ordering phrases (`prerequisite_hint`),
and relative next-week cues (`week_offset_hint`), while keeping solver baseline RAM growth < 350 KB
(`INV-5`: optional `spacy` pipeline is strictly lazy-imported inside a singleton getter).
"""

from __future__ import annotations

import os
import re
import time
from typing import Any, Dict, List, Optional

from smartschedule.nlp.parser_controller import _strip_accents

_WINDOW_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"(?:buoi\s+)?sang|morning", "MORNING"),
    (r"(?:buoi\s+)?chieu|afternoon", "AFTERNOON"),
    (r"(?:buoi\s+)?toi|buoi\s+dem|dem|evening|night", "EVENING"),
)

_NEGATION_CUES = r"(?:khong(?:\s+lam|\s+xep|\s+hoc|\s+muon)?|dung(?:\s+xep|\s+lam)?|tranh|ne|tru|avoid|not\s+in|no)"

_PREREQ_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\bsau\s+khi\s+(?:lam\s+)?(?:xong|hoan\s+thanh)\s+(.+?)(?:\s+(?:thi|moi|roi|truoc|de|cho|va|,|\.)|$)",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bhoan\s+thanh\s+(.+?)\s+truoc(?:\s+roi)?\s+moi\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bxong\s+(.+?)\s+(?:roi\s+)?moi\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:after\s+finishing|depends\s+on)\s+(.+?)(?:\s+(?:then|before|to|,|\.)|$)",
        re.IGNORECASE,
    ),
)

_NEXT_WEEK_RE = re.compile(
    r"\b(?:tuan\s+sau|tuan\s+toi|dau\s+tuan\s+toi|cuoi\s+tuan\s+sau|next\s+week)\b",
    re.IGNORECASE,
)

_SPACY_PIPELINE: Any = None
_SPACY_CHECKED: bool = False


def _get_lazy_spacy_pipeline() -> Any:
    """Lazy-load `spacy` blank pipeline only when explicitly requested via `NL_CONTEXT_BACKEND=free`."""
    global _SPACY_PIPELINE, _SPACY_CHECKED
    if _SPACY_CHECKED:
        return _SPACY_PIPELINE
    _SPACY_CHECKED = True
    try:
        import spacy  # type: ignore

        _SPACY_PIPELINE = spacy.blank("vi")
    except Exception:
        _SPACY_PIPELINE = None
    return _SPACY_PIPELINE


def extract_avoid_windows(prompt: str) -> List[str]:
    """Extract avoided time-of-day windows when preceded by negation cues (Pattern P12b)."""
    norm = _strip_accents(prompt or "").lower()
    if not norm:
        return []
    found: List[str] = []
    for win_pat, win_code in _WINDOW_PATTERNS:
        pat = re.compile(
            rf"\b{_NEGATION_CUES}\b(?:\s+(?:vao|trong|o|luc|buoi))?\s*(?:{win_pat})\b",
            re.IGNORECASE,
        )
        if pat.search(norm) and win_code not in found:
            found.append(win_code)
    return found


def extract_prerequisite_hint(prompt: str) -> Optional[str]:
    """Extract raw prerequisite task phrase when causal ordering is stated (Pattern P10)."""
    raw = str(prompt or "").strip()
    norm = _strip_accents(raw).lower()
    if not norm:
        return None
    for pat in _PREREQ_PATTERNS:
        m = pat.search(norm)
        if m:
            hint = re.sub(r"\s+", " ", (m.group(1) or "")).strip(" ,.;:-")
            if hint and len(hint) >= 2:
                return hint
    return None


def extract_context_free_model(prompt: str, now_day: str = "Monday") -> Dict[str, Any]:
    """
    Lightweight, deterministic/lazy-NLP extraction of negation (`avoid_windows`),
    prerequisite ordering (`prerequisite_hint`), and relative week offset (`week_offset_hint`).
    """
    t0 = time.perf_counter()
    backend = str(os.getenv("NL_CONTEXT_BACKEND") or "auto").strip().lower()
    engine_used = "free_deterministic_rules"
    if backend == "free":
        nlp = _get_lazy_spacy_pipeline()
        if nlp is not None:
            _ = nlp(str(prompt or ""))
            engine_used = "spacy_lazy"

    norm = _strip_accents(prompt or "").lower()
    avoid_windows = extract_avoid_windows(prompt)
    prerequisite_hint = extract_prerequisite_hint(prompt)
    week_offset_hint = 1 if _NEXT_WEEK_RE.search(norm) else 0
    parse_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return {
        "avoid_windows": avoid_windows,
        "prerequisite_hint": prerequisite_hint,
        "week_offset_hint": week_offset_hint,
        "parser_engine_used": engine_used,
        "parse_ms": parse_ms,
        "now_day": now_day,
    }
