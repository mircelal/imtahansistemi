"""İmtahan mövzularının AI ilə strukturlaşdırılması və kurs brendli PNG poster generasiyası."""

from __future__ import annotations

import asyncio
import base64
import html as html_lib
import json
import logging
import re
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.entities import Course, ExamTopicPack
from app.services.ai_settings_store import resolve_ai_settings
from app.services.storage import StorageService

logger = logging.getLogger(__name__)

POSTER_THEMES: dict[str, dict[str, str]] = {
    "emerald_gold": {
        "label": "Yaşıl və Qızılı",
        "bg": "linear-gradient(155deg, #062c22 0%, #0b4a38 52%, #052019 100%)",
        "card_bg": "rgba(255, 255, 255, 0.08)",
        "card_border": "rgba(245, 199, 107, 0.28)",
        "title_color": "#ffffff",
        "sub_color": "#d6f2e8",
        "accent": "#f5c76b",
        "accent_text": "#1b1404",
        "item_color": "#f2fbf7",
        "footer_bg": "rgba(0, 0, 0, 0.34)",
        "footer_border": "rgba(245, 199, 107, 0.35)",
        "footer_text": "#eaf7f1",
        "logo_bg": "rgba(255, 255, 255, 0.96)",
    },
    "royal_blue": {
        "label": "Klassik Mavi",
        "bg": "linear-gradient(155deg, #0b1b3a 0%, #14356e 54%, #09142b 100%)",
        "card_bg": "rgba(255, 255, 255, 0.09)",
        "card_border": "rgba(125, 211, 252, 0.30)",
        "title_color": "#ffffff",
        "sub_color": "#d7e8ff",
        "accent": "#38bdf8",
        "accent_text": "#062033",
        "item_color": "#f1f6ff",
        "footer_bg": "rgba(0, 0, 0, 0.35)",
        "footer_border": "rgba(56, 189, 248, 0.35)",
        "footer_text": "#e6f1ff",
        "logo_bg": "rgba(255, 255, 255, 0.96)",
    },
    "clean_light": {
        "label": "Minimalist Ağ",
        "bg": "linear-gradient(160deg, #f8fafc 0%, #eef6f2 55%, #ffffff 100%)",
        "card_bg": "#ffffff",
        "card_border": "rgba(15, 118, 110, 0.16)",
        "title_color": "#0f172a",
        "sub_color": "#475569",
        "accent": "#0f766e",
        "accent_text": "#ffffff",
        "item_color": "#1e293b",
        "footer_bg": "#0f172a",
        "footer_border": "rgba(15, 118, 110, 0.45)",
        "footer_text": "#f8fafc",
        "logo_bg": "#ffffff",
    },
    "sunset_warm": {
        "label": "Modern Bənövşəyi",
        "bg": "linear-gradient(155deg, #24113d 0%, #431d6b 52%, #1a0b2e 100%)",
        "card_bg": "rgba(255, 255, 255, 0.09)",
        "card_border": "rgba(251, 191, 36, 0.28)",
        "title_color": "#ffffff",
        "sub_color": "#eadcff",
        "accent": "#fbbf24",
        "accent_text": "#231203",
        "item_color": "#f8f2ff",
        "footer_bg": "rgba(0, 0, 0, 0.36)",
        "footer_border": "rgba(251, 191, 36, 0.35)",
        "footer_text": "#f5ebff",
        "logo_bg": "rgba(255, 255, 255, 0.96)",
    },
}


