"""What a request may carry and how recognized text boxes become lines -- pure, no engine. Tests: tests/test_rules.py.

A request is page images as base64 (ai-serve renders PDFs to images first): PNG, JPEG, WebP, TIFF, BMP or GIF, told
by their first bytes; at most MAX_IMAGES per call and MAX_IMAGE_BYTES each. Images pass through memory only -- never
stored or logged."""
from __future__ import annotations

import base64
import binascii
from typing import Any, List, Sequence, Tuple

MAX_IMAGES = 100
MAX_IMAGE_BYTES = 40 * 1024 * 1024
MIN_SCORE = 0.5            # boxes the recognizer is less sure of are left out (noise, specks)
_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF", b"II*\x00", b"MM\x00*", b"BM", b"GIF8")


class RequestError(ValueError):
    pass


def images(body: Any) -> List[bytes]:
    raw = body.get("images_base64") if isinstance(body, dict) else None
    if not isinstance(raw, list) or not raw or not all(isinstance(x, str) for x in raw):
        raise RequestError("images_base64: a non-empty list of base64 page images")
    if len(raw) > MAX_IMAGES:
        raise RequestError(f"images_base64: at most {MAX_IMAGES} pages per call")
    out = []
    for i, item in enumerate(raw, 1):
        if item.startswith("data:"):
            item = item.split(",", 1)[-1]
        if len(item) > MAX_IMAGE_BYTES * 4 // 3 + 4:
            raise RequestError(f"image {i}: larger than {MAX_IMAGE_BYTES >> 20} MB")
        try:
            data = base64.b64decode(item, validate=True)
        except (binascii.Error, ValueError):
            raise RequestError(f"image {i}: not base64") from None
        if not data.startswith(_MAGIC) or (data.startswith(b"RIFF") and data[8:12] != b"WEBP"):
            raise RequestError(f"image {i}: PNG, JPEG, WebP, TIFF, BMP or GIF only (ai-serve renders PDFs first)")
        out.append(data)
    return out


Box = Sequence[Sequence[float]]


def lines_to_text(found: Sequence[Tuple[Box, str, float]]) -> str:
    """Boxes on one row (their vertical middles within half a box height) become one line, left to right; rows top to
    bottom. Boxes below MIN_SCORE are left out."""
    items = []
    for box, text, score in found:
        if score < MIN_SCORE or not text.strip():
            continue
        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        items.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), text.strip()))
    items.sort(key=lambda t: (t[0], t[2]))
    rows: List[List[tuple]] = []
    for it in items:
        if rows and abs(it[0] - rows[-1][0][0]) <= max(it[1], rows[-1][0][1]) / 2:
            rows[-1].append(it)
        else:
            rows.append([it])
    return "\n".join(" ".join(t[3] for t in sorted(r, key=lambda t: t[2])) for r in rows)
