"""
Logical Syllabus & Assignment Attachment Compiler (`doc_attachment_parser.py`, Pattern P14a).

Extracts structured milestones, grade weights, cognitive-load estimates, sequential
dependency hints (`depends_on_prev`), and realistic duration lower bounds from
`.pdf`, `.md`, and `.txt` assignment/syllabus attachments.

Architectural compliance (`INV-5` Memory Budget):
  - Optional PDF libraries (`pypdf`, `docling`) are strictly lazy-imported inside
    function scope with a pure-Python stdlib fallback so baseline import RAM delta is ~0 KB.
  - Enforces a hard `<= 20 MB` attachment size guardrail.
"""

from __future__ import annotations

import base64
from collections import OrderedDict
import copy
import hashlib
import io
import json
import math
import os
import re
import tempfile
import unicodedata
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from smartschedule.core.models import GRADE_WEIGHT_TO_PRIORITY
from smartschedule.core.utils import round_up_to_15

MAX_ATTACHMENT_BYTES: int = 20 * 1024 * 1024  # 20 MB hard cap
_MAX_DECOMPOSE_CACHE: int = 32
_DECOMPOSE_CACHE: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()

_SCANNED_PDF_WARNING_VI = (
    "File PDF này ở dạng ảnh chụp/scan (không có chữ chọn được). "
    "Bạn hãy tải bản PDF có chữ hoặc dán nhanh phần yêu cầu vào khung chat nhé!"
)

_MILESTONE_HEADING_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:[-*•]\s*)?"
    r"(?:\*{0,2})"
    r"(?:(?:Part|Phan|Phần|Section|Muc|Mục|Task|Bai(?:\s+tap)?|Bài(?:\s+tập)?|"
    r"Problem|Question|Cau(?:\s+hoi)?|Câu(?:\s+hỏi)?|Step|Buoc|Bước|"
    r"Milestone|Phase|Stage|Giai\s*doan|Giai\s*đoạn|Requirement|Yeu\s*cau|Yêu\s*cầu)\s*"
    r"(?:[0-9]+|[IVX]+|[A-Z])(?:\.[0-9]+)?\b"
    r"|(?:[0-9]{1,2})[.)]\s+(?=\S))"
    r"[:\-–—.)\s*]*(.+)$",
    re.IGNORECASE,
)

_NUMBERED_PREFIX_RE = re.compile(
    r"^\s*(?:#{1,4}\s*)?(?:[-*•]\s*)?\*{0,2}"
    r"((?:Part|Phan|Phần|Section|Muc|Mục|Task|Bai(?:\s+tap)?|Bài(?:\s+tập)?|"
    r"Problem|Question|Cau(?:\s+hoi)?|Câu(?:\s+hỏi)?|Step|Buoc|Bước|"
    r"Milestone|Phase|Stage|Giai\s*doan|Giai\s*đoạn|Requirement|Yeu\s*cau|Yêu\s*cầu)\s*"
    r"(?:[0-9]+|[IVX]+|[A-Z])(?:\.[0-9]+)?|[0-9]{1,2}[.)])\s*[:\-–—.)\s*]*",
    re.IGNORECASE,
)

_SKIP_SECTION_RE = re.compile(
    r"^(?:overview|introduction|background|submission(?:\s+guidelines?)?|"
    r"academic\s+integrity|plagiarism|late\s+(?:submission|policy)|references|bibliography|grading\s+rubric|notes?|"
    r"tong\s*quan|gioi\s*thieu|quy\s*dinh\s*(?:nop\s*bai|hoc\s*vu)|dao\s*duc\s*hoc\s*thuat|tai\s*lieu\s*tham\s*khao)$",
    re.IGNORECASE,
)

_BOILERPLATE_HEADING_RE = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:academic\s+integrity|plagiarism(?:\s+policy)?|late\s+(?:submission|penalty|policy)|"
    r"submission\s+guidelines?|references|bibliography|marking\s+scale|"
    r"quy\s*dinh\s*(?:nop\s*bai|hoc\s*vu|chong\s*dao\s*van)|dao\s*duc\s*hoc\s*thuat|tai\s*lieu\s*tham\s*khao)\b",
    re.IGNORECASE,
)

_MD_HEADING_RE = re.compile(r"^\s*#{2,4}\s+(.+?)\s*$")
_BULLET_CHECKBOX_RE = re.compile(r"^\s*[-*•+]\s*(?:\[(?P<chk>[ xX])\]\s*)?(?P<body>.+?)\s*$")
_TIME_HHMM_RE = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
_ISO_DATE_RE = re.compile(r"\b(20\d{2})-(0?[1-9]|1[0-2])-(0?[1-9]|[12]\d|3[01])\b")
_DMY_DATE_RE = re.compile(r"\b(0?[1-9]|[12]\d|3[01])[/\-](0?[1-9]|1[0-2])(?:[/\-](20\d{2}))?\b")
_DEADLINE_LINE_CUE_RE = re.compile(
    r"\b(?:deadline|due(?:\s*date)?|han(?:\s*chot|\s*nop)?|hạn(?:\s*chót|\s*nộp)?|nop\s*bai|nộp\s*bài|truoc|trước)\b",
    re.IGNORECASE,
)

_COURSE_WEIGHT_RE = re.compile(
    r"(?:worth|counts?\s+for|chiem|chiếm|trong\s*so|trọng\s*số)\s*(?:about\s*)?"
    r"(100|[1-9]\d?)\s*%\s*(?:of\s+(?:final\s+)?grade|diem|điểm)?",
    re.IGNORECASE,
)

_PCT_RE = re.compile(r"\b(100|[1-9]\d?)\s*(?:%|(?:percent|phần\s*trăm)\b)", re.IGNORECASE)
_PTS_RE = re.compile(r"\b(100|[1-9]\d?)\s*(?:pts|points?|diem|điểm)\b", re.IGNORECASE)
_TEN_SCALE_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*/\s*10\s*(?:pts|points?|diem|điểm)?\b", re.IGNORECASE)

_EXPLICIT_HOURS_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h|tieng|tiếng|gio|giờ)\b",
    re.IGNORECASE,
)
_EXPLICIT_MINUTES_RE = re.compile(
    r"\b(\d{1,3})\s*(?:minutes?|mins?|min|phut|phút|p)\b",
    re.IGNORECASE,
)

_DEEP_KEYWORDS_RE = re.compile(
    r"\b(?:implement|code|coding|program|algorithm|prove|proof|derive|optimize|"
    r"solver|simulate|simulation|architecture|parser|compiler|backend|database|dag|"
    r"graph|dynamic\s+programming|backtracking|alns|cuda|kernel|malloc|virtual\s+memory|"
    r"concurrency|multithreading|deadlock|semaphore|mutex|syscall|system\s+call|shell|"
    r"assembly|pointer|cache\s+coherence|fork|exec|pipe|signal|"
    r"advanced|challenging|difficult|hard|"
    r"lap\s*trinh|lập\s*trình|cai\s*dat|cài\s*đặt|thuat\s*toan|thuật\s*toán|"
    r"chung\s*minh|chứng\s*minh|toi\s*uu|tối\s*ưu|mo\s*phong|mô\s*phỏng|nang\s*cao|nâng\s*cao)\b"
    r"|\.(?:py|cpp|c|java|ts|js|rs|go)\b",
    re.IGNORECASE,
)

_LIGHT_KEYWORDS_RE = re.compile(
    r"\b(?:install|setup|set\s+up|configure|read|reading|skim|zip|package|submit|"
    r"upload|format|checklist|doc|intro|introduction|overview|basic|basics|warm[\-\s]?up|"
    r"fundamental|fundamentals|recall|terminology|definition|multiple[\-\s]?choice|"
    r"đọc|nộp\s*bài|nop\s*bai|đóng\s*gói|dong\s*goi|co\s*ban|cơ\s*bản|khai\s*niem|khái\s*niệm|"
    r"cài\s*môi\s*trường|cai\s*moi\s*truong)\b",
    re.IGNORECASE,
)