def fallback_structure_topics(
    raw_text: str,
    title: str | None = None,
    grade_level: int | None = None,
) -> dict[str, Any]:
    """AI açarı olmadıqda və ya cavab pozulduqda mətni səliqəli fənn/mövzu bloklarına bölür."""
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    sections: list[dict[str, Any]] = []
    cur_subject = "İmtahan mövzuları"
    cur_items: list[str] = []

    bullet_re = re.compile(r"^(?:[-•*–—]|\d+[.)])\s+")

    def flush():
        nonlocal cur_items
        if cur_items:
            sections.append({"subject": cur_subject, "items": cur_items})
            cur_items = []

    for ln in lines:
        if bullet_re.match(ln):
            cleaned = bullet_re.sub("", ln).strip()
            if cleaned:
                cur_items.append(cleaned)
            continue

        # "Riyaziyyat: Natural ədədlər, Kəsrlər" kimi tək sətir
        if ":" in ln:
            left, right = ln.split(":", 1)
            left = left.strip()
            right = right.strip()
            if 1 < len(left) <= 60:
                flush()
                cur_subject = left
                if right:
                    parts = [p.strip() for p in re.split(r"[;•]|\s+-\s+", right) if p.strip()]
                    if len(parts) == 1 and "," in parts[0] and len(parts[0]) > 25:
                        parts = [p.strip() for p in parts[0].split(",") if p.strip()]
                    cur_items.extend(parts)
                continue

        # Qısa başlıq sətri (məs. "Azərbaycan dili")
        if len(ln) <= 45 and not ln.endswith(".") and (not cur_items or len(ln.split()) <= 4):
            if cur_items:
                flush()
                cur_subject = ln
                continue
            elif cur_subject == "İmtahan mövzuları" and len(lines) > 1:
                cur_subject = ln
                continue

        cur_items.append(ln)

    flush()
    if not sections:
        sections = [{"subject": "Mövzular", "items": [raw_text.strip() or "Mövzu daxil edilməyib"]}]

    badge = f"{grade_level}-ci sinif" if grade_level else "İmtahan proqramı"
    return {
        "headline": (title or "İmtahan Mövzuları").strip(),
        "badge": badge,
        "sections": sections,
    }


