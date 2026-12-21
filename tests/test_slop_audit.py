# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
# Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License.
"""Unit tests for scripts/slop_audit.py v2.0 (32-rule Anti-AI-Slop auditor)."""

import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

import slop_audit  # noqa: E402


SYNTHETIC_AI_SLOP_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head><title>NextGen AI</title>
<script type="application/ld+json">{"@type":"FAQPage"}</script>
</head>
<body>
  <div class="eyebrow"><span class="live-dot animate-pulse"></span>v1.0 Live</div>
  <h1>The Future of <span class="bg-clip-text text-transparent from-indigo-500 to-purple-500">Seamless</span> Workflows</h1>
  <div class="browser-demo-preview rounded-3xl backdrop-blur-lg">
    <p>NextGen AI is not just a tool — it's a revolutionary, cutting-edge, world-class firewall and guardrail that lets you delve into an intricate tapestry of multifaceted realms, fostering synergy and showcasing seamless, effortless, and transformative results.</p>
    <p>It is fast, secure, and scalable, ensuring effortless onboarding, highlighting key metrics, and underscoring our pivotal testament to excellence.</p>
  </div>
  <div class="telemetry-grid">99.99% uptime · 10x faster · 10,000+ developers</div>
  <div>01 · PRIMARY USE CASE · 02 · ENTERPRISE · 03 · SCALE</div>
  <div class="card"><div class="card"><div class="card"><div class="card">Nested</div></div></div></div>
  <h2>🚀 Features</h2><h3>✨ Why Us</h3>
  <ul>
    <li><strong>Speed:</strong> Blazing fast.</li>
    <li><strong>Power:</strong> Supercharged engine.</li>
    <li><strong>Scale:</strong> Enterprise-grade.</li>
    <li><strong>Trust:</strong> Bulletproof armor.</li>
    <li><strong>Magic:</strong> Effortless setup.</li>
    <li><strong>Focus:</strong> Seamless flow.</li>
  </ul>
  <p>"Best tool ever!" — Sarah Chen, Acme Corp ★★★★★ ★★★★★</p>
  <p>Most Popular — Book a Demo — As an AI, let's dive in!</p>
</body>
</html>"""

SYNTHETIC_AI_SLOP_CSS = """
.hero { background-image: radial-gradient(rgba(255,255,255,0.1) 1px, transparent 1px); backdrop-filter: blur(16px); border-radius: 24px; }
"""

SYNTHETIC_HUMAN_DOC_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head><title>libfoo 1.4 Reference</title></head>
<body>
  <main>
    <h1>libfoo 1.4 — Fixed-Point FFT Library</h1>
    <p>libfoo computes radix-2 and radix-4 fast Fourier transforms in C99 with zero heap allocation. It targets Cortex-M4 and x86_64 hosts.</p>
    <h2>Measured Throughput</h2>
    <p>On an STM32F407 at 168 MHz, a 1024-point Q15 transform completes in 0.41 ms. Peak stack usage is 128 bytes. On x86_64 AVX2, the same transform takes 4.2 microseconds.</p>
    <h2>Known Limitations</h2>
    <p>Only power-of-two lengths from 16 to 4096 are supported. Odd-length primes require Bluestein padding outside this library.</p>
  </main>
</body>
</html>"""


class TestSlopAuditV2(unittest.TestCase):
    def test_synthetic_ai_slop_scores_high(self):
        score, findings, meta = slop_audit.analyze_document(
            SYNTHETIC_AI_SLOP_HTML, [("app.css", SYNTHETIC_AI_SLOP_CSS)], "slop.html"
        )
        rules = {f.rule_id for f in findings}
        self.assertGreaterEqual(score, 75)
        self.assertEqual(meta["verdict"], "AI_SLOP")
        for expected in (
            "VIS_INDIGO_VIOLET_GRADIENT",
            "VIS_GLOWING_STATUS_DOT",
            "VIS_DOT_GRID_OR_GLOW_BLOB",
            "LAY_NUMBERED_BENTO_MARKERS",
            "LAY_TESTIMONIAL_CLICHE",
            "LEX_EN_TIER1_EXCESS",
            "LEX_EN_SAAS_BUZZWORDS",
            "RHE_NOT_JUST_X_BUT_Y",
            "RHE_EMOJI_HEADING_SPAM",
            "PAD_SEO_FAQ_STUFFING",
            "PAD_CHATBOT_RESIDUE",
        ):
            self.assertIn(expected, rules, f"Expected rule {expected} to trigger")

    def test_clean_human_engineering_doc_scores_zero(self):
        score, findings, meta = slop_audit.analyze_document(
            SYNTHETIC_HUMAN_DOC_HTML, [], "human.html"
        )
        self.assertEqual(score, 0, f"False positives on clean engineering doc: {findings}")
        self.assertEqual(meta["verdict"], "CLEAN")

    def test_turkish_llm_phrases_caught(self):
        tr_html = (
            "<html><body><h1>Hızla Gelişen Teknoloji</h1>"
            "<p>Günümüz dünyasında yapay zeka önemli bir rol oynamaktadır. "
            "Bu sistem derinlemesine analiz sunar ve sorunsuz bir şekilde çalışır. "
            "Sonuç olarak benzersiz bir deneyim sağlar.</p></body></html>"
        )
        score, findings, _ = slop_audit.analyze_document(tr_html, [], "tr.html")
        rules = {f.rule_id for f in findings}
        self.assertIn("LEX_TR_LLM_EXCESS", rules)
        self.assertGreater(score, 0)

    def test_citadel_site_passes_clean_gate(self):
        site_dir = ROOT_DIR / "site"
        if (site_dir / "index.html").is_file():
            rep = slop_audit.audit_site_directory(site_dir, max_score=15)
            self.assertTrue(rep["passed"], f"Citadel site exceeded CLEAN gate: {rep['pages']}")
            self.assertGreaterEqual(rep["pages_audited"], 9)
            self.assertLessEqual(rep["max_score"], 15)

    def test_bot_challenge_detected_without_bypass(self):
        cf_html = "<!DOCTYPE html><html><head><title>Just a moment...</title></head><body>cf-turnstile</body></html>"
        self.assertTrue(slop_audit.is_bot_challenge(cf_html))
        self.assertFalse(slop_audit.is_bot_challenge(SYNTHETIC_HUMAN_DOC_HTML))

    def test_docs_blockquote_and_unbundled_tailwind_no_false_positives(self):
        docs_css = """
        .navbar { backdrop-filter: blur(10px); border-radius: 2px; }
        .avatar { border-radius: 24px; }
        blockquote { border-left: 4px solid #3b82f6; }
        .admonition-note { border-left: 4px solid #2563eb; }
        .admonition-tip { border-left: 4px solid #16a34a; }
        .admonition-warning { border-left: 4px solid #d97706; }
        .admonition-danger { border-left: 4px solid #dc2626; }
        """
        score, findings, meta = slop_audit.analyze_document(
            SYNTHETIC_HUMAN_DOC_HTML, [("docs.css", docs_css)], "docs.html"
        )
        rules = {f.rule_id for f in findings}
        self.assertNotIn("VIS_GLASSMORPHISM_MAX_RADIUS", rules)
        self.assertNotIn("VIS_COLORED_LEFT_BORDER_CARD", rules)
        self.assertEqual(score, 0)
        self.assertEqual(meta["verdict"], "CLEAN")


if __name__ == "__main__":
    unittest.main()