_MEDIUM_KEYWORDS_RE = re.compile(
    r"\b(?:test|testing|unit\s*test|benchmark|evaluate|evaluation|analyze|analysis|"
    r"report|summary|slide|slides|diagram|chart|compare|verify|verification|"
    r"kiem\s*thu|kiểm\s*thử|danh\s*gia|đánh\s*giá|bao\s*cao|báo\s*cáo|"
    r"phan\s*tich|phân\s*tích|thuyet\s*trinh|thuyết\s*trình)\b",
    re.IGNORECASE,
)

_DEPENDENCY_CUES_RE = re.compile(
    r"\b(?:after|once|based\s+on|built?\s+on|from\s+(?:part|step|task|phase|section)|"
    r"using\s+(?:the\s+)?(?:output|result|results|part|step)|integrate|integrating|"
    r"following|then|finally|requires?\s+(?:part|step|task)|depends?\s+on|"
    r"sau\s*khi|dua\s*tren|dựa\s*trên|tu\s*(?:phan|phần|bai|bài|buoc|bước)|"
    r"tich\s*hop|tích\s*hợp|tiep\s*theo|tiếp\s*theo|cuoi\s*cung|cuối\s*cùng)\b",
    re.IGNORECASE,
)

_SEQUENTIAL_STAGE_RE = re.compile(
    r"^\s*(?:step|buoc|bước|phase|stage|giai\s*doan|giai\s*đoạn)\b",
    re.IGNORECASE,
)

_VERIFICATION_AFTER_BUILD_RE = re.compile(
    r"\b(?:test|testing|unit\s*test|benchmark|evaluate|evaluation|final\s+report|"
    r"integration|verify|verification|kiểm\s*thử|kiem\s*thu|đánh\s*giá|báo\s*cáo\s*tổng\s*kết)\b",
    re.IGNORECASE,
)


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "D")


def _weight_to_priority(weight_pct: Optional[int]) -> int:
    if weight_pct is None or weight_pct <= 0:
        return GRADE_WEIGHT_TO_PRIORITY["none"]
    if weight_pct >= 30:
        return GRADE_WEIGHT_TO_PRIORITY["30+"]
    if weight_pct >= 20:
        return GRADE_WEIGHT_TO_PRIORITY["20-29"]
    if weight_pct >= 10:
        return GRADE_WEIGHT_TO_PRIORITY["10-19"]
    return GRADE_WEIGHT_TO_PRIORITY["<10"]


def _decode_raw_bytes_or_text(filename: str, raw_bytes_or_text: bytes | str) -> Tuple[bytes, Optional[str]]:
    """
    Validate <= 20 MB cap and normalize either raw bytes, data-URI base64,
    or plain text into `(raw_bytes, decoded_text_if_plain)`.
    """
    if isinstance(raw_bytes_or_text, (bytes, bytearray)):
        raw_bytes = bytes(raw_bytes_or_text)
        if len(raw_bytes) > MAX_ATTACHMENT_BYTES:
            raise ValueError(
                f"Attachment '{filename}' exceeds maximum allowed size of 20 MB ({len(raw_bytes)} bytes)."
            )
        return raw_bytes, None

    if isinstance(raw_bytes_or_text, str):
        text_val = raw_bytes_or_text
        raw_utf8 = text_val.encode("utf-8", errors="ignore")
        if len(raw_utf8) > MAX_ATTACHMENT_BYTES:
            raise ValueError(
                f"Attachment '{filename}' exceeds maximum allowed size of 20 MB ({len(raw_utf8)} bytes)."
            )

        stripped = text_val.strip()
        if stripped.startswith("data:") and ";base64," in stripped[:128]:
            b64_payload = stripped.split(";base64,", 1)[1].strip()
            try:
                decoded = base64.b64decode(b64_payload, validate=False)
                if len(decoded) > MAX_ATTACHMENT_BYTES:
                    raise ValueError(f"Decoded attachment '{filename}' exceeds 20 MB limit.")
                return decoded, None
            except ValueError:
                raise
            except Exception:
                pass

        if str(filename or "").lower().endswith(".pdf") and stripped.startswith("JVBERi0"):
            try:
                decoded = base64.b64decode(stripped, validate=False)
                if len(decoded) > MAX_ATTACHMENT_BYTES:
                    raise ValueError(f"Decoded attachment '{filename}' exceeds 20 MB limit.")
                return decoded, None
            except ValueError:
                raise
            except Exception:
                pass

        return raw_utf8, text_val

    raise TypeError(f"Unsupported attachment payload type: {type(raw_bytes_or_text).__name__}")


def _unescape_pdf_literal(raw_literal: bytes) -> str:
    """Decode PDF string literal bytes inside `(...)`, handling common escape sequences."""
    out = bytearray()
    i = 0
    n = len(raw_literal)
    while i < n:
        ch = raw_literal[i]
        if ch == 0x5C and i + 1 < n:  # backslash
            nxt = raw_literal[i + 1]
            if nxt == ord("n"):
                out.append(0x0A)
                i += 2
                continue
            if nxt == ord("r"):
                out.append(0x0D)
                i += 2
                continue
            if nxt == ord("t"):
                out.append(0x09)
                i += 2
                continue
            if nxt in (ord("("), ord(")"), ord("\\")):
                out.append(nxt)
                i += 2
                continue
            if ord("0") <= nxt <= ord("7"):
                oct_digits = raw_literal[i + 1 : i + 4]
                m = re.match(rb"[0-7]{1,3}", oct_digits)
                if m:
                    out.append(int(m.group(0), 8) & 0xFF)
                    i += 1 + len(m.group(0))
                    continue
        out.append(ch)
        i += 1
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return out.decode("latin-1", errors="ignore")


def _extract_balanced_pdf_literals(inner: bytes) -> List[str]:
    """Extract PDF text lines from `BT ... ET` block, breaking lines on `Td`/`TD`/`T*` positioning."""
    lines: List[str] = []
    current_parts: List[str] = []
    n = len(inner)
    i = 0
    while i < n:
        if inner[i] == 0x28:  # '('
            depth = 1
            j = i + 1
            buf = bytearray()
            while j < n and depth > 0:
                ch = inner[j]
                if ch == 0x5C and j + 1 < n:
                    buf.append(ch)
                    buf.append(inner[j + 1])
                    j += 2
                    continue
                if ch == 0x28:
                    depth += 1
                    buf.append(ch)
                elif ch == 0x29:
                    depth -= 1
                    if depth > 0:
                        buf.append(ch)
                else:
                    buf.append(ch)
                j += 1
            decoded = _unescape_pdf_literal(bytes(buf)).strip()
            if decoded:
                current_parts.append(decoded)
            i = j
        elif inner[i : i + 2] in (b"Td", b"TD", b"T*") and (i == 0 or inner[i - 1 : i] in (b" ", b"\n", b"\r", b"\t")):
            if current_parts:
                lines.append(" ".join(current_parts))
                current_parts = []
            i += 2
        else:
            i += 1
    if current_parts:
        lines.append(" ".join(current_parts))
    return lines


