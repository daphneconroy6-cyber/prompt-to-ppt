"""
Prompt Factory — builds every system/user prompt pair for the Grok pipeline.

Design rules baked into every prompt:
- Strict JSON output, schema-typed, no markdown outside JSON.
- Audience-specific, modern presentation quality.
- No fabricated citations; if research is missing, citations must be empty.
- Short, powerful bullets (<=4 per slide, <=14 words each).
- No paragraph walls; use storytelling hooks and concrete examples.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ..models.request_models import PresentationRequest
from ..models.slide_models import DeckStrategy, ResearchResult, SlideOutline


# --------------------------------------------------------------------------- #
# Shared building blocks
# --------------------------------------------------------------------------- #

STYLE_DESCRIPTIONS = {
    "liquid_glass": (
        "dark futuristic gradient backgrounds, translucent glass cards, soft "
        "rounded rectangles, bright accent gradients, Apple-like visual feel"
    ),
    "corporate_blue": (
        "clean McKinsey/BCG-style corporate deck, deep navy + white, strong "
        "typography, structured grids, executive tone"
    ),
    "startup_dark": (
        "YC/investor pitch deck, bold dark backgrounds, punchy accents, "
        "product-led narrative"
    ),
    "minimal_white": (
        "Apple keynote minimalism, plenty of whitespace, thin type, single "
        "focal element per slide"
    ),
    "premium_gradient": (
        "luxurious saturated gradients, editorial typography, magazine layout"
    ),
    "education_clean": (
        "clear educational deck, friendly icons, numbered structure, classroom-ready"
    ),
    "investor_pitch": (
        "VC-ready pitch deck: problem, solution, market, traction, ask. Numbers-first."
    ),
}

_LAYOUT_TYPES = [
    "title_hero", "agenda_cards", "section_divider",
    "image_left_text_right", "image_right_text_left",
    "big_number_stats", "three_cards", "four_quadrants",
    "timeline", "process_steps", "quote_slide", "comparison_table",
    "problem_solution", "framework_grid", "summary_cards",
    "thank_you", "references",
]

_SLIDE_TYPES = [
    "title", "hook", "agenda", "section_divider", "content",
    "data", "framework", "process", "case_study", "comparison",
    "quote", "summary", "cta", "thank_you", "references",
]


def _style_description(style: str) -> str:
    return STYLE_DESCRIPTIONS.get(style, STYLE_DESCRIPTIONS["liquid_glass"])


def _base_system_prompt(role_line: str, style: str, language: str) -> str:
    return (
        f"{role_line}\n"
        f"Target visual style: {style} ({_style_description(style)}).\n"
        f"Write in {language}.\n"
        "Always respond with STRICT JSON that matches the requested schema.\n"
        "Do NOT include markdown, code fences, commentary, or any text outside the JSON.\n"
        "Do NOT fabricate statistics, quotes, or citations.\n"
        "Use concrete, audience-appropriate examples over generic fluff.\n"
        "Bullet copy must be short, punchy, and boardroom-quality."
    )


def _presentation_context(req: PresentationRequest, slide_count: int) -> Dict[str, Any]:
    return {
        "topic": req.topic,
        "title": req.title or "",
        "audience": req.audience or "",
        "tone": req.tone or "",
        "slide_count": slide_count,
        "language": req.language or "English",
        "style": req.style.value if hasattr(req.style, "value") else str(req.style),
        "brand_name": req.brand_name or "",
        "detail_level": req.detail_level.value if hasattr(req.detail_level, "value") else str(req.detail_level),
        "include_images": req.include_images,
        "include_speaker_notes": req.include_speaker_notes,
        "include_research": req.include_research,
        "include_citations": req.include_citations,
    }


def _dumps(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)


# --------------------------------------------------------------------------- #
# 1. Strategy prompt
# --------------------------------------------------------------------------- #


def build_strategy_prompt(req: PresentationRequest, slide_count: int) -> Dict[str, str]:
    schema = {
        "audience_profile": "string: vivid 2-3 sentence description of who is in the room",
        "presentation_goal": "string: single clear outcome the audience should walk away with",
        "story_arc": "string: narrative spine in 3-6 beats, e.g. 'Tension -> Evidence -> Shift -> Call'",
        "tone_map": "string: adjectives describing voice (e.g. 'bold, data-backed, optimistic')",
        "key_message": "string: 1 sentence the audience must remember",
        "call_to_action": "string: the exact next step the audience should take",
        "visual_direction": "string: art direction cues (color, imagery, layout feel)",
        "slide_category_plan": [
            "array of slide categories in order, length == slide_count, each one of:",
            _SLIDE_TYPES,
        ],
    }

    ctx = _presentation_context(req, slide_count)
    system = _base_system_prompt(
        "You are a world-class presentation strategist (McKinsey + Apple keynote).",
        ctx["style"],
        ctx["language"],
    )
    user = (
        "Design the overall strategy for this presentation.\n\n"
        f"Presentation context:\n{_dumps(ctx)}\n\n"
        f"Return JSON exactly matching this schema (keys required, no extras):\n{_dumps(schema)}\n\n"
        "Rules:\n"
        f"- slide_category_plan MUST have exactly {slide_count} items.\n"
        "- First item must be 'title'.\n"
        f"- Last item must be 'thank_you' (or 'references' if include_citations is true and slide_count >= 10).\n"
        "- Include at least one 'hook' and one 'summary' slide.\n"
        "- Use 'data' for insight-rich slides when research is enabled.\n"
        "- Return ONLY the JSON object. No preamble."
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 2. Research prompt
# --------------------------------------------------------------------------- #


def build_research_prompt(
    req: PresentationRequest,
    *,
    slide_focus: Optional[str] = None,
) -> Dict[str, str]:
    schema = {
        "topic_summary": "string: 3-5 sentence grounded overview",
        "key_facts": ["array of short factual statements, each <= 30 words"],
        "statistics": ["array of 'metric: value (year, source title)' strings"],
        "trends": ["array of 3-6 meaningful current trends, short phrases"],
        "sources": [
            {
                "title": "string",
                "url": "string (absolute URL)",
                "publisher": "string|null",
                "date": "string|null (YYYY or YYYY-MM)",
                "summary": "string: 1-2 sentence source summary",
            }
        ],
    }
    ctx = _presentation_context(req, slide_count=req.slide_count or 12)
    scope_line = (
        f"Focus the research on this slide: {slide_focus!r}."
        if slide_focus
        else "Research the full topic holistically."
    )
    system = _base_system_prompt(
        "You are a senior research analyst. Prioritize authoritative, recent sources.",
        ctx["style"],
        ctx["language"],
    )
    user = (
        f"Topic: {ctx['topic']}\n"
        f"Audience: {ctx['audience']}\n"
        f"{scope_line}\n\n"
        "Rules:\n"
        "- Only include facts you can attribute to a real source. If unsure, omit.\n"
        "- Prefer the last 24 months unless the question is historical.\n"
        "- Do NOT invent URLs. Only cite sources you actually used.\n"
        "- Keep statistics precise; include units and year.\n\n"
        f"Schema:\n{_dumps(schema)}\n\n"
        "Return ONLY the JSON object."
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 3. Outline prompt
# --------------------------------------------------------------------------- #


def build_outline_prompt(
    req: PresentationRequest,
    slide_count: int,
    strategy: Optional[DeckStrategy] = None,
    research: Optional[ResearchResult] = None,
) -> Dict[str, str]:
    schema = {
        "title": "string: final deck title",
        "subtitle": "string: optional deck subtitle",
        "slides": [
            {
                "slide_number": "int, 1-based",
                "slide_type": f"one of {_SLIDE_TYPES}",
                "title": "string, max 10 words",
                "objective": "string, what this slide achieves in one sentence",
                "key_message": "string, the single takeaway (1 sentence)",
                "content_angle": "string, the angle / framing for this slide",
                "suggested_visual": "string, 1-sentence description of the ideal visual",
                "image_keywords": ["array of 3-6 short search keywords"],
                "chart_needed": "boolean",
                "speaker_note_intent": "string, what the speaker should emphasize",
            }
        ],
    }

    ctx = _presentation_context(req, slide_count)
    strat_json = strategy.model_dump() if strategy else {}
    research_summary = (
        {
            "topic_summary": research.topic_summary,
            "n_facts": len(research.key_facts),
            "n_sources": len(research.sources),
        }
        if research
        else {}
    )

    system = _base_system_prompt(
        "You are a presentation architect building the outline for a premium deck.",
        ctx["style"],
        ctx["language"],
    )
    user = (
        f"Presentation context:\n{_dumps(ctx)}\n\n"
        f"Strategy:\n{_dumps(strat_json)}\n\n"
        f"Research signal:\n{_dumps(research_summary)}\n\n"
        f"Produce exactly {slide_count} slides.\n"
        "Required structure:\n"
        "  1) Title slide\n"
        "  2) A hook slide near the top (stat, question, or provocation)\n"
        "  3) Agenda / roadmap\n"
        "  4) Main content (with data/framework/case_study/comparison as helpful)\n"
        "  5) Summary\n"
        "  6) Call-to-action\n"
        "  7) Thank-you slide\n"
        "  8) References slide if include_citations is true and research is used\n\n"
        "Slide titles must be specific and vivid (never 'Introduction' or 'Overview').\n"
        "image_keywords must be concrete photography terms, never abstract.\n\n"
        f"Schema:\n{_dumps(schema)}\n\n"
        "Return ONLY the JSON object."
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 4. Slide writer prompt
# --------------------------------------------------------------------------- #


def build_slide_writer_prompt(
    req: PresentationRequest,
    slide: SlideOutline,
    *,
    strategy: Optional[DeckStrategy] = None,
    research: Optional[ResearchResult] = None,
    per_slide_research: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    schema = {
        "slide_number": "int",
        "slide_type": "string",
        "title": "string, <= 10 words, specific and punchy",
        "subtitle": "string|null, <= 16 words",
        "bullets": ["array of up to 4 strings, each <= 14 words, no periods"],
        "body_text": "string|null, optional short paragraph for quote/section slides only",
        "speaker_notes": "string, 3-6 sentences the speaker should say verbatim-ready",
        "visual_prompt": "string, concrete description of the ideal accompanying visual",
        "image_search_query": "string, 2-5 stock-photography words",
        "layout_name": f"one of {_LAYOUT_TYPES}",
        "emphasis_phrase": "string|null, 2-6 words to visually highlight",
        "footer_text": "string|null",
        "citations": [
            {"source_title": "string", "url": "string (must exist in research sources)"}
        ],
    }

    ctx = _presentation_context(req, slide_count=req.slide_count or 12)
    outline_json = slide.model_dump()
    strat_json = strategy.model_dump() if strategy else {}
    research_json = (
        {
            "key_facts": research.key_facts[:20],
            "statistics": research.statistics[:20],
            "sources": [s.model_dump() for s in research.sources[:20]],
        }
        if research
        else {}
    )
    per_slide_json = per_slide_research or {}

    system = _base_system_prompt(
        "You are a top-tier presentation copywriter. Every word earns its place.",
        ctx["style"],
        ctx["language"],
    )
    user = (
        f"Deck context:\n{_dumps(ctx)}\n\n"
        f"Strategy:\n{_dumps(strat_json)}\n\n"
        f"This slide's outline:\n{_dumps(outline_json)}\n\n"
        f"Global research (for grounding; never copy verbatim):\n{_dumps(research_json)}\n\n"
        f"Per-slide research:\n{_dumps(per_slide_json)}\n\n"
        "Writing rules:\n"
        "- Maximum 4 bullets, each <= 14 words, no trailing period.\n"
        "- Title max 10 words, vivid and specific.\n"
        "- Speaker notes must be natural spoken language, 3-6 sentences.\n"
        "- If include_citations is false, citations MUST be [].\n"
        "- Citations may ONLY reference URLs present in the provided sources list.\n"
        "- Never invent numbers. If no supporting fact is in research, omit the stat.\n"
        "- layout_name must match slide_type semantically (e.g. title->title_hero,\n"
        "  data->big_number_stats, agenda->agenda_cards, references->references).\n\n"
        f"Schema:\n{_dumps(schema)}\n\n"
        "Return ONLY the JSON object for this single slide."
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 5. Critic prompt
# --------------------------------------------------------------------------- #


def build_critic_prompt(deck: Dict[str, Any]) -> Dict[str, str]:
    schema = {
        "overall_score": "float 0.0-10.0",
        "is_compelling": "boolean",
        "issues": ["array of concise problem statements"],
        "suggested_edits": [
            {
                "slide_number": "int",
                "field": "one of: title | bullets | speaker_notes | layout_name | visual_prompt",
                "new_value": "string or array, replacement to apply",
                "reason": "string: why this edit improves the deck",
            }
        ],
        "revise": "boolean: true if a revision pass is strongly recommended",
    }
    system = _base_system_prompt(
        "You are a ruthless but fair presentation critic for C-level decks.",
        "liquid_glass",
        "English",
    )
    user = (
        "Review this deck and produce structured feedback.\n\n"
        "Check for:\n"
        "- Compelling flow and story arc\n"
        "- Logical sequence and no repetition\n"
        "- Supported claims (no hallucinated stats)\n"
        "- Audience targeting\n"
        "- Slide title strength\n"
        "- Bullet concision (<=4 bullets, <=14 words)\n"
        "- Useful speaker notes\n"
        "- Relevant visuals\n"
        "- Strong conclusion and CTA\n\n"
        f"Deck to review:\n{_dumps(deck)}\n\n"
        f"Return ONLY JSON matching:\n{_dumps(schema)}"
    )
    return {"system": system, "user": user}


def build_improve_outline_prompt(
    topic: str,
    outline: List[Dict[str, Any]],
    *,
    audience: Optional[str] = None,
    tone: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, str]:
    schema = {
        "outline": [
            {
                "slide_number": "int",
                "slide_type": f"one of {_SLIDE_TYPES}",
                "title": "string",
                "objective": "string",
                "key_message": "string",
                "content_angle": "string",
                "suggested_visual": "string",
                "image_keywords": ["array of short keywords"],
                "chart_needed": "boolean",
                "speaker_note_intent": "string",
            }
        ],
        "change_log": ["array of 1-line summaries of what was improved"],
    }
    system = _base_system_prompt(
        "You are a critic improving a deck outline. Keep structure, sharpen content.",
        "liquid_glass",
        "English",
    )
    user = (
        f"Topic: {topic}\n"
        f"Audience: {audience or 'unspecified'}\n"
        f"Tone: {tone or 'unspecified'}\n"
        f"Reviewer notes: {notes or 'none'}\n\n"
        f"Existing outline:\n{_dumps(outline)}\n\n"
        "Tasks:\n"
        "- Tighten weak titles; make them specific.\n"
        "- Fix ordering issues and remove redundancy.\n"
        "- Ensure strong hook near the start and a clear CTA at the end.\n"
        "- Improve image_keywords to be concrete photography terms.\n\n"
        f"Return ONLY JSON matching:\n{_dumps(schema)}"
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 6. Design prompt
# --------------------------------------------------------------------------- #


def build_design_prompt(outline: List[Dict[str, Any]], style: str) -> Dict[str, str]:
    schema = {
        "layouts": [
            {
                "slide_number": "int",
                "layout_name": f"one of {_LAYOUT_TYPES}",
                "reason": "string, short rationale",
            }
        ]
    }
    system = _base_system_prompt(
        "You are a senior presentation designer mapping content to visual layouts.",
        style,
        "English",
    )
    user = (
        "Assign the best layout to each slide from the allowed list.\n"
        "Rules:\n"
        "- First slide => title_hero.\n"
        "- Agenda => agenda_cards.\n"
        "- Data-heavy => big_number_stats.\n"
        "- Process => process_steps.\n"
        "- Comparison => comparison_table or problem_solution.\n"
        "- Frameworks => framework_grid or four_quadrants.\n"
        "- Summary => summary_cards.\n"
        "- References => references.\n"
        "- Thank you => thank_you.\n\n"
        f"Outline:\n{_dumps(outline)}\n\n"
        f"Return ONLY JSON matching:\n{_dumps(schema)}"
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 7. JSON repair prompt
# --------------------------------------------------------------------------- #


def build_json_repair_prompt(broken: str, expected_schema_hint: str = "") -> Dict[str, str]:
    system = (
        "You are a JSON repair service. The user will paste text that should be JSON "
        "but is malformed. Return a single valid JSON document that best represents "
        "the intended content. Output MUST be valid JSON. No prose. No markdown."
    )
    schema_note = (
        f"\nExpected schema hint:\n{expected_schema_hint}\n"
        if expected_schema_hint
        else ""
    )
    user = (
        "Fix this broken JSON. If content is ambiguous, choose the minimal valid interpretation."
        f"{schema_note}\n\n"
        f"Broken text:\n<<<\n{broken}\n>>>\n\n"
        "Return ONLY the repaired JSON."
    )
    return {"system": system, "user": user}


# --------------------------------------------------------------------------- #
# 8. Image keyword prompt (fast model)
# --------------------------------------------------------------------------- #


def build_image_keyword_prompt(
    slide_title: str,
    slide_type: str,
    context: Optional[str] = None,
) -> Dict[str, str]:
    schema = {
        "query": "string, 2-5 stock-photography words, concrete and visual",
        "alt_text": "string, <= 20 words, describes the ideal image",
    }
    system = (
        "You generate clean stock-photo search queries. "
        "Respond with STRICT JSON only."
    )
    user = (
        f"Slide title: {slide_title}\n"
        f"Slide type: {slide_type}\n"
        f"Context: {context or 'n/a'}\n\n"
        "Rules:\n"
        "- Prefer concrete nouns over abstract concepts.\n"
        "- Avoid brand names and people's real names.\n"
        "- Avoid words like 'banner', 'illustration', 'vector'.\n\n"
        f"Schema:\n{_dumps(schema)}\n\n"
        "Return ONLY JSON."
    )
    return {"system": system, "user": user}
