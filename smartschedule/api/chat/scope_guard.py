"""
Scheduling-only Scope Guard (`smartschedule.api.chat.scope_guard`).

The chatbot is a scheduling assistant, not a general chatbot. Enforced in code, for every provider:
  1. Pre-LLM (`is_out_of_scope_request`): clearly off-topic prompts (solve math, write code, translate,
     write poems, general knowledge...) with no scheduling signal are answered with a fixed message and
     0 API calls (also saves Free Tier quota).
  2. Post-LLM (`reply_is_out_of_scope`): if an LLM still answers off-topic content in
     `QUERY_OR_CHAT` / `ASK_CLARIFICATION` (LaTeX, equations, code, or an off-topic prompt answered
     without any scheduling content), the reply is replaced by the same fixed message.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

from smartschedule.nlp.parser_controller import _strip_accents

# Concrete scheduling signals (accent-folded). Any of these keeps the prompt in scope.
_SCHEDULING_RE = re.compile(
    r"\b(?:lich(?!\s*su)|(?:sap\s*)?xep(?!\s*(?:mang|danh\s*sach|array|list|day\s*so|cac\s*so|chuoi|tu\s*dien))|them|viec|cong\s*viec|task|nhiem\s*vu|deadline|han(?:\s*chot)?|nop|"
    # note: "thi" (= thì), "tieng anh", "ngu phap" are excluded on purpose (accent folding collisions)
    r"phut|tieng(?!\s*(?:anh|viet|phap|nhat|han|trung|duc|nga))|gio|\d{1,2}\s*h(?:\d{2})?|\d{1,2}:\d{2}|"
    r"thu\s*(?:[2-7]|hai|ba|tu|nam|sau|bay)|t[2-7]|"
    r"chu\s*nhat|hom\s*nay|ngay\s*mai|toi\s*nay|sang\s*mai|chieu\s*nay|chieu\s*mai|toi\s*mai|ngay\s*kia|cuoi\s*tuan|tuan|ranh|nhac|hoan\s*thanh|"
    r"xong|xoa|huy|doi|chuyen|uu\s*tien|ngu(?!\s*(?:phap|van|am))|an\s*(?:trua|toi|sang)|on\s*(?:tap|thi|bai)|"
    r"lam\s*bai|bai\s*tap|do\s*an|du\s*an|lab|kiem\s*tra|lich\s*thi|thi\s*(?:cuoi|giua)\s*ky|hop|gym|"
    r"bao\s*cao|thuyet\s*trinh|slide|di\s*boi|chay\s*bo|tap\s*the\s*duc|chia\s*nho|tranh\s*buoi|dung\s*xep|bo\s*khoa|dot\s*xuat|ket\s*viec|can\s*lam|"
    r"thoi\s*quen|nhip\s*sinh\s*hoc|nang\s*luong|"
    r"ke\s*hoach|plan|schedule)\b",
    re.IGNORECASE,
)

# Strong off-topic signals (accent-folded prompt).
_OFFTOPIC_RES = (
    # math / equations
    re.compile(r"[a-z0-9)\]]\s*[\^²³]\s*\d|\b(?:giai|tinh|rut\s*gon|chung\s*minh)\b[^\n]*[=+\-*/^]", re.I),
    re.compile(
        r"\b(?:phuong\s*trinh|bat\s*phuong\s*trinh|tich\s*phan|dao\s*ham|nguyen\s*ham|ma\s*tran|logarit|"
        r"gioi\s*han|can\s*bac|luong\s*giac|dinh\s*thuc|xac\s*suat\s*cua)\b",
        re.I,
    ),
    re.compile(r"\b\d+\s*[+\-*/x]\s*\d+\s*(?:=|bang\s*(?:bao\s*nhieu|may))", re.I),
    # code
    re.compile(
        r"```|\bdef\s+\w+\s*\(|#include|console\.log|\b(?:viet|sua|debug|giai\s*thich)\s+(?:code|ham|chuong\s*trinh|"
        r"doan\s*code|thuat\s*toan)|\bcode\s+(?:python|java|c\+\+|c#|js|javascript)\b|\bsql\s+query\b",
        re.I,
    ),
    # translation / creative writing
    re.compile(
        r"\bdich\s+(?:sang|ra|cau|doan|bai|giup)|\btranslate\b|\b(?:viet|soan|lam|sang\s*tac)\s+(?:mot\s+)?"
        r"(?:bai\s*van|bai\s*tho|tho|truyen|bai\s*hat|loi\s*bai\s*hat)|\bke\s+(?:chuyen|truyen)|\btruyen\s*cuoi\b",
        re.I,
    ),
    # general knowledge / news / misc
    re.compile(
        r"(?<!ban )\bla\s+ai\b|\bthu\s*do\s+(?:cua|nuoc)|\bthoi\s*tiet\b|\btin\s*tuc\b|\bgia\s+(?:vang|xang|bitcoin|"
        r"co\s*phieu|usd)\b|\bty\s*gia\b|\bbong\s*da\b|\bxo\s*so\b|\bcong\s*thuc\s+nau|\bnau\s+mon\b|"
        r"\b(?:ai\s+la|nguoi\s+nao)\s+(?:nguoi\s+)?(?:phat\s*minh|sang\s*lap|tong\s*thong)",
        re.I,
    ),
)

# Off-topic content markers inside an LLM reply (raw text, accents kept).
_REPLY_MARKERS_RE = re.compile(
    r"\$[^$\n]{1,120}\$|\\(?:frac|sqrt|Rightarrow|rightarrow|pm|times|cdot|int|sum|alpha|beta|left|right|le|ge)\b|"
    r"```|\bdef\s+\w+\s*\(|(?m:^\s*(?:from\s+[a-zA-Z_]\w*\s+)?import\s+[a-zA-Z_]\w*(?:\s|$))|console\.log|[a-zA-Z]\s*\^\s*\d|\bx\s*=\s*[-±]?\s*\d",
)

OUT_OF_SCOPE_REPLY_VI = (
    "Mình chỉ hỗ trợ sắp xếp và xem lịch. "
    "Nếu đây là việc cần làm, bạn nhắn kèm thời lượng hoặc hạn chót nhé (VD: *\"Làm bài tập Toán 1 tiếng trước Thứ 5\"*)."
)
OUT_OF_SCOPE_CHIPS: List[Dict[str, str]] = [
    {"label": "📅 Hôm nay có lịch gì?", "prompt": "Hôm nay có lịch gì?"},
    {"label": "📚 Làm bài tập 1 tiếng trước Thứ 6", "prompt": "Làm bài tập 1 tiếng trước Thứ 6"},
]


def _fold(text: str) -> str:
    return _strip_accents(str(text or "")).lower()


def has_scheduling_signal(text: str) -> bool:
    return bool(_SCHEDULING_RE.search(_fold(text)))


def has_offtopic_signal(text: str) -> bool:
    folded = _fold(text)
    return any(rx.search(folded) for rx in _OFFTOPIC_RES)


def is_out_of_scope_request(prompt: str, *, mode_hint: str = "AUTO", has_attachments: bool = False) -> bool:
    """Clearly off-topic prompt with no scheduling signal (decided before any LLM call)."""
    if has_attachments or str(mode_hint or "AUTO").upper() not in ("", "AUTO"):
        return False
    if not str(prompt or "").strip():
        return False
    return has_offtopic_signal(prompt) and not has_scheduling_signal(prompt)


def reply_is_out_of_scope(reply_vi: str, prompt: str) -> bool:
    """LLM answered off-topic content (math/code markers, or off-topic prompt answered without scheduling)."""
    reply = str(reply_vi or "")
    if not reply.strip():
        return False
    if _REPLY_MARKERS_RE.search(reply):
        return True
    return has_offtopic_signal(prompt) and not has_scheduling_signal(reply)


def build_out_of_scope_response(
    *,
    profile: Any,
    tasks_raw: List[Dict[str, Any]],
    pinned_raw: List[Dict[str, Any]],
    t0: float,
    pending_draft: Optional[Dict[str, Any]] = None,
    post_actions: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    return {
        "status": "ANSWERED",
        "intent": "QUERY_SCHEDULE",
        "reply_vi": OUT_OF_SCOPE_REPLY_VI,
        "out_of_scope": True,
        "pending_draft": pending_draft,
        "missing_fields": [],
        "quick_chips": [dict(c) for c in OUT_OF_SCOPE_CHIPS],
        "post_actions": list(post_actions or []),
        "updated_commitments": profile.model_dump(mode="json"),
        "updated_tasks": tasks_raw,
        "updated_pinned_blocks": pinned_raw,
        "execution_time_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