def _extract_pdf_text_stdlib_fallback(raw_bytes: bytes, *, allow_raw_lines: bool = True) -> str:
    """
    Pure-Python stdlib PDF text stream fallback when `pypdf`/`docling` are absent.
    Decompresses FlateDecode streams and extracts text literals from `BT ... ET` blocks.
    """
    stream_chunks: List[bytes] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\n?endstream", raw_bytes, re.DOTALL):
        stream_data = m.group(1)
        try:
            stream_chunks.append(zlib.decompress(stream_data))
        except Exception:
            stream_chunks.append(stream_data)

    chunks = stream_chunks if stream_chunks else [raw_bytes]

    extracted_lines: List[str] = []
    for blob_bytes in chunks:
        for bt_block in re.finditer(rb"BT(.*?)ET", blob_bytes, re.DOTALL):
            extracted_lines.extend(_extract_balanced_pdf_literals(bt_block.group(1)))

    if extracted_lines:
        return "\n".join(extracted_lines)

    if not allow_raw_lines:
        return ""

    # Final fallback for uncompressed plain-text embedded PDFs
    printable = [
        line.strip()
        for line in raw_bytes.decode("utf-8", errors="ignore").splitlines()
        if line.strip()
        and not line.lstrip().startswith(("%PDF", "obj", "endobj", "xref", "trailer", "startxref", "<<", ">>", "/Type", "/Pages", "/Kids", "/Count", "/MediaBox", "/Resources", "stream", "endstream"))
        and not re.match(r"^\d+\s+\d+\s+obj\b", line.lstrip())
    ]
    return "\n".join(printable)


def _extract_pdf_text_with_meta(raw_bytes: bytes) -> Tuple[str, int]:
    """
    Extract text from PDF bytes using lazy-loaded `pypdf` -> `docling` -> pure stdlib fallback.
    Returns `(extracted_text, page_count)`. All optional third-party imports stay inside function scope (`INV-5`).
    """
    page_count = 0
    # 1. Lazy pypdf
    try:
        import pypdf  # type: ignore

        reader = pypdf.PdfReader(io.BytesIO(raw_bytes))
        page_count = len(reader.pages)
        pages = [page.extract_text() or "" for page in reader.pages]
        joined = "\n".join(p for p in pages if p.strip()).strip()
        if joined:
            return joined, page_count
    except Exception:
        pass

    # 2. Lazy docling (optional)
    try:
        from docling.document_converter import DocumentConverter  # type: ignore

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(raw_bytes)
            tmp_path = tmp.name
        try:
            converter = DocumentConverter()
            result = converter.convert(tmp_path)
            doc_text = result.document.export_to_markdown()
            if doc_text and doc_text.strip():
                return doc_text.strip(), max(1, page_count)
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    except Exception:
        pass

    # 3. Pure-Python stdlib fallback (skip raw object-header scraping if pypdf already parsed pages)
    return _extract_pdf_text_stdlib_fallback(raw_bytes, allow_raw_lines=(page_count == 0)), page_count


def _extract_pdf_text(raw_bytes: bytes) -> str:
    text, _ = _extract_pdf_text_with_meta(raw_bytes)
    return text


def _decode_text_bytes(raw_bytes: bytes) -> str:
    if b"\x00" in raw_bytes[:512]:
        try:
            return raw_bytes.decode("utf-16")
        except UnicodeDecodeError:
            pass
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return raw_bytes.decode("utf-16")
        except UnicodeDecodeError:
            return raw_bytes.decode("latin-1", errors="replace")


def extract_attachment_text_with_meta(filename: str, raw_bytes_or_text: bytes | str) -> Dict[str, Any]:
    """Extract clean text and metadata (`page_count`, `is_scanned_pdf`, `warning_vi`) from `.pdf`/`.md`/`.txt`."""
    raw_bytes, direct_text = _decode_raw_bytes_or_text(filename, raw_bytes_or_text)
    is_pdf = raw_bytes.lstrip().startswith(b"%PDF") or (
        direct_text is None and str(filename or "").lower().endswith(".pdf")
    )
    page_count = 0
    if is_pdf:
        text, page_count = _extract_pdf_text_with_meta(raw_bytes)
    elif direct_text is not None:
        text = direct_text
    else:
        text = _decode_text_bytes(raw_bytes)

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    is_scanned_pdf = False
    warning_vi = ""

    if is_pdf:
        words = re.findall(r"[A-Za-zÀ-ỹ]{2,}", normalized) if normalized else []
        clean_chars = re.findall(r"[A-Za-zÀ-ỹ0-9\s.,:;!?()\-_/%+\n]", normalized) if normalized else []
        ratio = len(clean_chars) / float(max(1, len(normalized))) if normalized else 0.0
        if not normalized or len(words) < 3 or ratio < 0.55:
            normalized = ""
            if page_count >= 1:
                is_scanned_pdf = True
                warning_vi = _SCANNED_PDF_WARNING_VI

    return {
        "text": normalized,
        "is_pdf": is_pdf,
        "page_count": page_count,
        "is_scanned_pdf": is_scanned_pdf,
        "warning_vi": warning_vi,
    }


def _extract_text_payload(filename: str, raw_bytes_or_text: bytes | str) -> str:
    return str(extract_attachment_text_with_meta(filename, raw_bytes_or_text).get("text") or "")


def _extract_weight_pct(text: str) -> Optional[int]:
    m_pct = _PCT_RE.search(text)
    if m_pct:
        val = int(m_pct.group(1))
        if 1 <= val <= 100:
            return val
    m_pts = _PTS_RE.search(text)
    if m_pts:
        val = int(m_pts.group(1))
        if 1 <= val <= 100:
            return val
    m_ten = _TEN_SCALE_RE.search(text)
    if m_ten:
        val = int(round(float(m_ten.group(1)) * 10.0))
        if 1 <= val <= 100:
            return val
    return None


_NON_WORK_DURATION_RE = re.compile(
    r"(?:(?:thuyết\s*trình|thuyet\s*trinh|presentation|demo|video|pitch|hỏi\s*đáp|hoi\s*dap|q&a|recording)"
    r"\s*(?:trong\s*)?\d+(?:[.,]\d+)?\s*(?:hours?|hrs?|h|tiếng|tieng|giờ|gio|minutes?|mins?|min|phút|phut|p)\b"
    r"|\b\d+(?:[.,]\d+)?[-\s]*(?:hours?|hrs?|hr|minutes?|mins?|min|phút|phut|tiếng|tieng|giờ|gio)"
    r"\s*(?:presentation|demo|video|pitch|q&a|thuyết\s*trình|thuyet\s*trinh|hỏi\s*đáp|hoi\s*dap)\b)",
    re.IGNORECASE,
)
_EFFORT_CUE_RE = re.compile(
    r"\b(?:ước\s*lượng|uoc\s*luong|dự\s*kiến|du\s*kien|tốn|ton|mất|mat|cần|can|estimated?|takes?|effort)\b",
    re.IGNORECASE,
)


def _extract_explicit_duration_min(text: str) -> Optional[int]:
    filtered_text = _NON_WORK_DURATION_RE.sub(" ", text or "")
    total_min = 0.0
    matched = False
    for m_hr in _EXPLICIT_HOURS_RE.finditer(filtered_text):
        total_min += float(m_hr.group(1)) * 60.0
        matched = True
    for m_min in _EXPLICIT_MINUTES_RE.finditer(filtered_text):
        total_min += float(m_min.group(1))
        matched = True
    if not matched or total_min <= 0:
        return None
    if total_min < 15 and not _EFFORT_CUE_RE.search(filtered_text):
        return None
    return max(15, round_up_to_15(int(math.ceil(total_min))))


def _infer_cognitive_load(text: str) -> int:
    if _DEEP_KEYWORDS_RE.search(text):
        return 3
    if _LIGHT_KEYWORDS_RE.search(text) and not _MEDIUM_KEYWORDS_RE.search(text):
        return 1
    return 2


