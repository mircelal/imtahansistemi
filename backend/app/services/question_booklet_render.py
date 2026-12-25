"""Chromium (Playwright) ilə HTML → PDF sual kitabçası renderi."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.services.question_booklet_html import build_booklet_html

logger = logging.getLogger(__name__)


class BookletRenderError(RuntimeError):
    pass


def _sync_html_pages_to_pdf(pages: list[dict]) -> list[bytes]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BookletRenderError(
            "Playwright quraşdırılmayıb. `pip install playwright && playwright install chromium`"
        ) from exc

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            try:
                out: list[bytes] = []
                for spec in pages:
                    page = browser.new_page()
                    try:
                        page.set_content(spec["html"], wait_until="load", timeout=60_000)
                        try:
                            page.wait_for_function("() => window.__bookletMathReady === true", timeout=10_000)
                        except Exception:
                            logger.warning("KaTeX ready flag timeout — continuing PDF render")
                        page.wait_for_timeout(200)
                        chrome = spec.get("header_footer", True)
                        out.append(
                            page.pdf(
                                format="A4",
                                print_background=True,
                                margin=spec.get("margin") or {"top": "12mm", "bottom": "14mm", "left": "10mm", "right": "10mm"},
                                display_header_footer=chrome,
                                header_template=spec.get("header_template") or "<div></div>",
                                footer_template=spec.get("footer_template")
                                or (
                                    '<div style="font-size:9px;width:100%;text-align:center;'
                                    'color:#555;font-family:DejaVu Sans,Arial,sans-serif;">'
                                    'Səhifə <span class="pageNumber"></span> / <span class="totalPages"></span>'
                                    "</div>"
                                ),
                            )
                        )
                    finally:
                        page.close()
                return out
            finally:
                browser.close()
    except BookletRenderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise BookletRenderError(str(exc)[:300]) from exc


def _sync_html_to_pdf(
    html: str,
    *,
    base_url: str | None = None,
    margin: dict | None = None,
    header_template: str | None = None,
    footer_template: str | None = None,
) -> bytes:
    return _sync_html_pages_to_pdf(
        [{"html": html, "margin": margin, "header_template": header_template, "footer_template": footer_template}]
    )[0]


async def html_pages_to_pdf_bytes(pages: list[dict]) -> list[bytes]:
    return await asyncio.to_thread(_sync_html_pages_to_pdf, pages)


def _sync_measure_blocks(html: str) -> list[float]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BookletRenderError(
            "Playwright quraşdırılmayıb. `pip install playwright && playwright install chromium`"
        ) from exc
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            try:
                page = browser.new_page(viewport={"width": 900, "height": 1400})
                page.set_content(html, wait_until="load", timeout=60_000)
                page.evaluate(
                    """async () => {
                      await Promise.all([...document.images].map(img => img.complete ? 0 : new Promise(done => {
                        img.onload = img.onerror = done;
                      })));
                    }"""
                )
                return page.eval_on_selector_all(
                    ".blk",
                    "els => els.map(el => el.getBoundingClientRect().height + parseFloat(getComputedStyle(el).marginBottom || '0'))",
                )
            finally:
                browser.close()
    except BookletRenderError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise BookletRenderError(str(exc)[:300]) from exc


async def measure_block_heights(html: str) -> list[float]:
    return await asyncio.to_thread(_sync_measure_blocks, html)


async def html_to_pdf_bytes(
    html: str,
    *,
    base_url: str | None = None,
    margin: dict | None = None,
    header_template: str | None = None,
    footer_template: str | None = None,
) -> bytes:
    """Run Playwright in a worker thread (async-friendly)."""
    return await asyncio.to_thread(
        _sync_html_to_pdf,
        html,
        base_url=base_url,
        margin=margin,
        header_template=header_template,
        footer_template=footer_template,
    )


async def generate_enterprise_booklet_pdf(**kwargs: Any) -> bytes:
    """Build HTML then render to PDF via Chromium."""
    html = build_booklet_html(**kwargs)
    return await html_to_pdf_bytes(html, base_url=kwargs.get("base_url"))


def generate_enterprise_booklet_pdf_sync(**kwargs: Any) -> bytes:
    html = build_booklet_html(**kwargs)
    return _sync_html_to_pdf(html, base_url=kwargs.get("base_url"))


def chromium_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
            browser.close()
        return True
    except Exception:
        return False
