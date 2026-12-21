#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
# Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License.
"""
slop_audit.py v2.1 — Research-Backed Anti-AI-Slop Auditor & Scalable Web Corpus Scanner.

Synthesizes 32 deterministic detectors across 5 dimensions (Visual/CSS, Layout/DOM,
Peer-Reviewed Excess Lexicon [EN+TR], Rhetorical/Stylometric Burstiness, and Startup Padding)
informed by:
  - Peer-reviewed excess LLM vocabulary studies: Kobak et al. (Science Advances 2024, 14M docs),
    Liang et al. (Stanford 2024, 950k+ papers), Wikipedia:Signs of AI writing.
  - Open-source GitHub anti-slop taxonomies: yetone/kill-ai-slop, blader/humanizer,
    miqdadbadjuber/anti-slop, pbakaus/impeccable, Nutlope/hallmark, heydamir/unslop.

Zero external Python dependencies (stdlib only). Supports:
  1. Local static site / HTML audit:
       python scripts/slop_audit.py site/
       python scripts/slop_audit.py site/ --max-score 15 --json
  2. Single live URL audit (fetches HTML + linked stylesheets):
       python scripts/slop_audit.py --url https://example.com
  3. Scalable concurrent batch crawler (hundreds/thousands of URLs -> streaming JSONL):
       python scripts/slop_audit.py --crawl urls.txt --workers 10 --out slop_corpus.jsonl
  4. Labeled empirical benchmark calibration:
       python scripts/slop_audit.py --benchmark benchmark_urls.json --workers 8
"""

from __future__ import annotations

import argparse
import concurrent.futures
import glob
import gzip
import importlib.util
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

USER_AGENT = "CitadelSlopAudit/2.1 (+https://github.com/imza464-cmyk/citadel-math)"

_BROWSER_SEMAPHORE = threading.Semaphore(2)
_CACHED_BROWSER: Optional[Tuple[str, bool]] = None  # (executable_path, needs_headless_new_flag)
_BROWSER_LOOKED_UP = False

BOT_CHALLENGE_RE = re.compile(
    r"(?:<title>\s*(?:Just\s+a\s+moment|Attention\s+Required|Access\s+Denied|403\s+Forbidden|Are\s+you\s+a\s+robot|Security\s+Check)[^<]*</title>"
    r"|cf-turnstile|cdn-cgi/challenge-platform|Verify\s+you\s+are\s+human|Checking\s+your\s+browser\s+before\s+accessing|hcaptcha-box|g-recaptcha)",
    re.IGNORECASE,
)


def is_bot_challenge(html_raw: str) -> bool:
    """Detects anti-bot / CAPTCHA / Cloudflare challenge gates so the crawler stops politely instead of mislabeling."""
    head = html_raw[:35000]
    if BOT_CHALLENGE_RE.search(head):
        # Avoid false triggers on long real pages that merely embed a contact-form recaptcha
        if len(html_raw) < 90000 or re.search(r"<title>\s*(?:Just\s+a\s+moment|Attention\s+Required|Access\s+Denied)", head, re.I):
            return True
    return False


def find_headless_browser() -> Optional[Tuple[str, bool]]:
    """Auto-discovers a local Chromium headless shell, Chromium, Chrome, or Edge binary (zero pip dependencies)."""
    global _CACHED_BROWSER, _BROWSER_LOOKED_UP
    if _BROWSER_LOOKED_UP:
        return _CACHED_BROWSER
    _BROWSER_LOOKED_UP = True

    # 1. Playwright-bundled chrome-headless-shell (fastest, cleanest --dump-dom)
    home = Path.home()
    local_app = Path(os.environ.get("LOCALAPPDATA", str(home)))
    shell_globs = [
        str(local_app / "ms-playwright" / "chromium_headless_shell-*" / "chrome-headless-shell-win64" / "chrome-headless-shell.exe"),
        str(home / ".cache" / "ms-playwright" / "chromium_headless_shell-*" / "chrome-*" / "chrome-headless-shell"),
    ]
    for pat in shell_globs:
        matches = sorted(glob.glob(pat), reverse=True)
        if matches and Path(matches[0]).is_file():
            _CACHED_BROWSER = (matches[0], False)
            return _CACHED_BROWSER

    # 2. PATH binaries
    for name, needs_flag in (
        ("chrome-headless-shell", False),
        ("chromium", True),
        ("chromium-browser", True),
        ("google-chrome", True),
        ("msedge", True),
    ):
        found = shutil.which(name)
        if found:
            _CACHED_BROWSER = (found, needs_flag)
            return _CACHED_BROWSER

    # 3. Standard Windows installation paths
    win_candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for cand in win_candidates:
        if Path(cand).is_file():
            _CACHED_BROWSER = (cand, True)
            return _CACHED_BROWSER
    return None


def render_dom_headless(url: str, timeout: float = 12.0) -> Optional[str]:
    """Renders JS-hydrated DOM using Python Playwright (if installed) or native headless Chromium/Edge."""
    # Optional Python Playwright path
    if importlib.util.find_spec("playwright") is not None:
        with _BROWSER_SEMAPHORE:
            try:
                from playwright.sync_api import sync_playwright  # type: ignore

                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True, args=["--disable-gpu", "--no-sandbox"])
                    try:
                        page = browser.new_page(user_agent=USER_AGENT)
                        page.goto(url, wait_until="networkidle", timeout=int(timeout * 1000))
                        return page.content()
                    finally:
                        browser.close()
            except Exception:
                pass

    browser_info = find_headless_browser()
    if not browser_info:
        return None
    exe, needs_headless_new = browser_info
    cmd = [exe]
    if needs_headless_new:
        cmd.append("--headless=new")
    cmd.extend([
        "--disable-gpu",
        "--no-sandbox",
        "--disable-extensions",
        "--disable-background-networking",
        f"--timeout={int(min(timeout, 10.0) * 1000)}",
        "--dump-dom",
        url,
    ])
    with _BROWSER_SEMAPHORE:
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout + 4.0,
                check=False,
            )
            if proc.stdout and len(proc.stdout) > 200:
                return proc.stdout.decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return None
        except Exception:
            return None
    return None


@dataclass
class SlopFinding:
    rule_id: str
    dimension: str
    points: int
    source: str
    line: int
    evidence: str
    fix_hint: str