_EXAM_NON_QUIZ_EXCLUSION_RE = re.compile(
    r"\b(?:project|do\s*an|capstone|syllabus|assignment|lab\d*|thuc\s*hanh|bao\s*cao)\b",
    re.IGNORECASE,
)
_EXAM_NAME_OR_TITLE_RE = re.compile(
    r"\b(?:test|exam|quiz|mock|midterm|final|de\s*(?:thi|kiem\s*tra|luyen|so)|bai\s*(?:test|kiem\s*tra|thi))\b",
    re.IGNORECASE,
)
_EXAM_HEADER_DURATION_RE = re.compile(
    r"\b(?:thoi\s*gian(?:\s*lam\s*bai)?|time(?:\s*limit|\s*allowed)?|exam\s*duration|duration)\s*"
    r"[:\-–=]?\s*(\d+(?:[.,]\d+)?)\s*(phut|p|mins?|minutes?|tieng|gio|h|hours?|hrs?)\b",
    re.IGNORECASE,
)
_QUESTION_PREFIX_RE = re.compile(r"^(?:question|cau(?:\s*hoi)?|problem)\b", re.IGNORECASE)


def _extract_exam_header_duration_min(extracted_text: str) -> Optional[int]:
    head_lines = "\n".join(str(extracted_text or "").splitlines()[:15])
    folded = _strip_accents(head_lines).lower()
    m = _EXAM_HEADER_DURATION_RE.search(folded)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2).lower()
    mins = int(round(val * 60.0)) if unit.startswith(("t", "g", "h")) else int(round(val))
    if 15 <= mins <= 240:
        return round_up_to_15(mins)
    return None


def _is_exam_or_quiz_paper(safe_name: str, extracted_text: str, sections: List[Tuple[str, str, str]]) -> bool:
    stem = _strip_accents(Path(str(safe_name or "")).stem.replace("_", " ").replace("-", " ")).lower()
    head = _strip_accents("\n".join(str(extracted_text or "").splitlines()[:8])).lower()
    if _EXAM_NON_QUIZ_EXCLUSION_RE.search(stem) or _EXAM_NON_QUIZ_EXCLUSION_RE.search(head):
        return False
    if _EXAM_NAME_OR_TITLE_RE.search(stem) or _EXAM_NAME_OR_TITLE_RE.search(head):
        return True
    q_count = sum(1 for pref, _, _ in sections if _QUESTION_PREFIX_RE.match(_strip_accents(pref or "").strip()))
    return q_count >= 3


def _infer_filename_difficulty_hint(safe_name: str) -> Optional[int]:
    stem = _strip_accents(Path(str(safe_name or "")).stem.replace("_", " ").replace("-", " ")).lower()
    if re.search(r"\b(?:hard|advanced|edge\s*case|challenging|kho|nang\s*cao)\b", stem):
        return 3
    if re.search(r"\b(?:medium|intermediate|vua|trung\s*binh)\b", stem):
        return 2
    if re.search(r"\b(?:easy|basic|basics|intro|warm\s*up|de|co\s*ban)\b", stem):
        return 1
    return None


def _estimate_milestone_minutes(
    body_text: str,
    cognitive_load: int,
    weight_pct: Optional[int],
    *,
    is_exam_paper: bool = False,
) -> int:
    explicit = _extract_explicit_duration_min(body_text)
    if explicit is not None:
        return explicit
    if is_exam_paper:
        exam_base = {1: 15, 2: 20, 3: 30}
        return exam_base.get(cognitive_load, 20)
    base_by_load = {1: 30, 2: 60, 3: 75}
    est = base_by_load.get(cognitive_load, 60)
    if weight_pct is not None:
        if weight_pct >= 40:
            est += 30
        elif weight_pct >= 25:
            est += 15
        elif weight_pct < 10:
            est -= 15
    return max(15, round_up_to_15(est))


