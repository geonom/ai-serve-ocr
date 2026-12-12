# ai-serve-ocr

Reads the text in scans and photos of pages on the CPU, for [ai-serve](https://github.com/geonom/ai-serve) – with
[RapidOCR](https://github.com/RapidAI/RapidOCR) (PP-OCR models on ONNX Runtime). No graphics card, no system
packages: `setup.sh` installs ready-made Python packages for macOS, Linux and Windows, and the models come inside
RapidOCR's package (about 30 MB) – nothing is downloaded while it runs.

```bash
# in your ai-serve folder
./ai-serve plugin add https://github.com/geonom/ai-serve-ocr     # clones into plugins/, runs setup.sh after you confirm
```

Or from ai-serve's dashboard: *Apps & Services → Plugins → Text recognition (OCR) → Install*.

## What it does in ai-serve

ai-serve's `/api/ocr` (used by the assistant's document reading) takes this plugin

- when you ask for it: `"engine": "text"` with mode `content` or `markdown`;
- by itself, when the machine has no graphics card (Mac or NVIDIA/AMD) and the mode is `content` or `markdown`.

It gives plain text, line by line in reading order – no tables as Markdown, no fields. Structured extraction
(`mode: "structured"` with a template) stays with ai-serve's document model.

## Measured

2026-12-12 on a Ryzen 5 5600X (6 cores), one page of German text (an invoice with umlauts, ß, € amounts, dates):

| Page | Time | Wrong characters |
|---|---|---|
| clean, rendered | 0.5 s | none |
| the same, tilted 1.5°, blurred, smaller, with noise | 0.4 s | 1.1 % ("Muller" for "Müller", two missing spaces, one missing dot) |

Through ai-serve: the first page 2.4 s (the plugin starts and loads), then about 0.7 s per page; a PDF of two pages
1.2 s. These were rendered test pages, not real scans or phone photos – those are harder. Not tried on a Mac or on
Windows yet.

## The plugin's interface

The manifest (`llama-serve.service.json`) declares the capability `ocr`:

- `GET /v1/catalog` → `{"data": [{"id": "rapidocr", "available", "languages", ...}]}`
- `POST /v1/recognize` `{"images_base64": [...]}` (PNG, JPEG, WebP, TIFF, BMP or GIF; at most 100 per call, 40 MB
  each) → `{"pages": [{"text", "lines": [{"text", "box", "score"}]}]}`, one per image in order
- `/plugin/status`, `/plugin/release` (unloads the engine; it also unloads itself after 5 minutes unused),
  `/plugin/logs`

Images pass through memory only; they are never stored or logged.

## Tests

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/python -m pytest -q       # a fake engine: no RapidOCR, no network needed
```

`tests/test_ai_serve_contract.py` reads this plugin's answers with ai-serve's own rules (from a checkout of ai-serve
next to it, or `AI_SERVE_CORE`).

## Licence

This plugin: AGPL-3.0 (`LICENSE`). RapidOCR and its PP-OCR models: Apache-2.0.
