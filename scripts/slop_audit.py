#!/usr/bin/env python3
# Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License.
"""
slop_audit.py — Deterministic Anti-AI-Slop Auditor for Engineering Websites & Docs.

Scans an HTML/CSS static site directory (or single index.html) for objective visual,
structural, and copywriting fingerprints of generic LLM-generated SaaS landing pages
("AI slop") and emits an actionable 0-100 Slop Score (0 = clean human engineering style).

Usage:
    python scripts/slop_audit.py site/
    python scripts/slop_audit.py site/ --max-score 15 --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, asdict
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass


@dataclass
class SlopFinding:
    rule_id: str
    category: str
    points: int
    file: str
    line: int
    evidence: str
    fix_hint: str


class VisibleTextExtractor(HTMLParser):
    """Extracts human-visible text from HTML while ignoring script/style/svg/code blocks."""

    def __init__(self) -> None:
        super().__init__()
        self._skip = 0
        self.chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag.lower() in ("script", "style", "svg", "noscript", "template"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style", "svg", "noscript", "template"):
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data: str) -> None:
        if self._skip == 0:
            s = data.strip()
            if s:
                self.chunks.append(s)


def _find_line(text: str, start_idx: int) -> int:
    return text.count("\n", 0, max(0, start_idx)) + 1


def _snippet(text: str, start: int, end: int, pad: int = 32) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    return " ".join(text[lo:hi].split())[:110]


def audit_site(target: Path) -> Tuple[int, List[SlopFinding], dict]:
    if target.is_dir():
        html_path = target / "index.html"
        css_paths = sorted(target.glob("*.css"))
    else:
        html_path = target
        css_paths = sorted(target.parent.glob("*.css"))

    if not html_path.is_file():
        raise FileNotFoundError(f"index.html bulunamadı: {html_path}")

    html_raw = html_path.read_text(encoding="utf-8", errors="replace")
    html_name = html_path.name
    css_blobs = [(p.name, p.read_text(encoding="utf-8", errors="replace")) for p in css_paths]

    ext = VisibleTextExtractor()
    ext.feed(html_raw)
    visible_text = " ".join(ext.chunks)
    words = re.findall(r"\b\w+\b", visible_text, flags=re.UNICODE)
    word_count = max(1, len(words))

    findings: List[SlopFinding] = []

    def add_match(
        rule_id: str,
        category: str,
        points: int,
        fname: str,
        src: str,
        pattern: str,
        fix_hint: str,
        flags: int = re.IGNORECASE,
    ) -> bool:
        m = re.search(pattern, src, flags)
        if not m:
            return False
        findings.append(
            SlopFinding(
                rule_id=rule_id,
                category=category,
                points=points,
                file=fname,
                line=_find_line(src, m.start()),
                evidence=_snippet(src, m.start(), m.end()),
                fix_hint=fix_hint,
            )
        )
        return True

    # --- Category A: Visual SaaS AI Template Clichés ---
    add_match(
        "SLOP_LIVE_DOT",
        "visual",
        10,
        html_name,
        html_raw,
        r'class="[^"]*(?:live-dot|animate-pulse|pulse-dot|status-dot)[^"]*"',
        "Yeşil yanıp sönen sahte 'canlı' nokta ve hap rozetlerini kaldır; sade metin sürüm satırı kullan.",
    )

    for cname, craw in css_blobs:
        if add_match(
            "SLOP_DOT_GRID_HERO",
            "visual",
            10,
            cname,
            craw,
            r"--grid-dot|radial-gradient\([^)]*1px",
            "Hero kutusundaki noktalı/ızgaralı koyu SaaS zemin desenini kaldır; düz kağıt veya temiz tek renk zemin kullan.",
        ):
            break

    add_match(
        "SLOP_GRADIENT_ACCENT_HEADLINE",
        "visual",
        10,
        html_name,
        html_raw,
        r'class="[^"]*(?:accent-word|gradient-text|bg-clip-text)[^"]*"',
        "Başlık içinde tek kelimeyi neon renge/gradyana boyama; tek renkli sakin tipografi kullan.",
    )

    bento_hits = list(re.finditer(r"\b0[1-6]\s*[·/|]\s*[A-ZÇĞİÖŞÜ]", visible_text))
    if len(bento_hits) >= 3:
        m0 = re.search(r"01\s*[·/|]", html_raw)
        findings.append(
            SlopFinding(
                rule_id="SLOP_NUMBERED_BENTO_CARDS",
                category="visual",
                points=12,
                file=html_name,
                line=_find_line(html_raw, m0.start()) if m0 else 1,
                evidence=f"{len(bento_hits)} adet '01 · / 02 · / 03 ·' numaralı pazarlama kartı bulundu",
                fix_hint="Numaralı bento 'Kimler İçin?' satış kartlarını kaldır; sade madde listesi veya doğrudan çalışan örnek koy.",
            )
        )

    add_match(
        "SLOP_KPI_BRAG_STRIP",
        "visual",
        10,
        html_name,
        html_raw,
        r'class="[^"]*(?:telemetry-grid|kpi-grid|metric-cell|stats-grid)[^"]*"',
        "Birim test ve iç sayaçları dev KPI övünme kutuları yapma; teknik özet tablosu veya sade dipnot kullan.",
    )

    add_match(
        "SLOP_FAKE_TERMINAL_HERO",
        "visual",
        8,
        html_name,
        html_raw,
        r"browser-[a-z0-9_-]+-preview|//\s*zero-eval",
        "Hero içine dekoratif sahte terminal başlığı koyma; doğrudan gerçek girdi/çıktı aracı veya gerçek veri göster.",
    )

    add_match(
        "SLOP_DARK_SAAS_DEFAULT",
        "visual",
        6,
        html_name,
        html_raw,
        r'<html[^>]*data-theme="dark"',
        "Mühendislik belgelerinde varsayılan olarak aydınlık/kağıt tema kullan; koyu temayı isteğe bağlı düğme yap.",
    )

    # --- Category B: AI Copywriting & Hype Inflation ---
    add_match(
        "SLOP_NOT_JUST_X_BUT_Y",
        "copy",
        10,
        html_name,
        html_raw,
        r"yalnızca\s+[^.<]{3,60}\s+değil|sadece\s+[^.<]{3,60}\s+değil|not\s+just\s+[^.<]{3,60}\s+(?:—|–|;|-|but)",
        "'Yalnızca X değil; Y'dir' klasik LLM retoriğini sil; aracın ne yaptığını tek düz cümleyle yaz.",
    )

    fortress_matches = re.findall(
        r"\b(?:kalkan[ıiu]?|zırh[ıiu]?|mühürlü|sıfır[\s-]taviz|güvenlik duvarı|guardrail|firewall|fortress|unbreakable|bulletproof|armor)\b",
        visible_text,
        flags=re.IGNORECASE,
    )
    if len(fortress_matches) >= 3:
        m = re.search(
            r"\b(?:kalkan[ıiu]?|zırh[ıiu]?|mühürlü|sıfır[\s-]taviz|güvenlik duvarı|guardrail|firewall|fortress)\b",
            html_raw,
            flags=re.IGNORECASE,
        )
        pts = min(14, 4 + len(fortress_matches) * 2)
        findings.append(
            SlopFinding(
                rule_id="SLOP_FORTRESS_MILITARY_HYPE",
                category="copy",
                points=pts,
                file=html_name,
                line=_find_line(html_raw, m.start()) if m else 1,
                evidence=f"{len(fortress_matches)} askerî/kale klişesi: {', '.join(sorted({w.lower() for w in fortress_matches})[:6])}",
                fix_hint="'Kalkan/Zırh/Mühür/Duvar' yerine 'denetleyici, çözücü, doğrulayıcı, kütüphane' gibi yalın mühendislik terimleri kullan.",
            )
        )

    buzz_matches = re.findall(
        r"\b(?:devrim niteliğinde|oyun değiştirici|kusursuz|revolutionary|game[\s-]changer|seamless|unleash|supercharge|elevate|delve|tapestry|cutting[\s-]edge|next[\s-]gen|world[\s-]class|enterprise[\s-]grade)\b",
        visible_text,
        flags=re.IGNORECASE,
    )
    if buzz_matches:
        m = re.search(re.escape(buzz_matches[0]), html_raw, flags=re.IGNORECASE)
        findings.append(
            SlopFinding(
                rule_id="SLOP_AI_BUZZWORDS",
                category="copy",
                points=min(12, 6 + len(buzz_matches) * 2),
                file=html_name,
                line=_find_line(html_raw, m.start()) if m else 1,
                evidence=f"Pazarlama klişeleri: {', '.join(sorted({w.lower() for w in buzz_matches})[:6])}",
                fix_hint="Sıfatları sil; ölçülebilir sayı veya somut davranış yaz.",
            )
        )

    add_match(
        "SLOP_LLM_HALLUCINATION_PITCH",
        "copy",
        8,
        html_name,
        html_raw,
        r"<h1[^>]*>[^<]*(?:LLM\s+Halüsinasyon|LLM\s+Hallucination)[^<]*</h1>",
        "H1 başlığını 'LLM Halüsinasyonu' klişesiyle açma; aracın gerçek mühendislik işlevini (ör. Boyut Analizi & İHA Aerodinamik Çözücüsü) yaz.",
    )

    em_dashes = visible_text.count("—")
    em_per_100 = (em_dashes * 100.0) / word_count
    if em_dashes >= 10 and em_per_100 > 1.2:
        findings.append(
            SlopFinding(
                rule_id="SLOP_EXCESSIVE_EM_DASH",
                category="copy",
                points=6,
                file=html_name,
                line=1,
                evidence=f"Görünür metinde {em_dashes} adet uzun tire '—' ({em_per_100:.2f} / 100 kelime)",
                fix_hint="Uzun tireleri (—) nokta, virgül veya iki nokta ile değiştir.",
            )
        )

    # --- Category C: Fake-Startup Padding ---
    add_match(
        "SLOP_SEO_FAQ_STUFFING",
        "padding",
        10,
        html_name,
        html_raw,
        r'"@type"\s*:\s*"FAQPage"|Sıkça Sorulan Sorular|Frequently Asked Questions',
        "v0.x teknik araçtan SEO amaçlı SSS/FAQ akordeonlarını kaldır; gerçek dokümantasyon ve kapsama yer ver.",
    )

    add_match(
        "SLOP_LOUD_STARTUP_BOXES",
        "padding",
        8,
        html_name,
        html_raw,
        r"AIR-GAPPED\s*/\s*KURUMSAL|YASAL SORUMLULUK REDDİ BEYANI",
        "Dev sarı yasal uyarı ve kurumsal satış kartlarını kaldır; sakin bir lisans/sorumluluk satırını altbilgiye (footer) indir.",
    )

    total_score = min(100, sum(f.points for f in findings))
    verdict = "CLEAN" if total_score <= 15 else ("MIXED" if total_score <= 40 else "AI_SLOP")
    meta = {
        "target": str(html_path),
        "word_count": word_count,
        "em_dash_count": em_dashes,
        "finding_count": len(findings),
        "slop_score": total_score,
        "verdict": verdict,
    }
    return total_score, findings, meta


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="slop_audit",
        description="Deterministic Anti-AI-Slop Static Site & Copy Auditor (0=Clean, 100=Peak AI Slop)",
    )
    parser.add_argument("target", help="Site directory (containing index.html) or HTML file path")
    parser.add_argument("--max-score", type=int, default=15, help="Maximum passing slop score (default: 15)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON report")
    args = parser.parse_args()

    score, findings, meta = audit_site(Path(args.target))

    if args.json:
        print(json.dumps({"meta": meta, "findings": [asdict(f) for f in findings]}, ensure_ascii=False, indent=2))
        sys.exit(0 if score <= args.max_score else 1)

    print("=" * 72)
    print(f"SLOP AUDIT: {meta['target']}")
    print(f"Score: {score}/100  |  Verdict: {meta['verdict']}  |  Findings: {len(findings)}  |  Words: {meta['word_count']}")
    print("=" * 72)
    if not findings:
        print("  [PASS] 0 AI-slop fingerprints detected. Clean technical presentation.")
    else:
        for f in findings:
            print(f"  [-{f.points:2d}] [{f.rule_id}] {f.file}:{f.line}")
            print(f"        Kanit : {f.evidence}")
            print(f"        Cozum : {f.fix_hint}")
    print("=" * 72)
    sys.exit(0 if score <= args.max_score else 1)


if __name__ == "__main__":
    main()