def _clean_milestone_title(raw_line: str) -> str:
    cleaned = raw_line.strip()
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned)
    cleaned = re.sub(r"^[-*•]\s*", "", cleaned)
    cleaned = cleaned.replace("**", "").replace("__", "").strip()
    cleaned = re.sub(r"\s*[\(\[]\s*\d+(?:\.\d+)?\s*(?:%|pts|points?|điểm|diem)\s*[\)\]]\s*", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+([:.,;])", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" :-–—")
    if len(cleaned) > 110:
        cleaned = cleaned[:107].rstrip() + "..."
    return cleaned


def _segment_milestones(extracted_text: str, filename: str) -> List[Tuple[str, str, str]]:
    """
    Segment extracted document text into `(prefix_token, title, full_section_text)` tuples.
    Filters out purely administrative sections when real assignment parts exist.
    """
    lines = extracted_text.splitlines()
    candidates: List[Tuple[int, str, str]] = []
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if _MILESTONE_HEADING_RE.match(stripped):
            m_prefix = _NUMBERED_PREFIX_RE.match(stripped)
            prefix = m_prefix.group(1).strip() if m_prefix else ""
            title = _clean_milestone_title(stripped)
            if title:
                candidates.append((idx, prefix, title))

    sections: List[Tuple[str, str, str]] = []
    if candidates:
        for pos, (start_idx, prefix, title) in enumerate(candidates):
            end_idx = candidates[pos + 1][0] if pos + 1 < len(candidates) else len(lines)
            body = "\n".join(lines[start_idx:end_idx]).strip()
            sections.append((prefix, title, body))

        filtered = [
            sec
            for sec in sections
            if not _SKIP_SECTION_RE.match(_strip_accents(sec[1]).strip())
        ]
        if filtered:
            return filtered
        return sections

    # Priority 2: Unnumbered Markdown headings (`## ...` / `### ...` / `#### ...`)
    md_candidates: List[Tuple[int, str, str]] = []
    for idx, line in enumerate(lines):
        m_md = _MD_HEADING_RE.match(line.strip())
        if not m_md:
            continue
        title = _clean_milestone_title(m_md.group(1))
        if not title or _SKIP_SECTION_RE.match(_strip_accents(title).strip()) or _BOILERPLATE_HEADING_RE.match(_strip_accents(title)):
            continue
        md_candidates.append((idx, "", title))
    if len(md_candidates) >= 2:
        md_sections: List[Tuple[str, str, str]] = []
        for pos, (start_idx, prefix, title) in enumerate(md_candidates):
            end_idx = md_candidates[pos + 1][0] if pos + 1 < len(md_candidates) else len(lines)
            body = "\n".join(lines[start_idx:end_idx]).strip()
            md_sections.append((prefix, title, body))
        return md_sections[:7]

    # Priority 3: Actionable Markdown checklist / bullet items (`- [ ] ...` or `- ...`, skipping `[x]`)
    bullet_items: List[Tuple[str, str, str]] = []
    for line in lines:
        m_b = _BULLET_CHECKBOX_RE.match(line)
        if not m_b:
            continue
        chk = m_b.group("chk")
        if chk and chk.lower() == "x":
            continue
        title = _clean_milestone_title(m_b.group("body"))
        if len(title) >= 4:
            bullet_items.append(("", title, line.strip()))
    if len(bullet_items) >= 2:
        while len(bullet_items) > 7:
            merged_title = f"{bullet_items[-2][1]} + {bullet_items[-1][1]}"
            if len(merged_title) > 105:
                merged_title = merged_title[:102].rstrip() + "..."
            merged_body = f"{bullet_items[-2][2]}\n{bullet_items[-1][2]}"
            bullet_items[-2:] = [("", merged_title, merged_body)]
        return bullet_items

    # Fallback: single milestone derived from first Markdown heading or filename stem
    first_heading = ""
    for line in lines:
        s = line.strip()
        if s:
            first_heading = _clean_milestone_title(s)
            break
    fallback_title = first_heading or Path(filename or "Assignment").stem.replace("_", " ").strip() or "Document Task"
    return [("", fallback_title, extracted_text)]


def parse_document_constraint_digest(filename: str, raw_bytes_or_text: bytes | str) -> Dict[str, Any]:
    """
    Compile an attached syllabus / assignment specification (`.pdf`, `.md`, `.txt`)
    into a quantitative `DocumentConstraintDigest` dictionary:
      {
        "filename": str,
        "extracted_text": str,
        "milestones": [{"title", "weight_pct", "estimated_min", "cognitive_load", "depends_on_prev"}],
        "suggested_total_min": int,
        "suggested_priority": int,
        "suggested_load": int,
      }
    """
    safe_name = str(filename or "attachment.txt")
    extracted_text = _extract_text_payload(safe_name, raw_bytes_or_text)
    if not extracted_text:
        return {
            "filename": safe_name,
            "extracted_text": "",
            "milestones": [],
            "suggested_total_min": 0,
            "suggested_priority": 3,
            "suggested_load": 2,
        }

    sections = _segment_milestones(extracted_text, safe_name)
    is_exam_paper = _is_exam_or_quiz_paper(safe_name, extracted_text, sections)
    exam_header_min = _extract_exam_header_duration_min(extracted_text) if is_exam_paper else None
    milestones: List[Dict[str, Any]] = []
    has_explicit_ms_durations = False

    for idx, (prefix, title, body) in enumerate(sections):
        weight_pct = _extract_weight_pct(title)
        if weight_pct is None:
            weight_pct = _extract_weight_pct(body)
        load = _infer_cognitive_load(body)
        if _extract_explicit_duration_min(body) is not None:
            has_explicit_ms_durations = True
        est_min = _estimate_milestone_minutes(body, load, weight_pct, is_exam_paper=is_exam_paper)

        if idx == 0:
            depends_on_prev = False
        else:
            prev_load = milestones[-1]["cognitive_load"]
            has_prior_deep = any(m["cognitive_load"] == 3 for m in milestones)
            has_explicit_dep = bool(_DEPENDENCY_CUES_RE.search(body))
            is_seq_stage = bool(_SEQUENTIAL_STAGE_RE.match(prefix))
            is_post_build_verify = (prev_load == 3 or has_prior_deep) and bool(
                _VERIFICATION_AFTER_BUILD_RE.search(title + " " + body)
            )
            depends_on_prev = bool(has_explicit_dep or is_seq_stage or is_post_build_verify)

        milestones.append(
            {
                "title": title,
                "weight_pct": weight_pct,
                "estimated_min": int(est_min),
                "cognitive_load": int(load),
                "depends_on_prev": depends_on_prev,
            }
        )

    if is_exam_paper and milestones:
        raw_sum = sum(m["estimated_min"] for m in milestones)
        if exam_header_min is not None and not has_explicit_ms_durations:
            target_total = exam_header_min
            scale = float(target_total) / float(max(1, raw_sum))
            for m in milestones:
                m["estimated_min"] = max(5, int(round(m["estimated_min"] * scale)))
            suggested_total_min = target_total
        elif not has_explicit_ms_durations and raw_sum > 90:
            suggested_total_min = 90
        else:
            suggested_total_min = round_up_to_15(raw_sum)
    else:
        suggested_total_min = round_up_to_15(sum(m["estimated_min"] for m in milestones))

    file_diff_hint = _infer_filename_difficulty_hint(safe_name)
    raw_max_load = max((m["cognitive_load"] for m in milestones), default=2)
    raw_min_load = min((m["cognitive_load"] for m in milestones), default=2)
    if file_diff_hint is not None:
        suggested_load = file_diff_hint
    elif raw_max_load == 3 or suggested_total_min >= 120:
        suggested_load = 3
    elif raw_max_load == 1 or (raw_min_load == 1 and suggested_total_min <= 60):
        suggested_load = 1
    else:
        suggested_load = 2

    # Priority resolution: course weight mention -> max milestone weight -> effort floor
    course_match = _COURSE_WEIGHT_RE.search(extracted_text)
    if course_match:
        suggested_priority = _weight_to_priority(int(course_match.group(1)))
    else:
        weights = [m["weight_pct"] for m in milestones if m["weight_pct"] is not None]
        if weights:
            suggested_priority = max(_weight_to_priority(w) for w in weights)
        elif suggested_total_min >= 180 and suggested_load == 3:
            suggested_priority = 4
        else:
            suggested_priority = 3

    return {
        "filename": safe_name,
        "doc_title": _derive_doc_title(safe_name, extracted_text),
        "extracted_text": extracted_text,
        "milestones": milestones,
        "suggested_total_min": int(suggested_total_min),
        "suggested_priority": int(suggested_priority),
        "suggested_load": int(suggested_load),
    }


def infer_attachment_file_type(filename: str) -> str:
    lower = str(filename or "").strip().lower()
    if lower.endswith(".pdf"):
        return "PDF"
    if lower.endswith((".md", ".markdown")):
        return "MD"
    if lower.endswith(".txt"):
        return "TXT"
    if lower.endswith(".ics"):
        return "ICS"
    return "FILE"


def build_task_attachment_meta(
    plan_or_digest: Dict[str, Any],
    *,
    step_title: Optional[str] = None,
    step_index: Optional[int] = None,
    total_steps: Optional[int] = None,
    estimated_min: Optional[int] = None,
) -> Dict[str, Any]:
    """Build lightweight (< 1 KB) `TaskAttachment` provenance metadata for Task storage & UI."""
    fname = str(plan_or_digest.get("filename") or "attachment.txt").strip() or "attachment.txt"
    doc_title = str(plan_or_digest.get("doc_title") or "").strip() or None
    steps_src = list(plan_or_digest.get("subtasks") or plan_or_digest.get("milestones") or [])
    previews: List[str] = []
    for idx, item in enumerate(steps_src[:6]):
        if not isinstance(item, dict):
            continue
        t_txt = str(item.get("title") or "").strip()
        if not t_txt:
            continue
        e_min = int(item.get("estimated_min") or 60)
        previews.append(f"{idx + 1}. {t_txt} ({e_min}p)")

    raw_text = str(plan_or_digest.get("summary_excerpt") or plan_or_digest.get("extracted_text") or "").strip()
    excerpt = re.sub(r"\s+", " ", raw_text)[:220].strip() if raw_text else None
    est_val = estimated_min if estimated_min is not None else plan_or_digest.get("suggested_total_min")
    page_cnt = plan_or_digest.get("page_count")

    return {
        "filename": fname,
        "file_type": str(plan_or_digest.get("file_type") or infer_attachment_file_type(fname)).upper(),
        "doc_title": doc_title,
        "step_title": str(step_title).strip() if step_title else None,
        "step_index": int(step_index) if step_index is not None else None,
        "total_steps": int(total_steps) if total_steps is not None else (len(steps_src) if steps_src else None),
        "estimated_min": int(est_val) if est_val is not None else None,
        "page_count": int(page_cnt) if page_cnt is not None else None,
        "subtasks_preview": previews,
        "summary_excerpt": excerpt,
    }


def detect_user_underestimate(
    user_duration_min: Optional[int],
    digest: Dict[str, Any],
    threshold_ratio: float = 0.5,
) -> Dict[str, Any]:
    """
    Compare a student's manual prompt duration against `digest['suggested_total_min']`
    and flag `USER_VS_DOC_UNDERESTIMATE` when `user_duration_min < threshold_ratio * suggested_total_min`.
    """
    suggested_total = int(digest.get("suggested_total_min") or 0)
    if user_duration_min is None or user_duration_min <= 0 or suggested_total <= 0:
        return {
            "is_underestimate": False,
            "conflict_code": None,
            "user_duration_min": user_duration_min,
            "suggested_total_min": suggested_total,
            "ratio": None,
        }

    ratio = float(user_duration_min) / float(suggested_total)
    is_under = ratio < float(threshold_ratio)
    return {
        "is_underestimate": is_under,
        "conflict_code": "USER_VS_DOC_UNDERESTIMATE" if is_under else None,
        "user_duration_min": int(user_duration_min),
        "suggested_total_min": suggested_total,
        "ratio": round(ratio, 3),
    }



def compress_document_for_decomposition(text: str, max_chars: int = 6000) -> str:
    """
    Strip administrative syllabus boilerplate (Academic Integrity, Plagiarism, References, Late Policy)
    while retaining headings, bullets, checklist items, percentages, points, and time/date hints.
    """
    if not text:
        return ""
    lines = str(text).splitlines()
    kept: List[str] = []
    skipping_section = False
    lines_since_heading = 0

    for raw in lines:
        s = raw.strip()
        if not s:
            continue
        is_heading = bool(s.startswith("#") or _MILESTONE_HEADING_RE.match(s))
        folded_line = _strip_accents(s)
        if _BOILERPLATE_HEADING_RE.match(folded_line):
            skipping_section = True
            lines_since_heading = 0
            continue
        if is_heading:
            skipping_section = False
            lines_since_heading = 0
            kept.append(s)
            continue
        if skipping_section:
            continue

        is_bullet = bool(_BULLET_CHECKBOX_RE.match(raw))
        is_quant = bool(
            _PCT_RE.search(s)
            or _PTS_RE.search(s)
            or _EXPLICIT_HOURS_RE.search(s)
            or _EXPLICIT_MINUTES_RE.search(s)
            or _DEADLINE_LINE_CUE_RE.search(s)
            or _ISO_DATE_RE.search(s)
            or _DMY_DATE_RE.search(s)
        )
        if is_bullet or is_quant or lines_since_heading < 3:
            kept.append(s)
            lines_since_heading += 1

    compressed = "\n".join(kept).strip()
    if len(compressed) > max_chars:
        compressed = compressed[:max_chars].rsplit("\n", 1)[0].strip() or compressed[:max_chars]
    return compressed


def extract_document_deadline_hint(text: str, default_year: int = 2026) -> Tuple[Optional[str], Optional[str]]:
    """Extract `(YYYY-MM-DD, HH:MM)` deadline hint from explicit dates/deadlines in text."""
    if not text:
        return None, None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_iso = _ISO_DATE_RE.search(line)
        has_cue = bool(_DEADLINE_LINE_CUE_RE.search(line))
        if m_iso and (has_cue or len(line) < 120):
            date_iso = f"{int(m_iso.group(1)):04d}-{int(m_iso.group(2)):02d}-{int(m_iso.group(3)):02d}"
            m_tm = _TIME_HHMM_RE.search(line)
            hhmm = f"{int(m_tm.group(1)):02d}:{m_tm.group(2)}" if m_tm else "23:59"
            return date_iso, hhmm
        if has_cue:
            m_dmy = _DMY_DATE_RE.search(line)
            if m_dmy:
                day_n = int(m_dmy.group(1))
                mon_n = int(m_dmy.group(2))
                yr_n = int(m_dmy.group(3)) if m_dmy.group(3) else int(default_year)
                date_iso = f"{yr_n:04d}-{mon_n:02d}-{day_n:02d}"
                m_tm = _TIME_HHMM_RE.search(line)
                hhmm = f"{int(m_tm.group(1)):02d}:{m_tm.group(2)}" if m_tm else "23:59"
                return date_iso, hhmm
    return None, None


def _derive_doc_title(filename: str, extracted_text: str) -> str:
    for line in (extracted_text or "").splitlines():
        cleaned = _clean_milestone_title(line)
        if cleaned and len(cleaned) >= 4 and not _BOILERPLATE_HEADING_RE.match(_strip_accents(cleaned)):
            return cleaned[:80]
    stem = Path(str(filename or "Tài liệu")).stem.replace("_", " ").replace("-", " ").strip()
    return stem or "Tài liệu đính kèm"


def _try_gemini_doc_decomposition(
    *,
    filename: str,
    compressed_text: str,
    prompt_hint: str,
    api_key_override: Optional[str],
) -> Optional[Dict[str, Any]]:
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return None
    from pydantic import BaseModel, Field
    from smartschedule.nlp.task_suggester import _has_configured_gemini_key

    if not _has_configured_gemini_key(api_key_override):
        return None

    from smartschedule.nlp.chat_brain import (
        _build_genai_client,
        _clean_api_key_input,
        _generate_with_thinking_retry,
        _get_model_candidates,
        _is_vertex_express_key,
        discover_available_models,
    )
    from smartschedule.nlp.llm_rate_guard import get_rate_guard, key_fingerprint
    from smartschedule.nlp.parser_controller import _load_local_env, genai, genai_types

    _load_local_env()
    api_key = _clean_api_key_input(str(api_key_override or "") or str(os.getenv("GEMINI_API_KEY") or ""))
    if not api_key or genai is None or genai_types is None:
        return None

    class LLMSubtaskItem(BaseModel):
        title: str
        estimated_min: int = Field(default=60, ge=15, le=240)
        cognitive_load: int = Field(default=2, ge=1, le=3)
        depends_on_prev: bool = False
        category: str = "ASSIGNMENT"

    class LLMDocDecompositionPayload(BaseModel):
        doc_title: str = ""
        detected_deadline_date: Optional[str] = None
        detected_deadline_time: Optional[str] = None
        subtasks: List[LLMSubtaskItem] = Field(default_factory=list)

    fp = key_fingerprint("vertex" if _is_vertex_express_key(api_key) else "gemini", api_key)
    rate_guard = get_rate_guard()
    if not rate_guard.get_cached_models(fp) and (
        not os.getenv("PYTEST_CURRENT_TEST") or os.getenv("TEST_LIVE_MODEL_DISCOVERY") == "1"
    ):
        discover_available_models(api_key, force_refresh=False, raise_on_error=False)

    candidates = _get_model_candidates(api_key)
    first_model = candidates[0] if candidates else "gemini-3.5-flash"
    can_call, _, _ = rate_guard.check_can_call(fp, active_model=first_model, check_dedupe=False)
    if not can_call:
        return None

    llm_prompt = (
        "Bạn là trợ lý học tập SmartSchedule. Hãy đọc bản tóm tắt tài liệu sau và chia nhỏ thành 3 đến 7 "
        "bước công việc thực tế, rõ ràng, ngắn gọn bằng tiếng Việt (hoặc giữ nguyên thuật ngữ chuyên ngành).\n"
        f"- Tên tệp: {filename}\n"
        + (f"- Ghi chú người dùng: {prompt_hint}\n" if prompt_hint else "")
        + f"- Nội dung rút gọn:\n{compressed_text}\n\n"
        "QUY TẮC:\n"
        "1. Bỏ qua mục đã hoàn thành hoặc nội quy/tài liệu tham khảo.\n"
        "2. estimated_min là bội số của 15 trong khoảng 15..240.\n"
        "3. cognitive_load: 1=nhẹ (cài đặt/đọc lướt), 2=vừa (báo cáo/kiểm thử), 3=tập trung sâu (lập trình/chứng minh).\n"
        "4. depends_on_prev=true nếu bước này cần làm sau bước ngay trước đó."
    )

    try:
        client = _build_genai_client(api_key)
        gen_config = genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=LLMDocDecompositionPayload,
            temperature=0.2,
        )
        for model_name in candidates[:2]:
            try:
                resp = _generate_with_thinking_retry(
                    client, model=model_name, contents=llm_prompt, config=gen_config
                )
                rate_guard.record_call(fp, model_name, ok=True)
                parsed = getattr(resp, "parsed", None)
                if parsed is None and getattr(resp, "text", None):
                    parsed = LLMDocDecompositionPayload.model_validate_json(resp.text)
                if parsed and parsed.subtasks:
                    return parsed.model_dump()
            except Exception:
                rate_guard.record_call(fp, model_name, ok=False)
                continue
    except Exception:
        return None
    return None