def _extract_json_object(text: str) -> dict[str, Any] | None:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    start = s.find("{")
    end = s.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(s[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def normalize_structured(data: Any, fallback_title: str, grade_level: int | None) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {
            "headline": fallback_title or "İmtahan Mövzuları",
            "badge": f"{grade_level}-ci sinif" if grade_level else "İmtahan proqramı",
            "sections": [],
        }
    headline = str(data.get("headline") or fallback_title or "İmtahan Mövzuları").strip()[:160]
    badge = str(
        data.get("badge") or (f"{grade_level}-ci sinif" if grade_level else "İmtahan proqramı")
    ).strip()[:64]
    raw_secs = data.get("sections") if isinstance(data.get("sections"), list) else []
    sections: list[dict[str, Any]] = []
    for sec in raw_secs:
        if not isinstance(sec, dict):
            continue
        subj = str(sec.get("subject") or "Mövzular").strip()[:100]
        raw_items = sec.get("items") if isinstance(sec.get("items"), list) else []
        items = [str(it).strip()[:220] for it in raw_items if str(it).strip()]
        if items:
            sections.append({"subject": subj, "items": items})
    return {"headline": headline, "badge": badge, "sections": sections}


async def structure_topic_text_with_ai(
    db: AsyncSession,
    raw_text: str,
    title: str | None = None,
    grade_level: int | None = None,
) -> tuple[dict[str, Any], bool]:
    """Mətni ChatGPT/AI ilə poster üçün səliqəli struktura salır. (data, used_ai) qaytarır."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return fallback_structure_topics("", title, grade_level), False

    ai = await resolve_ai_settings(db)
    if not ai.api_key:
        return fallback_structure_topics(cleaned, title, grade_level), False

    sys_prompt = (
        "Sən Azərbaycan təhsil mərkəzləri üçün imtahan mövzusu posteri redaktorusan. "
        "Verilən mətni səliqəli, qısa, imla səhvsiz Azərbaycan dilində strukturlaşdır. "
        "Heç bir mövzunu itirmə, yalnız artıq simvolları təmizlə və fənnlər üzrə qruplaşdır. "
        "YALNIZ bu JSON formatını qaytar (əlavə izah yazma): "
        '{"headline": "qısa cəlbedici başlıq", "badge": "məs: 9-cu sinif · Sınaq", '
        '"sections": [{"subject": "Fənn adı", "items": ["Mövzu 1", "Mövzu 2"]}]}'
    )
    user_prompt = (
        f"Başlıq: {title or '(yoxdur)'}\n"
        f"Sinif: {f'{grade_level}-ci sinif' if grade_level else 'Ümumi'}\n"
        f"Mövzu mətni:\n{cleaned[:8000]}"
    )

    url = f"{ai.base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {ai.api_key}",
        "Content-Type": "application/json",
    }
    body: dict[str, Any] = {
        "model": ai.model,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 1600,
    }
    if ai.provider != "anthropic":
        body["temperature"] = 0.2

    try:
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, headers=headers, content=json.dumps(body))
        if resp.status_code >= 400:
            logger.warning("AI topic structure HTTP %s: %s", resp.status_code, resp.text[:250])
            return fallback_structure_topics(cleaned, title, grade_level), False
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        parsed = _extract_json_object(content)
        norm = normalize_structured(parsed, title or "İmtahan Mövzuları", grade_level)
        if not norm["sections"]:
            return fallback_structure_topics(cleaned, title, grade_level), False
        return norm, True
    except Exception as exc:  # noqa: BLE001
        logger.warning("AI topic structure failed, falling back: %s", exc)
        return fallback_structure_topics(cleaned, title, grade_level), False


def load_course_logo_data_uri(course: Course | None) -> str | None:
    if course is None or not course.logo_object_key:
        return None
    try:
        cfg = get_settings()
        raw = StorageService().get_bytes(cfg.minio_bucket_uploads, course.logo_object_key)
        if not raw:
            return None
        ctype = course.logo_content_type or "image/png"
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{ctype};base64,{b64}"
    except Exception as exc:  # noqa: BLE001
        logger.warning("Course logo load failed (course_id=%s): %s", getattr(course, "id", None), exc)
        return None


def build_poster_html(
    pack: ExamTopicPack,
    course: Course | None,
    *,
    theme_key: str | None = None,
    aspect: str = "post",
    custom_note: str | None = None,
    logo_data_uri: str | None = None,
) -> str:
    """Kurs loqosu, ünvanı və əlaqə nömrəsi ilə 1080px yüksək keyfiyyətli HTML poster qurur."""
    theme = POSTER_THEMES.get(theme_key or pack.default_theme or "emerald_gold") or POSTER_THEMES["emerald_gold"]
    is_story = aspect == "story"
    width = 1080
    min_height = 1920 if is_story else 1350

    structured = normalize_structured(pack.structured_json, pack.title, pack.grade_level)
    if not structured["sections"]:
        structured = fallback_structure_topics(pack.raw_text, pack.title, pack.grade_level)

    headline = html_lib.escape(structured["headline"] or pack.title)
    badge = html_lib.escape(structured["badge"] or (f"{pack.grade_level}-ci sinif" if pack.grade_level else "İmtahan mövzuları"))
    subtitle = html_lib.escape((pack.subtitle or "").strip())
    date_label = html_lib.escape((pack.exam_date_label or "").strip())
    course_name = html_lib.escape(course.name if course else "Bilik İmtahan Mərkəzi")
    course_address = html_lib.escape((course.address or "").strip()) if course else ""
    course_phone = html_lib.escape((course.phone or "").strip()) if course else ""
    note_text = html_lib.escape((custom_note or "").strip())

    sections = structured["sections"]
    total_items = sum(len(s["items"]) for s in sections)
    two_cols = len(sections) >= 2 and not is_story and total_items >= 6
    if is_story and len(sections) >= 4 and total_items >= 14:
        two_cols = True

    # Mövzu çox olduqda tipoqrafiyanı zərif şəkildə sıxlaşdır
    if total_items > 28:
        item_fs, subj_fs, pad_card = "19px", "23px", "18px 20px"
    elif total_items > 16:
        item_fs, subj_fs, pad_card = "21px", "25px", "20px 22px"
    else:
        item_fs, subj_fs, pad_card = "24px", "28px", "24px 26px"

    logo_block = (
        f'<div class="logo-box"><img src="{logo_data_uri}" alt="logo" /></div>'
        if logo_data_uri
        else f'<div class="logo-fallback">{html_lib.escape((course.name if course else "B")[0:2].upper())}</div>'
    )

    sec_html_parts: list[str] = []
    for idx, sec in enumerate(sections, start=1):
        subj_esc = html_lib.escape(sec["subject"])
        items_li = "".join(
            f'<li><span class="dot"></span><span>{html_lib.escape(it)}</span></li>'
            for it in sec["items"]
        )
        sec_html_parts.append(
            f"""
            <div class="sec-card">
              <div class="sec-head">
                <span class="sec-num">{idx:02d}</span>
                <h3>{subj_esc}</h3>
              </div>
              <ul>{items_li}</ul>
            </div>
            """
        )

    contact_pills: list[str] = []
    if course_address:
        contact_pills.append(
            f'<div class="c-item"><span class="c-ico">📍</span><span>{course_address}</span></div>'
        )
    if course_phone:
        contact_pills.append(
            f'<div class="c-item"><span class="c-ico">📞</span><span>{course_phone}</span></div>'
        )
    if not contact_pills:
        contact_pills.append(
            f'<div class="c-item"><span class="c-ico">🎓</span><span>{course_name}</span></div>'
        )

    note_block = f'<div class="mgr-note">{note_text}</div>' if note_text else ""
    date_pill = f'<span class="pill pill-outline">📅 {date_label}</span>' if date_label else ""
    sub_block = f'<p class="sub">{subtitle}</p>' if subtitle else ""

    return f"""<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {width}px;
    min-height: {min_height}px;
    font-family: "DejaVu Sans", "Segoe UI", -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    background: {theme["bg"]};
    color: {theme["title_color"]};
  }}
  .canvas {{
    position: relative;
    width: {width}px;
    min-height: {min_height}px;
    padding: 56px 56px 46px 56px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    overflow: hidden;
  }}
  .glow-1 {{
    position: absolute;
    top: -140px;
    right: -120px;
    width: 460px;
    height: 460px;
    border-radius: 50%;
    background: {theme["accent"]};
    opacity: 0.14;
    filter: blur(70px);
    pointer-events: none;
  }}
  .glow-2 {{
    position: absolute;
    bottom: 120px;
    left: -140px;
    width: 380px;
    height: 380px;
    border-radius: 50%;
    background: {theme["accent"]};
    opacity: 0.10;
    filter: blur(80px);
    pointer-events: none;
  }}
  .top-bar {{
    position: relative;
    z-index: 2;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 24px;
    margin-bottom: 34px;
  }}
  .brand {{
    display: flex;
    align-items: center;
    gap: 20px;
    min-width: 0;
  }}
  .logo-box {{
    width: 92px;
    height: 92px;
    border-radius: 22px;
    background: {theme["logo_bg"]};
    padding: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 12px 28px rgba(0,0,0,0.22);
    flex-shrink: 0;
  }}
  .logo-box img {{
    max-width: 100%;
    max-height: 100%;
    object-fit: contain;
  }}
  .logo-fallback {{
    width: 86px;
    height: 86px;
    border-radius: 22px;
    background: {theme["accent"]};
    color: {theme["accent_text"]};
    font-size: 34px;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 12px 28px rgba(0,0,0,0.22);
    flex-shrink: 0;
  }}
  .brand-name {{
    font-size: 28px;
    font-weight: 800;
    letter-spacing: -0.3px;
    line-height: 1.2;
  }}
  .brand-tag {{
    font-size: 17px;
    color: {theme["sub_color"]};
    margin-top: 4px;
    font-weight: 500;
  }}
  .pills {{
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 10px;
    flex-shrink: 0;
  }}
  .pill {{
    display: inline-flex;
    align-items: center;
    padding: 10px 20px;
    border-radius: 999px;
    font-size: 19px;
    font-weight: 700;
    background: {theme["accent"]};
    color: {theme["accent_text"]};
  }}
  .pill-outline {{
    background: {theme["card_bg"]};
    color: {theme["title_color"]};
    border: 1.5px solid {theme["card_border"]};
  }}
  .hero {{
    position: relative;
    z-index: 2;
    margin-bottom: 30px;
  }}
  .hero h1 {{
    font-size: 46px;
    font-weight: 900;
    line-height: 1.15;
    letter-spacing: -0.8px;
  }}
  .hero .sub {{
    margin-top: 12px;
    font-size: 22px;
    color: {theme["sub_color"]};
    line-height: 1.4;
  }}
  .accent-line {{
    margin-top: 18px;
    width: 110px;
    height: 6px;
    border-radius: 99px;
    background: {theme["accent"]};
  }}
  .grid {{
    position: relative;
    z-index: 2;
    flex: 1;
    display: grid;
    grid-template-columns: {"1fr 1fr" if two_cols else "1fr"};
    gap: 22px;
    align-content: start;
    margin-bottom: 32px;
  }}
  .sec-card {{
    background: {theme["card_bg"]};
    border: 1.5px solid {theme["card_border"]};
    border-radius: 22px;
    padding: {pad_card};
    backdrop-filter: blur(8px);
  }}
  .sec-head {{
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 14px;
  }}
  .sec-num {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    min-width: 38px;
    height: 38px;
    padding: 0 8px;
    border-radius: 11px;
    background: {theme["accent"]};
    color: {theme["accent_text"]};
    font-size: 17px;
    font-weight: 800;
  }}
  .sec-head h3 {{
    font-size: {subj_fs};
    font-weight: 800;
    line-height: 1.25;
  }}
  .sec-card ul {{
    list-style: none;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .sec-card li {{
    display: flex;
    align-items: flex-start;
    gap: 12px;
    font-size: {item_fs};
    line-height: 1.38;
    color: {theme["item_color"]};
    font-weight: 500;
  }}
  .dot {{
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: {theme["accent"]};
    margin-top: 10px;
    flex-shrink: 0;
  }}
  .footer {{
    position: relative;
    z-index: 2;
    background: {theme["footer_bg"]};
    border: 1.5px solid {theme["footer_border"]};
    border-radius: 22px;
    padding: 24px 28px;
    color: {theme["footer_text"]};
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}
  .mgr-note {{
    font-size: 20px;
    font-weight: 700;
    color: {theme["accent"]};
    padding-bottom: 10px;
    border-bottom: 1px solid rgba(255,255,255,0.14);
  }}
  .contacts {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 16px 28px;
  }}
  .c-item {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    font-size: 21px;
    font-weight: 600;
    line-height: 1.3;
  }}
  .c-ico {{
    font-size: 22px;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="glow-1"></div>
    <div class="glow-2"></div>
    <div>
      <header class="top-bar">
        <div class="brand">
          {logo_block}
          <div>
            <div class="brand-name">{course_name}</div>
            <div class="brand-tag">İmtahan Mövzuları</div>
          </div>
        </div>
        <div class="pills">
          <span class="pill">{badge}</span>
          {date_pill}
        </div>
      </header>
      <section class="hero">
        <h1>{headline}</h1>
        {sub_block}
        <div class="accent-line"></div>
      </section>
      <main class="grid">
        {"".join(sec_html_parts)}
      </main>
    </div>
    <footer class="footer">
      {note_block}
      <div class="contacts">
        {"".join(contact_pills)}
      </div>
    </footer>
  </div>
</body>
</html>"""


def _sync_html_to_png(html: str, aspect: str) -> bytes:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright quraşdırılmayıb. `pip install playwright && playwright install chromium`"
        ) from exc

    height = 1920 if aspect == "story" else 1350
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        try:
            page = browser.new_page(
                viewport={"width": 1080, "height": height},
                device_scale_factor=1.5,
            )
            try:
                page.set_content(html, wait_until="load", timeout=30_000)
                page.wait_for_timeout(150)
                return page.screenshot(type="png", full_page=True)
            finally:
                page.close()
        finally:
            browser.close()


async def render_poster_png(html: str, aspect: str = "post") -> bytes:
    return await asyncio.to_thread(_sync_html_to_png, html, aspect)
