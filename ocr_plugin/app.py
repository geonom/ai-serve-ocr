"""The plugin's HTTP side: the endpoints its manifest (llama-serve.service.json) declares. ai-serve starts this app on
demand (`./run.sh`) and calls only these paths on 127.0.0.1.

RapidOCR (Apache-2.0; PP-OCR models, Apache-2.0, shipped inside its wheel -- nothing is downloaded at run time) on
ONNX Runtime, on the CPU. Loaded on the first page (~1 s), kept while used, unloaded after IDLE_S unused or on
release. Measured 2026-12-12 (Ryzen 5 5600X): ~0.5 s per page of German text; a clean rendered page without an
error, a skewed, blurred, noisy one with 1.1 % wrong characters."""
from __future__ import annotations

import argparse
import logging
import threading
import time
from pathlib import Path
from typing import Any, List

from fastapi import Body, FastAPI, HTTPException

from ocr_plugin import rules

HERE = Path(__file__).resolve().parent.parent
LOG = HERE / "logs" / "ocr.log"
IDLE_S = 300.0
LANGUAGES = ["de", "en"]           # measured; the PP-OCR models read Latin script generally

logger = logging.getLogger("ai-serve-ocr")
app = FastAPI(title="Text recognition for ai-serve")
_lock = threading.Lock()
_engine = None
_busy = 0
_last_used = 0.0


def engine_installed() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("rapidocr") is not None and importlib.util.find_spec("onnxruntime") is not None
    except (ImportError, ValueError):
        return False


def load_engine():
    """RapidOCR as a function: image bytes -> [(box, text, score)]."""
    from rapidocr import RapidOCR
    ocr = RapidOCR()

    def run(raw: bytes):
        r = ocr(raw)
        if r.boxes is None or r.txts is None:
            return []
        return [(b.tolist(), t, float(s)) for b, t, s in zip(r.boxes, r.txts, r.scores)]
    return run


def _get_engine():
    global _engine
    with _lock:
        if _engine is None:
            t = time.time()
            _engine = load_engine()
            logger.info(f"engine loaded in {time.time() - t:.1f} s")
        return _engine


def release_engine() -> List[str]:
    global _engine
    with _lock:
        had, _engine = _engine is not None, None
    return ["rapidocr"] if had else []


def _unload_idle() -> None:
    while True:
        time.sleep(60)
        if _engine is not None and _busy == 0 and time.time() - _last_used > IDLE_S:
            release_engine()


@app.get("/health")
async def health():
    return {"ok": True}


@app.get("/v1/catalog")
async def catalog():
    return {"data": [{"id": "rapidocr", "label": "RapidOCR (PP-OCR)", "available": engine_installed(),
                      "default": True, "languages": LANGUAGES, "license": "Apache-2.0", "commercial_use": True,
                      "description": "Plain text from page images on the CPU, about half a second per page."}]}


@app.post("/v1/recognize")
def recognize(body: Any = Body(...)):
    global _busy, _last_used
    if not engine_installed():
        raise HTTPException(status_code=409, detail="RapidOCR isn't set up yet -- run setup.sh")
    try:
        pages = rules.images(body)
    except rules.RequestError as e:
        raise HTTPException(status_code=400, detail=str(e))
    engine = _get_engine()
    with _lock:
        _busy += 1
    try:
        out = []
        for i, raw in enumerate(pages, 1):
            try:
                found = engine(raw)
            except Exception as e:        # noqa: BLE001 -- the engine's own decode/read errors
                raise HTTPException(status_code=400, detail=f"image {i}: can't be read ({type(e).__name__})")
            out.append({"text": rules.lines_to_text(found),
                        "lines": [{"text": t, "box": b, "score": round(s, 3)} for b, t, s in found]})
        return {"pages": out}
    finally:
        with _lock:
            _busy -= 1
        _last_used = time.time()


@app.get("/plugin/status")
async def status():
    loaded = [{"id": "rapidocr", "kind": "engine", "device": "cpu",
               "idle_s": round(time.time() - _last_used) if _last_used else 0}] if _engine is not None else []
    return {"busy": _busy > 0, "ready": engine_installed(), "workers": loaded,
            "facts": [{"label": "RapidOCR", "value": "loaded" if loaded else ("ready" if engine_installed()
                                                                            else "not set up")}]}


@app.post("/plugin/release")
async def release(body: Any = Body(default={})):
    if _busy > 0:
        raise HTTPException(status_code=409, detail="reading a page -- try again in a moment")
    return {"released": release_engine()}


@app.get("/plugin/logs")
async def logs(tail: int = 200):
    try:
        lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-max(1, min(tail, 5000)):]
    except OSError:
        lines = []
    return {"logs": "\n".join(lines)}


def main() -> None:
    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8107)
    a = ap.parse_args()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=LOG, level=logging.INFO, format="%(asctime)s %(message)s")
    threading.Thread(target=_unload_idle, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