def _try_openai_compatible_doc_decomposition(
    *,
    filename: str,
    compressed_text: str,
    prompt_hint: str,
    deepseek_api_key_override: Optional[str] = None,
    provider_override: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    if os.getenv("PYTEST_CURRENT_TEST") and os.getenv("ENABLE_CHAT_BRAIN_IN_TESTS") != "1":
        return None
    from smartschedule.nlp import llm_providers
    from smartschedule.nlp.parser_controller import _load_local_env

    _load_local_env()
    pref = str(provider_override or os.getenv("LLM_PROVIDER") or "").strip().lower()
    providers = [p for p in llm_providers.resolve_provider_order() if p != "gemini"]
    if pref in ("deepseek", "openai_compat"):
        providers = [pref] + [p for p in providers if p != pref]
    elif "deepseek" not in providers and deepseek_api_key_override:
        providers.insert(0, "deepseek")

    prev_ds_key = os.environ.get("DEEPSEEK_API_KEY")
    ds_ov = str(deepseek_api_key_override or "").strip()
    if ds_ov and not prev_ds_key:
        os.environ["DEEPSEEK_API_KEY"] = ds_ov
    try:
        try:
            import httpx
        except ImportError:
            return None
        for prov in providers:
            if not llm_providers.is_provider_configured(prov):
                continue
            key, base, model = llm_providers._provider_settings(prov)
            sys_msg = (
                "Bạn là trợ lý học tập SmartSchedule. Đọc tài liệu và tách thành 3-7 bước JSON: "
                '{"doc_title": str, "detected_deadline_date": "YYYY-MM-DD"|null, '
                '"detected_deadline_time": "HH:MM"|null, '
                '"subtasks": [{"title": str, "estimated_min": int, "cognitive_load": 1|2|3, '
                '"depends_on_prev": bool, "category": "ASSIGNMENT"|"LAB"|"PROJECT"|"READING"}]}. '
                "estimated_min là bội số của 15 trong 15..240."
            )
            user_msg = (
                f"Tên tệp: {filename}\n"
                + (f"Ghi chú: {prompt_hint}\n" if prompt_hint else "")
                + f"Nội dung rút gọn:\n{compressed_text}"
            )
            try:
                resp = httpx.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json={
                        "model": model,
                        "messages": [
                            {"role": "system", "content": sys_msg},
                            {"role": "user", "content": user_msg},
                        ],
                        "temperature": 0.2,
                        "max_tokens": 1200,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=llm_providers._timeout_sec(),
                )
                if resp.status_code != 200:
                    continue
                content = str(((resp.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content, flags=re.IGNORECASE).strip()
                if content and not content.startswith("{"):
                    m_obj = re.search(r"\{[\s\S]*\}", content)
                    if m_obj:
                        content = m_obj.group(0)
                data = json.loads(content) if content else None
                if isinstance(data, dict) and isinstance(data.get("subtasks"), list) and data["subtasks"]:
                    data["_provider"] = prov
                    return data
            except Exception:
                continue
    finally:
        if ds_ov and not prev_ds_key:
            os.environ.pop("DEEPSEEK_API_KEY", None)
    return None


def decompose_attachment_to_tasks(
    filename: str,
    raw_bytes_or_text: bytes | str,
    *,
    prompt_hint: str = "",
    api_key_override: Optional[str] = None,
    deepseek_api_key_override: Optional[str] = None,
    provider_override: Optional[str] = None,
    allow_llm: bool = True,
) -> Dict[str, Any]:
    """
    Dual-mode document decomposer for `.pdf`, `.md`, `.txt` attachments.
    Returns a clean checklist structure (`ok`, `engine`, `subtasks`, `is_scanned_pdf`, `warning_vi`).
    """
    safe_name = str(filename or "attachment.txt")
    meta = extract_attachment_text_with_meta(safe_name, raw_bytes_or_text)

    if meta["is_scanned_pdf"]:
        return {
            "ok": False,
            "error_code": "SCANNED_IMAGE_PDF",
            "is_scanned_pdf": True,
            "warning_vi": meta["warning_vi"] or _SCANNED_PDF_WARNING_VI,
            "filename": safe_name,
            "doc_title": _derive_doc_title(safe_name, ""),
            "engine": "none",
            "page_count": meta["page_count"],
            "subtasks": [],
            "suggested_total_min": 0,
            "suggested_priority": 3,
        }

    extracted_text = str(meta.get("text") or "").strip()
    if not extracted_text:
        return {
            "ok": False,
            "error_code": "EMPTY_OR_UNREADABLE",
            "is_scanned_pdf": False,
            "warning_vi": "Không đọc được nội dung văn bản từ tệp đính kèm này.",
            "filename": safe_name,
            "doc_title": _derive_doc_title(safe_name, ""),
            "engine": "none",
            "page_count": meta["page_count"],
            "subtasks": [],
            "suggested_total_min": 0,
            "suggested_priority": 3,
        }

    compressed = compress_document_for_decomposition(extracted_text, max_chars=6000)
    digest = parse_document_constraint_digest(safe_name, extracted_text)
    digest["page_count"] = meta["page_count"]
    dl_date, dl_time = extract_document_deadline_hint(extracted_text)
    doc_title = _derive_doc_title(safe_name, extracted_text)

    has_key = False
    if allow_llm:
        try:
            from smartschedule.nlp.task_suggester import _has_configured_gemini_key
            from smartschedule.nlp import llm_providers

            has_key = bool(
                _has_configured_gemini_key(api_key_override)
                or deepseek_api_key_override
                or llm_providers.configured_fallback_providers()
            )
        except Exception:
            has_key = False

    cache_key = hashlib.sha256(
        f"{safe_name}|{compressed}|{prompt_hint}|{int(has_key)}|{provider_override or ''}".encode("utf-8", errors="ignore")
    ).hexdigest()

    if cache_key in _DECOMPOSE_CACHE:
        _DECOMPOSE_CACHE.move_to_end(cache_key)
        cached = copy.deepcopy(_DECOMPOSE_CACHE[cache_key])
        cached["engine"] = "cache"
        cached["cache_hit"] = True
        return cached

    engine = "offline_heuristic"
    subtasks: List[Dict[str, Any]] = []
    llm_out = None
    pref_prov = str(provider_override or os.getenv("LLM_PROVIDER") or "").strip().lower()
    if allow_llm:
        if pref_prov in ("deepseek", "openai_compat"):
            llm_out = _try_openai_compatible_doc_decomposition(
                filename=safe_name,
                compressed_text=compressed,
                prompt_hint=prompt_hint,
                deepseek_api_key_override=deepseek_api_key_override,
                provider_override=pref_prov,
            )
        if llm_out is None:
            llm_out = _try_gemini_doc_decomposition(
                filename=safe_name,
                compressed_text=compressed,
                prompt_hint=prompt_hint,
                api_key_override=api_key_override,
            )
        if llm_out is None:
            llm_out = _try_openai_compatible_doc_decomposition(
                filename=safe_name,
                compressed_text=compressed,
                prompt_hint=prompt_hint,
                deepseek_api_key_override=deepseek_api_key_override,
                provider_override=pref_prov or None,
            )

    if llm_out and isinstance(llm_out.get("subtasks"), list) and llm_out["subtasks"]:
        engine = str(llm_out.get("_provider") or "gemini")
        if str(llm_out.get("doc_title") or "").strip():
            doc_title = str(llm_out["doc_title"]).strip()[:80]
        if llm_out.get("detected_deadline_date"):
            dl_date = str(llm_out["detected_deadline_date"]).strip()
        if llm_out.get("detected_deadline_time"):
            dl_time = str(llm_out["detected_deadline_time"]).strip()
        for idx, item in enumerate(llm_out["subtasks"][:7]):
            est = max(15, min(240, round_up_to_15(int(item.get("estimated_min") or 60))))
            load = max(1, min(3, int(item.get("cognitive_load") or 2)))
            subtasks.append(
                {
                    "id": f"step_{idx + 1}",
                    "title": str(item.get("title") or f"Bước {idx + 1}").strip()[:110],
                    "estimated_min": est,
                    "cognitive_load": load,
                    "depends_on_prev": bool(item.get("depends_on_prev")) if idx > 0 else False,
                    "weight_pct": None,
                    "category": str(item.get("category") or "ASSIGNMENT"),
                    "checked": True,
                }
            )
    else:
        for idx, ms in enumerate((digest.get("milestones") or [])[:7]):
            est = max(15, min(240, round_up_to_15(int(ms.get("estimated_min") or 60))))
            load = max(1, min(3, int(ms.get("cognitive_load") or 2)))
            subtasks.append(
                {
                    "id": f"step_{idx + 1}",
                    "title": str(ms.get("title") or f"Bước {idx + 1}").strip()[:110],
                    "estimated_min": est,
                    "cognitive_load": load,
                    "depends_on_prev": bool(ms.get("depends_on_prev")) if idx > 0 else False,
                    "weight_pct": ms.get("weight_pct"),
                    "category": "CODING" if load == 3 else "ASSIGNMENT",
                    "checked": True,
                }
            )

    total_min = sum(int(s["estimated_min"]) for s in subtasks)
    summary_excerpt = re.sub(r"\s+", " ", compressed)[:220].strip()
    result: Dict[str, Any] = {
        "ok": True,
        "error_code": None,
        "is_scanned_pdf": False,
        "warning_vi": "",
        "filename": safe_name,
        "file_type": infer_attachment_file_type(safe_name),
        "doc_title": doc_title,
        "engine": engine,
        "cache_hit": False,
        "page_count": meta["page_count"],
        "detected_deadline_date": dl_date,
        "detected_deadline_time": dl_time or ("23:59" if dl_date else None),
        "suggested_priority": int(digest.get("suggested_priority") or 3),
        "suggested_load": int(digest.get("suggested_load") or 2),
        "suggested_total_min": total_min,
        "summary_excerpt": summary_excerpt,
        "subtasks": subtasks,
    }
    total_steps = len(subtasks)
    for idx, st in enumerate(subtasks):
        st["source_attachment"] = build_task_attachment_meta(
            result,
            step_title=st["title"],
            step_index=idx + 1,
            total_steps=total_steps,
            estimated_min=st["estimated_min"],
        )

    _DECOMPOSE_CACHE[cache_key] = copy.deepcopy(result)
    if len(_DECOMPOSE_CACHE) > _MAX_DECOMPOSE_CACHE:
        _DECOMPOSE_CACHE.popitem(last=False)

    return result


def decompose_attachments_batch(
    attachments: List[Dict[str, Any]],
    *,
    prompt_hint: str = "",
    api_key_override: Optional[str] = None,
    deepseek_api_key_override: Optional[str] = None,
    provider_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Decompose 1 or many attachments into a combined interactive checklist with per-task provenance."""
    valid_items = [
        a
        for a in (attachments or [])
        if isinstance(a, dict) and a.get("content") is not None
    ]
    if not valid_items:
        return {
            "ok": False,
            "error_code": "EMPTY_ATTACHMENTS",
            "is_scanned_pdf": False,
            "warning_vi": "Không có tệp đính kèm hợp lệ.",
            "filename": "attachment.txt",
            "filenames": [],
            "subtasks": [],
            "plans": [],
            "attachments_meta": [],
            "suggested_total_min": 0,
            "suggested_priority": 3,
        }

    if len(valid_items) == 1:
        single = valid_items[0]
        fname = str(single.get("filename") or single.get("name") or "attachment.txt")
        plan = copy.deepcopy(
            decompose_attachment_to_tasks(
                fname,
                single["content"],
                prompt_hint=prompt_hint,
                api_key_override=api_key_override,
            )
        )
        if not plan.get("ok"):
            return plan
        plan["filenames"] = [plan["filename"]]
        plan["plans"] = [
            {
                "filename": plan["filename"],
                "doc_title": plan.get("doc_title"),
                "suggested_total_min": plan.get("suggested_total_min"),
            }
        ]
        plan["attachments_meta"] = [build_task_attachment_meta(plan)]
        return plan

    plans: List[Dict[str, Any]] = []
    combined_subtasks: List[Dict[str, Any]] = []
    attachments_meta: List[Dict[str, Any]] = []
    dl_date: Optional[str] = None
    dl_time: Optional[str] = None
    max_prio = 3
    use_llm_per_file = len(valid_items) <= 2

    for item in valid_items:
        fname = str(item.get("filename") or item.get("name") or "attachment.txt")
        pl = decompose_attachment_to_tasks(
            fname,
            item["content"],
            prompt_hint=prompt_hint,
            api_key_override=api_key_override,
            deepseek_api_key_override=deepseek_api_key_override,
            provider_override=provider_override,
            allow_llm=use_llm_per_file,
        )
        if pl.get("is_scanned_pdf"):
            return pl
        if not pl.get("ok") or not pl.get("subtasks"):
            continue
        plans.append(pl)
        attachments_meta.append(build_task_attachment_meta(pl))
        max_prio = max(max_prio, int(pl.get("suggested_priority") or 3))
        if not dl_date and pl.get("detected_deadline_date"):
            dl_date = pl.get("detected_deadline_date")
            dl_time = pl.get("detected_deadline_time") or "23:59"

        short_label = str(pl.get("doc_title") or Path(fname).stem.replace("_", " ").replace("-", " ")).strip()[:36]
        total_f_steps = len(pl["subtasks"])
        for s_idx, st in enumerate(pl["subtasks"]):
            st_copy = dict(st)
            st_copy["id"] = f"step_{len(combined_subtasks) + 1}"
            raw_t = str(st_copy.get("title") or "").strip()
            if short_label and short_label.lower() not in raw_t.lower():
                st_copy["title"] = f"{short_label} · {raw_t}"[:110]
            # Chain steps inside each file without forcing cross-file dependency automatically
            st_copy["depends_on_prev"] = bool(st_copy.get("depends_on_prev")) and s_idx > 0
            st_copy["source_attachment"] = build_task_attachment_meta(
                pl,
                step_title=raw_t,
                step_index=s_idx + 1,
                total_steps=total_f_steps,
                estimated_min=int(st_copy.get("estimated_min") or 60),
            )
            combined_subtasks.append(st_copy)

    if not plans:
        return {
            "ok": False,
            "error_code": "EMPTY_OR_UNREADABLE",
            "is_scanned_pdf": False,
            "warning_vi": "Không đọc được nội dung văn bản từ các tệp đính kèm này.",
            "filename": str(valid_items[0].get("filename") or "attachment.txt"),
            "filenames": [str(a.get("filename") or "") for a in valid_items],
            "subtasks": [],
            "plans": [],
            "attachments_meta": [],
            "suggested_total_min": 0,
            "suggested_priority": 3,
        }

    total_min = sum(int(s.get("estimated_min") or 60) for s in combined_subtasks)
    filenames = [str(p.get("filename") or "") for p in plans]
    engines = {str(p.get("engine") or "offline_heuristic") for p in plans}
    return {
        "ok": True,
        "error_code": None,
        "is_scanned_pdf": False,
        "warning_vi": "",
        "filename": filenames[0],
        "filenames": filenames,
        "doc_title": (prompt_hint.strip()[:60] if prompt_hint.strip() else f"{len(plans)} tài liệu đính kèm"),
        "engine": (
            "deepseek"
            if "deepseek" in engines
            else "gemini"
            if "gemini" in engines
            else "cache"
            if engines == {"cache"}
            else "offline_heuristic"
        ),
        "cache_hit": engines == {"cache"},
        "page_count": sum(int(p.get("page_count") or 0) for p in plans),
        "detected_deadline_date": dl_date,
        "detected_deadline_time": dl_time or ("23:59" if dl_date else None),
        "suggested_priority": max_prio,
        "suggested_total_min": total_min,
        "subtasks": combined_subtasks,
        "plans": [
            {
                "filename": p.get("filename"),
                "doc_title": p.get("doc_title"),
                "suggested_total_min": p.get("suggested_total_min"),
            }
            for p in plans
        ],
        "attachments_meta": attachments_meta,
    }
