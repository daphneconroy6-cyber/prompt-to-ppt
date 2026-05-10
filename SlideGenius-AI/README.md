# SlideGenius AI

**Local-first, AI-powered PowerPoint generation** — takes a topic and returns a
premium, research-backed, image-rich `.pptx` deck that looks like a modern
consulting deck, investor pitch, or Apple-style keynote.

SlideGenius AI is built to compete with products like Beautiful.ai, Gamma, Tome,
and Canva Presentations — except everything runs **locally on your machine**,
driven by **Grok/xAI** as the intelligence engine and **python-pptx** as the
rendering engine.

---

## Features

- Local-first: no data leaves your box except calls to the configured APIs.
- Secure: all secrets loaded from `.env`, never hardcoded, never logged in full.
- Multi-model Grok routing (planner / research / writer / critic / design / fast / JSON-repair).
- Deep research pipeline with optional **Grok web search** and **per-slide research**.
- Premium PowerPoint layouts: title hero, agenda cards, big-number stats, three cards,
  four quadrants, timeline, process steps, quote, comparison, problem/solution,
  framework grid, summary cards, references, and more.
- Multiple themes: `liquid_glass`, `corporate_blue`, `startup_dark`, `minimal_white`,
  `premium_gradient`, `education_clean`, `investor_pitch`.
- Multi-provider image sourcing: Unsplash → Pexels → Pixabay → OpenVerse with
  graceful fallback to an elegant procedural placeholder.
- Speaker notes, citations, slide numbers, footers, section dividers.
- FastAPI backend with clean JSON API and safe file download.
- Critic pass to tighten the deck before rendering.

---

## Folder Structure

```
SlideGenius-AI/
  run.py
  README.md
  .env.example
  .gitignore
  requirements.txt
  backend/
    app/
      main.py
      core/        # config, logging, security, exceptions
      api/routes/  # health, generate, download, preview-outline, improve-outline
      models/      # pydantic request/response/slide models
      services/    # grok_client, model_router, prompt_factory, research,
                   # outline, slide_writer, critic, image, ppt, theme, export
      ppt/         # layouts, themes, components, slide_renderer, notes
      utils/       # file, json, text, image, color, retry helpers
  output/          # generated .pptx files
  uploads/         # user uploads
  temp_images/     # downloaded/cached images
  cache/           # AI/response cache
```

---

## Setup

### 1. Python version

Python **3.11+** is required.

### 2. Create a virtual environment

```bash
python3.11 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows
```

### 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment

```bash
cp .env.example .env
# Open .env and paste your XAI_API_KEY (and any image-provider keys you have).
```

The only **required** key is `XAI_API_KEY`. Image provider keys are optional —
the app gracefully falls back through providers and then to a procedural
placeholder if none are configured.

---

## Run

Either of these works:

```bash
python run.py
```

or:

```bash
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000` with Swagger docs at
`http://localhost:8000/docs`.

---

## API

### `GET /api/health`

Returns app status and whether required directories exist. Never returns secrets.

### `POST /api/generate-ppt`

Generate a full presentation.

### `GET /api/download/{filename}`

Download a generated `.pptx`. Path-traversal-safe.

### `POST /api/preview-outline`

Returns only the AI outline, without rendering a PPT. Fast and cheap.

### `POST /api/improve-outline`

Takes an outline and runs the critic model to tighten / improve it.

---

## Sample request

```bash
curl -X POST "http://localhost:8000/api/generate-ppt" \
  -H "Content-Type: application/json" \
  -d '{
    "topic": "Future of AI in Education",
    "title": "AI-Powered Learning: The Next Revolution",
    "audience": "college students and startup founders",
    "tone": "inspiring and futuristic",
    "slide_count": 12,
    "language": "English",
    "style": "liquid_glass",
    "brand_name": "SlideGenius AI",
    "include_images": true,
    "include_speaker_notes": true,
    "include_research": true,
    "include_citations": true
  }'
```

Response:

```json
{
  "filename": "SlideGenius_AI-Future_of_AI_in_Education-20260510-103045.pptx",
  "download_url": "/api/download/SlideGenius_AI-Future_of_AI_in_Education-20260510-103045.pptx",
  "slide_count": 12,
  "generation_time_seconds": 47.3,
  "used_research": true,
  "used_images": true,
  "warnings": []
}
```