class StructuredHTMLInspector(HTMLParser):
    """Single-pass HTML parser extracting visible prose, headings, list items, tags, and stylesheet links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._cur_tag_stack: List[str] = []
        self._heading_buf: List[str] = []
        self._cur_heading_tag: Optional[str] = None
        self._li_buf: List[str] = []
        self._li_starts_strong = False
        self._li_seen_text = False
        self._in_li = False
        self._in_h1 = False
        self._h1_buf: List[str] = []
        self._h1_has_emphasis_child = False

        self.html_attrs: Dict[str, str] = {}
        self.stylesheet_hrefs: List[str] = []
        self.inline_styles: List[str] = []
        self._in_style = False
        self._style_buf: List[str] = []

        self.visible_chunks: List[str] = []
        self.headings: List[Tuple[str, str]] = []
        self.h1_texts: List[str] = []
        self.h1_styled_word = False
        self.list_items: List[Tuple[bool, str]] = []  # (starts_with_strong, text)
        self.class_tokens: Counter[str] = Counter()
        self.all_class_attrs: List[str] = []
        self.card_nesting_depth = 0
        self.nested_card_hits = 0
        self.badge_pill_count = 0
        self.icon_tile_count = 0
        self.svg_count = 0
        self.has_faq_schema = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        tl = tag.lower()
        ad = {k.lower(): (v or "") for k, v in attrs}
        cls = ad.get("class", "")
        self._cur_tag_stack.append(tl)

        if tl == "html":
            self.html_attrs = ad
        elif tl == "link":
            rel = ad.get("rel", "").lower()
            href = ad.get("href", "").strip()
            if "stylesheet" in rel and href:
                self.stylesheet_hrefs.append(href)
        elif tl == "style":
            self._in_style = True
            self._style_buf = []
            self._skip_depth += 1
        elif tl in ("script", "noscript", "template"):
            self._skip_depth += 1
        elif tl == "svg":
            self.svg_count += 1
            self._skip_depth += 1

        if cls:
            self.all_class_attrs.append(cls)
            toks = cls.split()
            for t in toks:
                self.class_tokens[t] += 1
            cls_l = cls.lower()
            is_nav_ctrl = any(k in cls_l for k in ("nav-pill", "nav-item", "nav-link", "tab-pill"))
            if not is_nav_ctrl and (
                any(k in cls_l for k in ("badge", "pill", "chip", "eyebrow", "kicker"))
                or (
                    "rounded-full" in toks
                    and any(t.startswith(("text-xs", "text-[10", "text-[11", "uppercase")) for t in toks)
                )
            ):
                self.badge_pill_count += 1
            if (
                any(t in toks for t in ("rounded-lg", "rounded-xl", "rounded-2xl", "rounded-full"))
                and any(t in toks for t in ("w-10", "w-12", "h-10", "h-12", "size-10", "size-12"))
                and any(t.startswith(("bg-indigo", "bg-purple", "bg-violet", "bg-blue", "bg-cyan", "bg-emerald", "bg-primary/")) for t in toks)
            ):
                self.icon_tile_count += 1
            is_card = any(
                t in ("card", "panel-card", "bento-card", "feature-card", "audience-card")
                or (t.startswith("rounded-") and t in ("rounded-2xl", "rounded-3xl") and "border" in toks)
                for t in toks
            )
            if is_card:
                if self.card_nesting_depth >= 1:
                    self.nested_card_hits += 1
                self.card_nesting_depth += 1

        if tl in ("h1", "h2", "h3"):
            self._cur_heading_tag = tl
            self._heading_buf = []
            if tl == "h1":
                self._in_h1 = True
                self._h1_buf = []
                self._h1_has_emphasis_child = False
        elif self._in_h1 and tl in ("span", "em", "i", "strong"):
            cls_l = cls.lower()
            if tl in ("em", "i") or any(k in cls_l for k in ("accent", "gradient", "highlight", "bg-clip-text", "text-transparent")):
                self._h1_has_emphasis_child = True

        if tl == "li":
            self._in_li = True
            self._li_buf = []
            self._li_starts_strong = False
            self._li_seen_text = False
        elif self._in_li and not self._li_seen_text and tl in ("strong", "b"):
            self._li_starts_strong = True

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        if self._cur_tag_stack:
            self._cur_tag_stack.pop()

        if tl == "style":
            self._in_style = False
            self.inline_styles.append("".join(self._style_buf))
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tl in ("script", "noscript", "template", "svg"):
            self._skip_depth = max(0, self._skip_depth - 1)

        if tl in ("h1", "h2", "h3") and self._cur_heading_tag == tl:
            txt = " ".join("".join(self._heading_buf).split())
            if txt:
                self.headings.append((tl, txt))
            if tl == "h1":
                h1t = " ".join("".join(self._h1_buf).split())
                if h1t:
                    self.h1_texts.append(h1t)
                if self._h1_has_emphasis_child:
                    self.h1_styled_word = True
                self._in_h1 = False
            self._cur_heading_tag = None

        if tl == "li" and self._in_li:
            txt = " ".join("".join(self._li_buf).split())
            if txt:
                self.list_items.append((self._li_starts_strong, txt))
            self._in_li = False

        if tl in ("div", "article", "section", "aside") and self.card_nesting_depth > 0:
            self.card_nesting_depth = max(0, self.card_nesting_depth - 1)

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self._style_buf.append(data)
            return
        if self._skip_depth > 0:
            if '"FAQPage"' in data or "'FAQPage'" in data:
                self.has_faq_schema = True
            return
        s = data.strip()
        if not s:
            return
        self.visible_chunks.append(s)
        if self._cur_heading_tag:
            self._heading_buf.append(data)
        if self._in_h1:
            self._h1_buf.append(data)
        if self._in_li:
            self._li_seen_text = True
            self._li_buf.append(data)


# --- Peer-Reviewed Excess LLM Lexicons (Kobak et al. 2024, Liang et al. 2024, Wikipedia AI Cleanup) ---
EN_TIER1_EXCESS = {
    "delve", "delves", "delving", "tapestry", "testament", "beacon",
    "underscore", "underscores", "underscoring", "spearhead", "spearheading",
    "bolster", "bolstering", "garner", "garnered", "foster", "fostering",
    "embark", "embarking", "realm", "nuanced", "multifaceted", "ever-evolving",
    "intricate", "pivotal", "paramount", "meticulous", "meticulously",
    "cornerstone", "testimony", "resonate", "resonates", "bustling",
    "interplay", "showcase", "showcasing", "illuminating", "underpinning",
}

EN_SAAS_BUZZWORDS = {
    "seamless", "seamlessly", "unleash", "supercharge", "elevate",
    "revolutionize", "revolutionizing", "revolutionary", "game-changer",
    "game-changing", "cutting-edge", "next-gen", "world-class",
    "enterprise-grade", "empower", "empowering", "streamline", "streamlining",
    "synergy", "holistic", "transformative", "effortless", "effortlessly",
    "frictionless", "skyrocket", "turbocharge", "reimagine", "redefining",
    "unparalleled", "bespoke", "groundbreaking", "trailblazing",
}

TR_LLM_PHRASES = [
    r"\bhızla\s+gelişen\b",
    r"\bönemli\s+bir\s+rol\s+oyna",
    r"\bderinlemesine\b",
    r"\bsonuç\s+olarak\b",
    r"\bsorunsuz\s+bir\s+şekilde\b",
    r"\bdevrim\s+niteliğinde\b",
    r"\boyun\s+değiştirici\b",
    r"\bvazgeçilmez\s+bir\b",
    r"\byeni\s+bir\s+boyut\b",
    r"\bkapsamlı\s+bir\s+şekilde\b",
    r"\bgünümüz\s+dünyasında\b",
    r"\bbenzersiz\s+bir\s+deneyim\b",
    r"\bgüçlü\s+ve\s+esnek\b",
    r"\bdijital\s+dönüşüm\b",
]

FORTRESS_WORDS_RE = re.compile(
    r"\b(?:kalkan[ıiu]?|zırh[ıiu]?|mühürlü|sıfır[\s-]taviz|güvenlik\s+duvarı|"
    r"guardrail|guardrails|firewall|fortress|unbreakable|bulletproof|armor)\b",
    re.IGNORECASE,
)

SHALLOW_ING_RE = re.compile(
    r",\s+(?:ensuring|highlighting|showcasing|fostering|underscoring|emphasizing|"
    r"reflecting|demonstrating|paving\s+the\s+way|making\s+it\s+ideal\s+for|"
    r"contributing\s+to\s+a\s+broader)\b",
    re.IGNORECASE,
)

DECORATIVE_EMOJI_RE = re.compile(r"[🚀✨⚡🛡️🔥💡🎯🌟✅💎🧠🔮🎉📈🏆🙌]")


def _find_line(text: str, pos: int) -> int:
    return text.count("\n", 0, max(0, pos)) + 1


def _snippet(text: str, start: int, end: int, pad: int = 30) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return " ".join(text[lo:hi].split())[:105]


def analyze_document(
    html_raw: str,
    css_sources: Sequence[Tuple[str, str]],
    source_label: str = "index.html",
) -> Tuple[int, List[SlopFinding], Dict[str, object]]:
    """Core deterministic 32-rule AI-slop analyzer operating on raw HTML + CSS strings."""
    insp = StructuredHTMLInspector()
    insp.feed(html_raw)

    all_css_list = list(css_sources)
    if insp.inline_styles:
        all_css_list.append((f"{source_label}<style>", "\n".join(insp.inline_styles)))
    combined_css = "\n".join(c for _, c in all_css_list)
    all_classes_str = " ".join(insp.all_class_attrs)

    visible_text = " ".join(insp.visible_chunks)
    words = re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü]+(?:-[A-Za-zÇĞİÖŞÜçğıöşü]+)?", visible_text)
    words_lower = [w.lower() for w in words]
    word_count = max(1, len(words))

    findings: List[SlopFinding] = []
    dim_points: Dict[str, int] = {"visual": 0, "layout": 0, "lexicon": 0, "rhetoric": 0, "padding": 0}

    def add(rule_id: str, dim: str, pts: int, src: str, line: int, ev: str, hint: str) -> None:
        findings.append(SlopFinding(rule_id, dim, pts, src, line, ev[:120], hint))
        dim_points[dim] = dim_points.get(dim, 0) + pts

    def match_in_sources(
        rule_id: str,
        dim: str,
        pts: int,
        sources: Sequence[Tuple[str, str]],
        pattern: str,
        hint: str,
        flags: int = re.IGNORECASE,
    ) -> bool:
        rx = re.compile(pattern, flags)
        for sname, stxt in sources:
            m = rx.search(stxt)
            if m:
                add(rule_id, dim, pts, sname, _find_line(stxt, m.start()), _snippet(stxt, m.start(), m.end()), hint)
                return True
        return False

    # =====================================================================
    # DIMENSION 1 — VISUAL & CSS AI-SLOP CLICHÉS (kill-ai-slop / impeccable)
    # =====================================================================
    # 1. Indigo / Purple / Violet Tailwind AI gradient
    match_in_sources(
        "VIS_INDIGO_VIOLET_GRADIENT",
        "visual",
        10,
        [(source_label, html_raw)] + all_css_list,
        r"(?:from-(?:indigo|purple|violet)-[4567]00[^\n\"']*(?:to|via)-(?:purple|violet|pink|fuchsia|cyan|blue)-[4567]00|"
        r"linear-gradient\([^)]*(?:#6366f1|#8b5cf6|#a855f7|#7c3aed|rgb\(\s*99\s*,\s*102\s*,\s*241))",
        "Klasik Tailwind indigo->mor->camgöbeği AI gradyanını kaldır; düz tek renkli mühendislik paleti seç.",
    )

    # 2. Gradient or single-accent-word headline
    if insp.h1_styled_word:
        m = re.search(r"<h1[^>]*>.*?</h1>", html_raw, flags=re.IGNORECASE | re.S)
        add(
            "VIS_GRADIENT_HEADLINE",
            "visual",
            9,
            source_label,
            _find_line(html_raw, m.start()) if m else 1,
            f"H1 içinde vurgulu/gradyan/italik tek kelime: {(insp.h1_texts[0] if insp.h1_texts else '')[:70]}",
            "H1 başlığında tek kelimeyi gradyana/neon renge/serif-italiğe boyama; tekdüze sakin başlık kullan.",
        )
    else:
        match_in_sources(
            "VIS_GRADIENT_HEADLINE",
            "visual",
            9,
            [(source_label, html_raw)] + all_css_list,
            r"(?:bg-clip-text[^\n\"']*text-transparent|class=\"[^\"]*(?:accent-word|gradient-text)[^\"]*\")",
            "Başlık içinde gradyan veya vurgulu tek kelime klişesini kaldır.",
        )

    # 3. Glowing / pulsing status dot
    match_in_sources(
        "VIS_GLOWING_STATUS_DOT",
        "visual",
        9,
        [(source_label, html_raw)],
        r'class="[^"]*(?:live-dot|status-dot|pulse-dot|animate-pulse|animate-ping)[^"]*"',
        "Yanıp sönen sahte 'canlı' nokta ve durum rozetlerini kaldır.",
    )

    # 4. Dot-grid hero background or floating blur-3xl aura blobs
    match_in_sources(
        "VIS_DOT_GRID_OR_GLOW_BLOB",
        "visual",
        9,
        [(source_label, html_raw)] + all_css_list,
        r"(?:--grid-dot|radial-gradient\([^;]{0,100}1px\s*,\s*transparent|blur-3xl[^\n\"']*opacity-(?:10|20|30)|bg-grid-)",
        "Noktalı ızgara arka planı veya yüzen blur-3xl neon baloncuklarını kaldır; düz zemin kullan.",
    )

    # 5. Glassmorphism + oversized border-radius (require co-occurrence on SAME element or SAME CSS block — avoids Docusaurus/Tailwind utility false positives)
    same_el_glass = any(
        re.search(r"\bbackdrop-blur(?:-(?:sm|md|lg|xl|2xl))?\b", cls_attr)
        and re.search(r"\brounded-(?:xl|2xl|3xl)\b", cls_attr)
        for cls_attr in insp.all_class_attrs
    )
    same_block_glass = False
    if not same_el_glass:
        for m in re.finditer(r"([^{};]{0,120})\{([^{}]{10,700})\}", combined_css, re.I):
            sel, body = m.group(1), m.group(2)
            if re.search(r"\b(?:nav|header|topbar|navbar|modal-backdrop)\b", sel, re.I):
                continue
            if re.search(r"backdrop-filter\s*:\s*blur", body, re.I) and re.search(
                r"border-radius\s*:\s*(?:1[6-9]|2[0-9]|3[0-9])px", body, re.I
            ):
                same_block_glass = True
                break
    if same_el_glass or same_block_glass:
        add(
            "VIS_GLASSMORPHISM_MAX_RADIUS",
            "visual",
            8,
            source_label,
            1,
            "Aynı kart/blok üzerinde backdrop-blur + yüksek border-radius (rounded-xl/2xl/3xl) cam efekti",
            "Glassmorphism bulanıklığını ve aşırı yuvarlatılmış 20px+ kart köşelerini sadeleştir.",
        )

    # 6. Colored left-border card spam (excludes Markdown/Sphinx/MkDocs blockquote & admonition rules)
    tw_left_cards = sum(
        1
        for cls_attr in insp.all_class_attrs
        if re.search(r"\bborder-l-[48]\b", cls_attr)
        and re.search(
            r"\bborder-(?:indigo|purple|violet|blue|cyan|emerald|amber|pink|rose|teal|sky|fuchsia)-\d{2,3}\b",
            cls_attr,
        )
    )
    css_card_left = 0
    for m in re.finditer(r"([^{};]{1,120})\{([^{}]{5,500})\}", combined_css, re.I):
        sel, body = m.group(1), m.group(2)
        if re.search(r"blockquote|admonition|alert|note|tip|warning|caution|diff|code|pre|toc|sidebar|nav", sel, re.I):
            continue
        if re.search(r"\b(?:card|feature|callout|bento|highlight|metric|stat|panel)\b", sel, re.I) and re.search(
            r"border-left\s*:\s*[3-6]px\s+solid", body, re.I
        ):
            css_card_left += 1
    if tw_left_cards >= 3 or css_card_left >= 3:
        add(
            "VIS_COLORED_LEFT_BORDER_CARD",
            "visual",
            6,
            source_label,
            1,
            f"{max(tw_left_cards, css_card_left)} adet kalın renkli sol-kenarlıklı vurgulu kart kuralı",
            "Her özellik kartına renkli sol şerit (border-left: 4px) koyma; tipografi ve boşlukla hiyerarşi kur.",
        )

    # 7. Tinted rounded-square icon tiles
    if insp.icon_tile_count >= 3:
        add(
            "VIS_ROUNDED_ICON_TILES",
            "visual",
            8,
            source_label,
            1,
            f"{insp.icon_tile_count} adet renkli yuvarlak/kare ikon kutucuğu (Lucide/Heroicon klişesi)",
            "Özellik kartlarının tepesindeki dekoratif ikon kutucuklarını kaldır.",
        )

    # 8. Badge & pill spam
    if insp.badge_pill_count >= 10:
        add(
            "VIS_BADGE_PILL_SPAM",
            "visual",
            7,
            source_label,
            1,
            f"{insp.badge_pill_count} adet hap/rozet öğesi (eyebrow/badge/pill aşırı kullanımı)",
            "Sayfadaki rozet ve hap etiket sayısını azalt; yalnızca gerçek durum bilgisi için kullan.",
        )

    # 9. Fake macOS / decorative terminal chrome in hero
    match_in_sources(
        "VIS_FAKE_TERMINAL_HERO",
        "visual",
        8,
        [(source_label, html_raw)] + all_css_list,
        r"(?:browser-[a-z0-9_-]+-preview|//\s*zero-eval|#ff5f56[^;]{0,80}#ffbd2e|bg-red-500[^\n]{0,120}bg-yellow-500[^\n]{0,120}bg-green-500)",
        "Hero içine dekoratif sahte macOS/terminal penceresi koyma; gerçek araç veya çıktı göster.",
    )

    # 10. Dark SaaS default on documentation
    if insp.html_attrs.get("data-theme", "").lower() == "dark" or re.search(
        r'<html[^>]*class="[^"]*\bdark\b[^"]*"', html_raw, re.I
    ):
        add(
            "VIS_DARK_SAAS_DEFAULT",
            "visual",
            5,
            source_label,
            1,
            'Varsayılan koyu tema (<html data-theme="dark"> veya class="dark")',
            "Teknik belge/araç sitelerinde varsayılan aydınlık/kağıt tema, koyu temayı isteğe bağlı düğme yap.",
        )

    # 11. Inter-only / Space Grotesk default without typographic character (flagged only alongside other visual slop)
    if dim_points["visual"] >= 14 and re.search(r"Space\s+Grotesk|Plus\s+Jakarta\s+Sans", html_raw + combined_css, re.I):
        add(
            "VIS_GENERIC_AI_FONT_STACK",
            "visual",
            4,
            source_label,
            1,
            "Space Grotesk / Plus Jakarta Sans + görsel SaaS klişesi kombinasyonu",
            "Şablon SaaS font eşleşmesi yerine projeye uygun sakin sistem/teknik tipografi kullan.",
        )

    # =====================================================================
    # DIMENSION 2 — LAYOUT & COMPONENT CARGO-CULTING
    # =====================================================================
    # 12. Numbered 01 / 02 / 03 marketing bento markers
    bento_hits = re.findall(r"(?:^|\s)0[1-6]\s*[·/|]\s*[A-ZÇĞİÖŞÜ]", visible_text)
    if len(bento_hits) >= 3:
        m = re.search(r"01\s*[·/|]", html_raw)
        add(
            "LAY_NUMBERED_BENTO_MARKERS",
            "layout",
            11,
            source_label,
            _find_line(html_raw, m.start()) if m else 1,
            f"{len(bento_hits)} adet '01 · / 02 · / 03 ·' numaralı pazarlama kartı",
            "Numaralı bento satış kartlarını kaldır; yalın teknik özet tablosu veya doğrudan örnek koy.",
        )

    # 13. Hero KPI brag strip or invented SaaS vanity stat row
    if not match_in_sources(
        "LAY_KPI_BRAG_STRIP",
        "layout",
        9,
        [(source_label, html_raw)],
        r'class="[^"]*(?:telemetry-grid|kpi-grid|metric-cell|stats-grid)[^"]*"',
        "İç sayaç/test rakamlarını dev KPI övünme kutuları yapma; sakin teknik özet tablosu kullan.",
    ):
        vanity = re.findall(
            r"\b(?:99\.9+%\s*(?:uptime|accuracy|sla)|10x\s*faster|100x\s*faster|10,000\+\s*(?:teams|developers|users|companies)|1M\+\s*users)\b",
            visible_text,
            re.I,
        )
        if len(vanity) >= 2:
            add(
                "LAY_KPI_BRAG_STRIP",
                "layout",
                8,
                source_label,
                1,
                f"Şablon istatistik satırı: {', '.join(vanity[:4])}",
                "Yuvarlak '10x faster / 99.99%' sloganları yerine ölçüm yöntemiyle gerçek benchmark ver.",
            )

    # 14. Cards inside cards (nested borders)
    if insp.nested_card_hits >= 3:
        add(
            "LAY_CARDS_INSIDE_CARDS",
            "layout",
            6,
            source_label,
            1,
            f"{insp.nested_card_hits} adet iç içe geçmiş kart kutusu (cards inside cards)",
            "İç içe çift çerçeveli kartları düzleştir; ayırıcı çizgi veya boşluk kullan.",
        )

    # 15. Fake AI placeholder testimonials
    fake_personas = re.findall(
        r"\b(?:Sarah\s+Chen|Alex\s+Rivera|Marcus\s+Vance|Elena\s+Rostova|Emily\s+Zhang|David\s+Kim|Jane\s+Doe|John\s+Doe|Acme\s+Corp|TechCorp|InnovateCo)\b",
        visible_text,
    )
    stars_rows = len(re.findall(r"★{5}|⭐{5}", visible_text))
    if fake_personas or stars_rows >= 2:
        add(
            "LAY_TESTIMONIAL_CLICHE",
            "layout",
            10,
            source_label,
            1,
            f"Jenerik AI referans/yıldız klişesi: {fake_personas[:3] or f'{stars_rows}x 5-yıldız'}",
            "Sahte persona referanslarını ve 5 yıldız şeritlerini sil; gerçek kullanıcı/vaka bağlantısı koy.",
        )

    # 16. Cookie-cutter 3-tier SaaS pricing ("Most Popular" + "Book a Demo")
    if re.search(r"\bMost\s+Popular\b", visible_text, re.I) and re.search(
        r"\b(?:Book\s+a\s+Demo|Contact\s+Sales|Get\s+Started\s+Free)\b", visible_text, re.I
    ):
        add(
            "LAY_PRICING_MOST_POPULAR",
            "layout",
            6,
            source_label,
            1,
            "Şablon 'Most Popular' + 'Book a Demo / Get Started Free' SaaS fiyatlandırma kalıbı",
            "Şablon SaaS fiyatlandırma klişesini gerçek lisans/plan metniyle sadeleştir.",
        )

    # =====================================================================
    # DIMENSION 3 — PEER-REVIEWED EXCESS LLM LEXICON (EN + TR, TF-RATE)
    # =====================================================================
    # 17. English Tier-1 excess academic/LLM words (Kobak 2024 / Liang 2024)
    t1_hits = [w for w in words_lower if w in EN_TIER1_EXCESS]
    t1_rate = (len(t1_hits) * 1000.0) / word_count
    if len(t1_hits) >= 3 and t1_rate >= 3.0:
        uniq = sorted(set(t1_hits))[:6]
        add(
            "LEX_EN_TIER1_EXCESS",
            "lexicon",
            min(14, 5 + len(set(t1_hits)) * 2),
            source_label,
            1,
            f"{len(t1_hits)} Kobak/Liang aşırı LLM kelimesi ({t1_rate:.1f}/1k): {', '.join(uniq)}",
            "delve/tapestry/testament/pivotal/foster gibi istatistiksel LLM kelimelerini sade fiillerle değiştir.",
        )

    # 18. English SaaS AI buzzwords
    buzz_hits = [w for w in words_lower if w in EN_SAAS_BUZZWORDS]
    buzz_rate = (len(buzz_hits) * 1000.0) / word_count
    if len(buzz_hits) >= 3 and buzz_rate >= 3.0:
        uniq = sorted(set(buzz_hits))[:6]
        add(
            "LEX_EN_SAAS_BUZZWORDS",
            "lexicon",
            min(14, 5 + len(set(buzz_hits)) * 2),
            source_label,
            1,
            f"{len(buzz_hits)} AI SaaS pazarlama sıfatı ({buzz_rate:.1f}/1k): {', '.join(uniq)}",
            "seamless/unleash/elevate/supercharge/cutting-edge sıfatlarını sil; somut davranış yaz.",
        )

    # 19. Turkish excess ChatGPT/LLM phrases
    tr_hits = []
    for pat in TR_LLM_PHRASES:
        for m in re.finditer(pat, visible_text, re.I):
            tr_hits.append(m.group(0).lower())
    if len(tr_hits) >= 2:
        add(
            "LEX_TR_LLM_EXCESS",
            "lexicon",
            min(12, 4 + len(set(tr_hits)) * 3),
            source_label,
            1,
            f"{len(tr_hits)} Türkçe LLM kalıbı: {', '.join(sorted(set(tr_hits))[:5])}",
            "'hızla gelişen / önemli bir rol / derinlemesine / sonuç olarak' kalıplarını doğrudan ifadeyle değiştir.",
        )

    # 20. Military / fortress hype metaphors on dev tools
    fort_hits = FORTRESS_WORDS_RE.findall(visible_text)
    if len(fort_hits) >= 3:
        add(
            "LEX_FORTRESS_HYPE",
            "lexicon",
            min(12, 4 + len(fort_hits) * 2),
            source_label,
            1,
            f"{len(fort_hits)} kale/askerî metafor: {', '.join(sorted({w.lower() for w in fort_hits})[:6])}",
            "'Kalkan/Zırh/Mühür/Guardrail/Firewall' yerine 'denetleyici, çözücü, doğrulayıcı' kullan.",
        )

    # 21. Cliché H1 headline ("Against LLM Hallucinations", "The Future of X", "Reimagine X")
    for h1 in insp.h1_texts:
        if re.search(
            r"(?:LLM\s+Halüsinasyon|LLM\s+Hallucination|The\s+Future\s+of\b|Reimagin(?:e|ing)\s+the\b|Meet\s+Your\s+New\s+AI)",
            h1,
            re.I,
        ):
            add(
                "LEX_CLICHE_H1_HEADLINE",
                "lexicon",
                8,
                source_label,
                1,
                f"Klişe AI H1 başlığı: '{h1[:80]}'",
                "H1 başlığında 'LLM Halüsinasyonu / Geleceği Yeniden Tasarla' yerine aracın somut işini yaz.",
            )
            break

    # =====================================================================
    # DIMENSION 4 — RHETORICAL, FORMATTING & STYLOMETRIC TELLS
    # =====================================================================
    # 22. Negative parallelism ("Not just X, it's Y" / "yalnızca X değil")
    match_in_sources(
        "RHE_NOT_JUST_X_BUT_Y",
        "rhetoric",
        9,
        [(source_label, visible_text)],
        r"(?:yalnızca\s+[^.!?\n]{3,55}\s+değil|sadece\s+[^.!?\n]{3,55}\s+değil|"
        r"\bnot\s+just\s+[^.!?\n]{3,55}(?:—|–|;|,|\s+but\s+|\s+it(?:'s|\s+is)\s+)|"
        r"\bit(?:'s|\s+is)\s+not\s+about\s+[^.!?\n]{3,45}[,;—]\s*it(?:'s|\s+is)\s+about\b)",
        "'Yalnızca X değil; Y'dir / Not just X, it's Y' kalıbını tek düz cümleye indir.",
    )

    # 23. Shallow trailing -ing participle padding (blader/humanizer #15)
    ing_hits = SHALLOW_ING_RE.findall(visible_text)
    if len(ing_hits) >= 3:
        add(
            "RHE_SHALLOW_ING_TAIL",
            "rhetoric",
            7,
            source_label,
            1,
            f"{len(ing_hits)} yüzeysel '-ing' ekleme cümlesi: {', '.join(h.strip() for h in ing_hits[:4])}",
            "Cümle sonlarına ', ensuring / highlighting / showcasing ...' dolgu yan cümlesi takma.",
        )

    # 24. Bold-lead-colon bullet factory (<li><strong>Label:</strong> text</li>)
    if len(insp.list_items) >= 6:
        bold_colon = sum(
            1 for starts_b, txt in insp.list_items if starts_b and ":" in txt[:45]
        )
        ratio = bold_colon / len(insp.list_items)
        if bold_colon >= 5 and ratio >= 0.72:
            add(
                "RHE_BOLD_LEAD_BULLET_FACTORY",
                "rhetoric",
                6,
                source_label,
                1,
                f"Liste maddelerinin %{ratio * 100:.0f}'ı ({bold_colon}/{len(insp.list_items)}) '**Başlık:** açıklama' şablonunda",
                "Tüm listeleri tek tip '**Kalın Etiket:** açıklama' kalıbına dökme; düz paragraf veya tablo kullan.",
            )

    # 25. Decorative emoji spam in headings
    emoji_headings = [h for _, h in insp.headings if DECORATIVE_EMOJI_RE.search(h)]
    if len(emoji_headings) >= 2:
        add(
            "RHE_EMOJI_HEADING_SPAM",
            "rhetoric",
            8,
            source_label,
            1,
            f"{len(emoji_headings)} başlıkta dekoratif emoji (🚀✨⚡🛡️): {emoji_headings[0][:60]}",
            "Başlıklardaki dekoratif roket/yıldız/kalkan emojilerini kaldır.",
        )

    # 26. Excessive em-dash density
    em_count = visible_text.count("—")
    em_per_100 = (em_count * 100.0) / word_count
    if em_count >= 8 and em_per_100 >= 1.1:
        add(
            "RHE_EM_DASH_OVERUSE",
            "rhetoric",
            6,
            source_label,
            1,
            f"{em_count} uzun tire '—' ({em_per_100:.2f} / 100 kelime)",
            "Aşırı uzun tire (—) kullanımını nokta, virgül veya iki nokta ile değiştir.",
        )

    # 27. Forced marketing triads (Rule of Three)
    triads = re.findall(
        r"\b(?:fast|faster|quick|simple|smart|clean|modern|reliable|secure|scalable|powerful|seamless|effortless|intuitive|instant|accurate),\s+"
        r"(?:fast|faster|quick|simple|smart|clean|modern|reliable|secure|scalable|powerful|seamless|effortless|intuitive|instant|accurate),?\s+and\s+"
        r"(?:fast|faster|quick|simple|smart|clean|modern|reliable|secure|scalable|powerful|seamless|effortless|intuitive|instant|accurate)\b",
        visible_text,
        re.I,
    )
    if triads:
        add(
            "RHE_FORCED_TRIADS",
            "rhetoric",
            6,
            source_label,
            1,
            f"Zorlama üçlü pazarlama sıfatı: '{triads[0]}'",
            "'Fast, secure, and scalable' gibi üçlü klişe yerine tek ölçülebilir özellik yaz.",
        )

    # 28. Low sentence-length burstiness (uniform robotic cadence across prose)
    prose_sents = [
        len(re.findall(r"\b\w+\b", s))
        for s in re.split(r"[.!?]+\s+", visible_text)
        if 6 <= len(re.findall(r"\b\w+\b", s)) <= 55
    ]
    burstiness_cv: Optional[float] = None
    if len(prose_sents) >= 14:
        mean_l = statistics.mean(prose_sents)
        std_l = statistics.pstdev(prose_sents)
        burstiness_cv = round(std_l / max(mean_l, 1e-6), 3)
        if burstiness_cv < 0.28 and mean_l >= 14.0:
            add(
                "RHE_LOW_SENTENCE_BURSTINESS",
                "rhetoric",
                6,
                source_label,
                1,
                f"Tekdüze cümle uzunluğu ritmi (CV={burstiness_cv:.2f} < 0.28, ort={mean_l:.1f} kelime, n={len(prose_sents)})",
                "Cümle ritmini çeşitlendir; kısa keskin teknik ifadelerle uzun açıklamaları dengele.",
            )

    # =====================================================================
    # DIMENSION 5 — FAKE-STARTUP PADDING & CHATBOT RESIDUE
    # =====================================================================
    # 29. SEO FAQ stuffing on technical tools (JSON-LD FAQPage or explicit FAQ heading/accordion, NOT a plain nav link)
    has_faq_heading = any(
        re.search(r"Sıkça\s+Sorulan\s+Sorular|Frequently\s+Asked\s+Questions|\bFAQ\b", h, re.I)
        for _, h in insp.headings
    )
    if insp.has_faq_schema or has_faq_heading:
        add(
            "PAD_SEO_FAQ_STUFFING",
            "padding",
            9,
            source_label,
            1,
            "FAQPage şeması veya SSS/FAQ bölüm başlığı",
            "Erken aşama teknik araçta SEO SSS dolgusu yerine gerçek dokümantasyon/sınırlar bölümü koy.",
        )

    # 30. Loud startup / enterprise / disclaimer banners
    match_in_sources(
        "PAD_LOUD_STARTUP_CALLOUTS",
        "padding",
        8,
        [(source_label, visible_text)],
        r"(?:AIR-GAPPED\s*/\s*KURUMSAL|YASAL\s+SORUMLULUK\s+REDDİ\s+BEYANI|Trusted\s+by\s+\d[\d,+]*\s+(?:teams|companies|developers))",
        "Abartılı kurumsal/uyarı kutularını kaldır; sakin dipnot veya sade lisans satırı kullan.",
    )

    # 31. Accidental leaked chatbot residue
    match_in_sources(
        "PAD_CHATBOT_RESIDUE",
        "padding",
        12,
        [(source_label, visible_text)],
        r"(?:\bAs\s+an\s+AI\b|\bCertainly!\s+Here\s+is\b|\bLet(?:'s|\s+us)\s+dive\s+in\b|\bHere(?:'s|\s+is)\s+a\s+breakdown\b|\bI\s+hope\s+this\s+helps\b)",
        "Metinde kalmış yapay zekâ sohbet kalıntısını temizle.",
    )

    # 32. Authentic human-engineering counter-signal (reduces false positives on real engineering docs)
    has_honest_limits = bool(
        re.search(r"(?:Known\s+Limit|Non-?Goals|Caveats|Bilinen\s+Sınır|Kapsam\s+Sınır|Limitations)", visible_text, re.I)
    )
    raw_total = sum(f.points for f in findings)
    # Apply small -4 humility offset only when visual/layout slop is clean and explicit limitations exist
    if has_honest_limits and dim_points["visual"] == 0 and dim_points["layout"] == 0 and raw_total > 0:
        total_score = max(0, raw_total - 4)
    else:
        total_score = min(100, raw_total)

    verdict = "CLEAN" if total_score <= 15 else ("MIXED" if total_score <= 39 else "AI_SLOP")
    meta: Dict[str, object] = {
        "target": source_label,
        "word_count": word_count,
        "spa_thin_html": word_count < 60,
        "em_dash_count": em_count,
        "burstiness_cv": burstiness_cv,
        "badge_pill_count": insp.badge_pill_count,
        "has_honest_limits": has_honest_limits,
        "dimension_scores": dim_points,
        "finding_count": len(findings),
        "slop_score": total_score,
        "verdict": verdict,
    }
    return total_score, findings, meta


def audit_local_path(target: Path) -> Tuple[int, List[SlopFinding], Dict[str, object]]:
    if target.is_dir():
        html_path = target / "index.html"
        css_paths = sorted(target.glob("*.css"))
    else:
        html_path = target
        css_paths = sorted(target.parent.glob("*.css"))
        if not css_paths and (target.parent.parent / "styles.css").is_file():
            css_paths = [target.parent.parent / "styles.css"]
    if not html_path.is_file():
        raise FileNotFoundError(f"HTML dosyası bulunamadı: {html_path}")
    html_raw = html_path.read_text(encoding="utf-8", errors="replace")
    css_sources = [(p.name, p.read_text(encoding="utf-8", errors="replace")) for p in css_paths]
    return analyze_document(html_raw, css_sources, source_label=str(html_path))


def audit_site_directory(site_dir: Path, max_score: int = 15) -> Dict[str, object]:
    """Automatically audits root index.html and all subpage index.html files under a static site directory."""
    pages_found: List[Path] = []
    if (site_dir / "index.html").is_file():
        pages_found.append(site_dir / "index.html")
    for sub in sorted(site_dir.iterdir()):
        if not sub.is_dir() or sub.name in ("data", "uav-3d-studio", ".git", "node_modules"):
            continue
        idx = sub / "index.html"
        if idx.is_file():
            pages_found.append(idx)

    root_css = [(p.name, p.read_text(encoding="utf-8", errors="replace")) for p in sorted(site_dir.glob("*.css"))]
    page_rows: List[Dict[str, object]] = []
    for p in pages_found:
        rel = p.relative_to(site_dir).as_posix()
        html_raw = p.read_text(encoding="utf-8", errors="replace")
        local_css = [(c.name, c.read_text(encoding="utf-8", errors="replace")) for c in sorted(p.parent.glob("*.css"))]
        css_sources = local_css if p.parent == site_dir else (local_css + root_css)
        score, findings, meta = analyze_document(html_raw, css_sources, source_label=rel)
        page_rows.append(
            {
                "path": rel,
                "score": score,
                "verdict": meta["verdict"],
                "word_count": meta["word_count"],
                "burstiness_cv": meta["burstiness_cv"],
                "finding_count": len(findings),
                "dimension_scores": meta["dimension_scores"],
                "rules": [f.rule_id for f in findings],
            }
        )

    scores = [int(r["score"]) for r in page_rows]
    max_s = max(scores) if scores else 0
    mean_s = round(statistics.mean(scores), 2) if scores else 0.0
    return {
        "tool": "Citadel Slop Audit v2.1",
        "rule_count": 32,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "max_score_gate": max_score,
        "passed": all(s <= max_score for s in scores),
        "pages_audited": len(page_rows),
        "max_score": max_s,
        "mean_score": mean_s,
        "clean_pages": sum(1 for s in scores if s <= 15),
        "pages": page_rows,
    }


def fetch_url_bytes(url: str, timeout: float = 8.0, max_bytes: int = 1_500_000) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,text/css;q=0.9,*/*;q=0.5",
            "Accept-Encoding": "gzip",
            "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read(max_bytes)
        if resp.headers.get("Content-Encoding", "").lower() == "gzip":
            try:
                data = gzip.decompress(data)[:max_bytes]
            except Exception:
                pass
        return data


def _fetch_linked_css(url: str, html_raw: str, timeout: float) -> List[Tuple[str, str]]:
    css_sources: List[Tuple[str, str]] = []
    insp = StructuredHTMLInspector()
    insp.feed(html_raw)
    for href in insp.stylesheet_hrefs[:3]:
        if "fonts.googleapis.com" in href or "katex" in href:
            continue
        css_url = urllib.parse.urljoin(url, href)
        try:
            cbytes = fetch_url_bytes(css_url, timeout=min(5.0, timeout), max_bytes=600_000)
            css_sources.append((href.split("/")[-1][:40] or "style.css", cbytes.decode("utf-8", errors="replace")))
        except Exception:
            pass
    return css_sources


def audit_live_url(
    url: str,
    timeout: float = 8.0,
    fetch_css: bool = True,
    render_mode: str = "off",
) -> Dict[str, object]:
    """Fetches a live webpage (+ up to 3 CSS sheets) and runs the 32-rule auditor.

    render_mode:
      - 'off'    : Fast static HTTP fetch only (best for 1,000+ URL batch crawls).
      - 'auto'   : Static HTTP first; upgrades to headless Chromium/Playwright only when HTML is a thin JS SPA shell.
      - 'always' : Renders JS-hydrated DOM via headless Chromium/Playwright directly.
    """
    t0 = time.perf_counter()
    rendered_js = False
    try:
        html_raw = ""
        if render_mode == "always":
            dom = render_dom_headless(url, timeout=max(timeout, 10.0))
            if dom:
                html_raw = dom
                rendered_js = True
        if not html_raw:
            raw = fetch_url_bytes(url, timeout=timeout)
            html_raw = raw.decode("utf-8", errors="replace")

        if is_bot_challenge(html_raw):
            return {
                "status": "blocked",
                "url": url,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "error": "Anti-bot / CAPTCHA challenge gate detected (respected, not bypassed)",
            }

        css_sources = _fetch_linked_css(url, html_raw, timeout) if fetch_css else []
        score, findings, meta = analyze_document(html_raw, css_sources, source_label=url)

        if render_mode == "auto" and bool(meta.get("spa_thin_html")) and not rendered_js:
            dom = render_dom_headless(url, timeout=max(timeout, 10.0))
            if dom and not is_bot_challenge(dom):
                rendered_js = True
                css_sources = _fetch_linked_css(url, dom, timeout) if fetch_css else []
                score, findings, meta = analyze_document(dom, css_sources, source_label=url)

        meta["rendered_js"] = rendered_js
        return {
            "status": "ok",
            "url": url,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "meta": meta,
            "rules": [f.rule_id for f in findings],
            "findings": [asdict(f) for f in findings],
        }
    except Exception as exc:
        return {
            "status": "error",
            "url": url,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            "error": str(exc)[:180],
        }


def run_batch_crawl(
    urls: List[str],
    workers: int,
    timeout: float,
    out_jsonl: Optional[Path],
    render_mode: str = "off",
) -> List[Dict[str, object]]:
    """Polite concurrent scanner capable of auditing hundreds or thousands of URLs with streaming JSONL output."""
    # Deduplicate preserving order
    deduped = list(dict.fromkeys(urls))
    results: List[Dict[str, object]] = []
    out_f = open(out_jsonl, "w", encoding="utf-8") if out_jsonl else None
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(24, workers))) as pool:
            futs = {pool.submit(audit_live_url, u, timeout, True, render_mode): u for u in deduped}
            for fut in concurrent.futures.as_completed(futs):
                rec = fut.result()
                results.append(rec)
                if out_f:
                    out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    out_f.flush()
    finally:
        if out_f:
            out_f.close()
    return results


def print_single_report(score: int, findings: List[SlopFinding], meta: Dict[str, object]) -> None:
    print("=" * 76)
    print(f"SLOP AUDIT v2.1 (32 rules): {meta['target']}")
    dims = meta["dimension_scores"]
    print(
        f"Score: {score}/100 | Verdict: {meta['verdict']} | Findings: {len(findings)} | "
        f"Words: {meta['word_count']} | Burstiness CV: {meta['burstiness_cv']}"
    )
    print(
        f"Dimensions -> Visual:{dims['visual']}  Layout:{dims['layout']}  "
        f"Lexicon:{dims['lexicon']}  Rhetoric:{dims['rhetoric']}  Padding:{dims['padding']}"
    )
    print("=" * 76)
    if not findings:
        print("  [PASS] 0 AI-slop fingerprints detected. Clean technical presentation.")
    else:
        for f in findings:
            print(f"  [-{f.points:2d}] [{f.rule_id}] ({f.dimension}) {f.source}:{f.line}")
            print(f"        Evidence: {f.evidence}")
            print(f"        Fix     : {f.fix_hint}")
    print("=" * 76)


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="slop_audit",
        description="Citadel Anti-AI-Slop v2.1 — 32-Rule Website, CSS & Copy Auditor + Concurrent Web Corpus Crawler + Headless CSR Render",
    )
    parser.add_argument("target", nargs="?", help="Local site directory or HTML file path")
    parser.add_argument("--url", help="Audit a single live HTTP/HTTPS URL (+ linked stylesheets)")
    parser.add_argument("--crawl", help="Text file with one URL per line for concurrent batch corpus scanning")
    parser.add_argument("--sitemap", help="XML sitemap URL (e.g. https://site/sitemap.xml) to extract and batch-audit pages")
    parser.add_argument("--limit", type=int, default=200, help="Max URLs to scan in --sitemap / --crawl mode (default: 200)")
    parser.add_argument("--benchmark", help="Labeled JSON file {'human_engineering': [...], 'modern_saas_and_ai': [...]}")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent workers for --crawl / --benchmark (default: 8)")
    parser.add_argument("--timeout", type=float, default=8.0, help="Per-URL HTTP timeout seconds (default: 8.0)")
    parser.add_argument(
        "--render",
        choices=("off", "auto", "always"),
        default=None,
        help="Headless JS rendering for CSR SPAs: off, auto (default for --url), always",
    )
    parser.add_argument("--all-pages", action="store_true", help="Audit root and all subpage index.html files in target site directory")
    parser.add_argument("--write-report", help="Write verified JSON audit report to file (e.g. site/data/slop_report.json)")
    parser.add_argument("--out", help="Optional JSONL output path for --crawl / --benchmark")
    parser.add_argument("--max-score", type=int, default=15, help="Max passing slop score for CI exit code (default: 15)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    args = parser.parse_args()
    batch_render = args.render or "off"
    url_render = args.render or "auto"

    if args.benchmark:
        groups = json.loads(Path(args.benchmark).read_text(encoding="utf-8"))
        out_p = Path(args.out) if args.out else None
        report: Dict[str, object] = {}
        rule_freq: Counter[str] = Counter()
        for gname, urls in groups.items():
            recs = run_batch_crawl(urls, args.workers, args.timeout, None, render_mode=batch_render)
            ok = [r for r in recs if r["status"] == "ok"]
            blocked = sum(1 for r in recs if r["status"] == "blocked")
            scores = [int(r["meta"]["slop_score"]) for r in ok]
            for r in ok:
                for rid in r["rules"]:
                    rule_freq[rid] += 1
            mean_s = round(statistics.mean(scores), 1) if scores else 0.0
            med_s = round(statistics.median(scores), 1) if scores else 0.0
            report[gname] = {
                "scanned": len(urls),
                "ok": len(ok),
                "blocked": blocked,
                "mean_score": mean_s,
                "median_score": med_s,
                "clean_pct": round(100.0 * sum(1 for s in scores if s <= 15) / max(1, len(scores)), 1),
                "slop_pct": round(100.0 * sum(1 for s in scores if s >= 40) / max(1, len(scores)), 1),
                "sites": sorted(
                    [(int(r["meta"]["slop_score"]), r["meta"]["verdict"], r["url"], r["rules"]) for r in ok],
                    key=lambda x: -x[0],
                ),
            }
        if out_p:
            out_p.write_text(json.dumps({"benchmark": report, "top_rules": rule_freq.most_common(20)}, indent=2, ensure_ascii=False), encoding="utf-8")
        if args.json:
            print(json.dumps({"benchmark": report, "top_rules": rule_freq.most_common(15)}, indent=2, ensure_ascii=False))
            return
        print("=" * 76)
        print("EMPIRICAL LIVE-WEB BENCHMARK (SLOP AUDIT v2.1)")
        print("=" * 76)
        for gname, st in report.items():
            print(
                f"[{gname}] ok={st['ok']}/{st['scanned']} (blocked={st['blocked']}) | mean={st['mean_score']} | "
                f"median={st['median_score']} | CLEAN={st['clean_pct']}% | AI_SLOP={st['slop_pct']}%"
            )
            for sc, verd, u, rls in st["sites"][:8]:
                print(f"   {sc:3d} ({verd:7s}) {u:44s} {','.join(rls[:3])}")
        print("-" * 76)
        print("Top triggered rules across live corpus:", ", ".join(f"{k}:{v}" for k, v in rule_freq.most_common(8)))
        return

    if args.sitemap:
        xml_txt = fetch_url_bytes(args.sitemap, timeout=args.timeout).decode("utf-8", errors="replace")
        urls = re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", xml_txt, flags=re.I)[: max(1, args.limit)]
        recs = run_batch_crawl(urls, args.workers, args.timeout, Path(args.out) if args.out else None, render_mode=batch_render)
        ok = [r for r in recs if r["status"] == "ok"]
        blocked = sum(1 for r in recs if r["status"] == "blocked")
        scores = [int(r["meta"]["slop_score"]) for r in ok]
        rf: Counter[str] = Counter()
        for r in ok:
            rf.update(r["rules"])
        print(
            f"Sitemap {args.sitemap}: audited {len(ok)}/{len(urls)} pages (blocked={blocked}) | "
            f"Mean={statistics.mean(scores) if scores else 0:.1f} | "
            f"CLEAN={sum(1 for s in scores if s <= 15)} | MIXED={sum(1 for s in scores if 15 < s < 40)} | "
            f"AI_SLOP={sum(1 for s in scores if s >= 40)}"
        )
        print("Top rules:", ", ".join(f"{k}({v})" for k, v in rf.most_common(10)) or "none")
        return

    if args.crawl:
        urls = [
            ln.strip()
            for ln in Path(args.crawl).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ][: max(1, args.limit)]
        recs = run_batch_crawl(urls, args.workers, args.timeout, Path(args.out) if args.out else None, render_mode=batch_render)
        ok = [r for r in recs if r["status"] == "ok"]
        blocked = sum(1 for r in recs if r["status"] == "blocked")
        rendered = sum(1 for r in ok if r["meta"].get("rendered_js"))
        scores = [int(r["meta"]["slop_score"]) for r in ok]
        rf: Counter[str] = Counter()
        for r in ok:
            rf.update(r["rules"])
        print(
            f"Crawled {len(ok)}/{len(urls)} URLs (blocked={blocked}, js_rendered={rendered}) | "
            f"Mean={statistics.mean(scores) if scores else 0:.1f} | "
            f"Median={statistics.median(scores) if scores else 0:.1f} | "
            f"CLEAN={sum(1 for s in scores if s <= 15)} | MIXED={sum(1 for s in scores if 15 < s < 40)} | "
            f"AI_SLOP={sum(1 for s in scores if s >= 40)}"
        )
        print("Top rules:", ", ".join(f"{k}({v})" for k, v in rf.most_common(10)))
        return

    if args.url:
        rec = audit_live_url(args.url, timeout=args.timeout, render_mode=url_render)
        if rec["status"] != "ok":
            print(f"[{rec['status'].upper()}] {rec['url']}: {rec.get('error')}", file=sys.stderr)
            sys.exit(2)
        if args.json:
            print(json.dumps(rec, ensure_ascii=False, indent=2))
        else:
            fobjs = [SlopFinding(**f) for f in rec["findings"]]
            print_single_report(int(rec["meta"]["slop_score"]), fobjs, rec["meta"])
        sys.exit(0 if int(rec["meta"]["slop_score"]) <= args.max_score else 1)

    if not args.target:
        parser.error("Provide a local target path, --url, --crawl, or --benchmark.")

    target_path = Path(args.target)
    if args.all_pages and target_path.is_dir():
        rep = audit_site_directory(target_path, max_score=args.max_score)
        if args.write_report:
            rp = Path(args.write_report)
            rp.parent.mkdir(parents=True, exist_ok=True)
            rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        else:
            print("=" * 76)
            print(
                f"SLOP AUDIT v2.1 SITE GATE ({rep['pages_audited']} pages): "
                f"Max={rep['max_score']}/100 | Mean={rep['mean_score']} | "
                f"CLEAN={rep['clean_pages']}/{rep['pages_audited']} | Gate<={args.max_score}: {'PASS' if rep['passed'] else 'FAIL'}"
            )
            print("=" * 76)
            for row in rep["pages"]:
                rtxt = ",".join(row["rules"]) or "none"
                print(f"  {row['score']:3d}/100 ({row['verdict']:7s})  {row['path']:34s}  words={row['word_count']:4d}  rules={rtxt}")
            print("=" * 76)
        sys.exit(0 if rep["passed"] else 1)

    score, findings, meta = audit_local_path(target_path)
    if args.write_report:
        rp = Path(args.write_report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps({"meta": meta, "findings": [asdict(f) for f in findings]}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps({"meta": meta, "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
    else:
        print_single_report(score, findings, meta)
    sys.exit(0 if score <= args.max_score else 1)


if __name__ == "__main__":
    main()