---

## Generation Pipeline

1. **Validate** — topic, slide count (clamped to `MIN_SLIDE_COUNT`..`MAX_SLIDE_COUNT`),
   style, language, colors. Ensure output/temp folders exist.
2. **Strategy** — Grok planner model decides the story arc, tone map, audience
   profile, key message, CTA, and visual direction.
3. **Research** — if enabled, Grok research model (with web search) gathers
   facts, stats, and sources. Per-slide research optional.
4. **Outline** — Grok planner produces a slide-by-slide outline including
   type, title, objective, key message, image keywords, and chart hints.
5. **Write** — Grok writer fills each slide: title, bullets, body, speaker
   notes, visual prompt, citations. Rules enforce short powerful bullets, no
   paragraph blocks, no hallucinated facts.
6. **Critic** — Grok critic reviews deck-wide quality. If issues are found the
   writer model revises the deck once.
7. **Design** — deterministic + Grok design mapping chooses a layout for each
   slide (`title_hero`, `three_cards`, `big_number_stats`, etc.).
8. **Images** — Grok fast model generates search keywords; image service tries
   Unsplash → Pexels → Pixabay → OpenVerse. Downloads, validates, resizes.
9. **PPT build** — `python-pptx` renders a 16:9 deck with the selected theme,
   glass cards, backgrounds, typography, slide numbers, footers, speaker notes,
   and a references slide when applicable.
10. **Export** — saved to `output/` and returned as a safe download URL.

---

## Themes

Edit `style` in the request to choose a theme. Available themes:

- `liquid_glass` (default)
- `corporate_blue`
- `startup_dark`
- `minimal_white`
- `premium_gradient`
- `education_clean`
- `investor_pitch`

You can also pass `brand_colors` as a list of hex strings to override the theme's
primary/secondary/accent.

---

## Changing Grok models

Update the relevant variables in `.env`:

```
GROK_PLANNER_MODEL=grok-4.3
GROK_RESEARCH_MODEL=grok-4.3
GROK_WRITER_MODEL=grok-4.3
GROK_FAST_MODEL=grok-4-fast-non-reasoning
GROK_CRITIC_MODEL=grok-4.3
GROK_DESIGN_MODEL=grok-4.3
GROK_JSON_REPAIR_MODEL=grok-4-fast-non-reasoning
```

The model router reads these at runtime — no code changes required.

---

## Security

- Never commit your `.env`. It is already in `.gitignore`.
- API keys are masked in logs (first 4 + last 4 chars only).
- The download endpoint rejects path traversal.
- FastAPI validates all request payloads through Pydantic.
- Generated `.pptx`, uploads, and temp images are ignored by git.

### Rotating API keys

1. Revoke the old key in the provider dashboard (xAI, Unsplash, etc.).
2. Update the value in your local `.env`.
3. Restart `python run.py`. That is all.

---

## Generated file storage

- Decks are written to `output/` with a sanitized filename.
- Downloaded images are cached in `temp_images/`.
- None of these directories are committed.

---

## Troubleshooting

- **`MissingAPIKeyError: XAI_API_KEY`** — set the key in `.env` and restart.
- **`ImageProviderError` for every slide** — you have no image provider keys
  configured. The deck will still render with procedural placeholder visuals.
- **`AIResponseError: invalid JSON`** — SlideGenius automatically retries via
  the JSON repair model. If it still fails, check the raw AI output logs and
  try a higher-capacity model for `GROK_JSON_REPAIR_MODEL`.
- **Fonts look different** — `python-pptx` references fonts by name; if Aptos
  is unavailable on the viewer's machine the renderer falls back to Calibri
  then Arial. This is expected and does not affect layout.
- **`Port 8000 already in use`** — set `APP_PORT=8010` (or similar) in `.env`.

---

## License / Notes

This project uses third-party APIs (xAI, Unsplash, Pexels, Pixabay, OpenVerse).
You are responsible for complying with each provider's terms and for properly
attributing images in presentations you distribute.
