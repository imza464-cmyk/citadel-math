#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
# Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
"""Generate one indexable static page per site section from site/index.html + refresh sitemap.xml.

Each section gets its own URL, <title>, description and canonical so Google can rank
the site for many queries instead of one brand keyword. Run after build_site.py stamps hashes.
"""

import html
import os
import re
import sys
from datetime import date

SITE_DIR = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(SITE_DIR, "index.html")
BASE_URL = "https://imza464-cmyk.github.io/citadel-math/"

# sec -> (slug, title, description)
PAGES = {
    "sandbox": (
        "z7-boyut-analizi",
        "Z⁷ Boyut Analizi Stüdyosu — Canlı Fizik Formül Doğrulama | Citadel-Math",
        "Formülünüzü yazın, Z⁷ SI boyut kalkanı birim ve boyut tutarsızlığını anında yakalasın. Tarayıcıda çalışan canlı boyutsal analiz motoru.",
    ),
    "uavflow": (
        "iha-3d-cfd",
        "3D İHA Aerodinamik, Hacimsel CFD & Canlı Stüdyo (kmath flow) | Citadel-Math",
        "Saf Rust XFOIL Panel+BL, 3B VLM + Biot-Savart kanat ucu girdapları, QPROP BEMT, 2B/3B D3Q19 LBM, STL/VTK ihracı ve canlı WebGL2 3B İHA demosu.",
    ),
    "laws": (
        "fizik-yasalari",
        "381 Kanonik Fizik Yasası Kataloğu — Formül, Boyut ve Rejim | Citadel-Math",
        "40 disipline yayılmış, Z⁷ boyut doğrulamalı 381 kanonik fizik yasası. Mekanik, İHA aerodinamiği, termodinamik, elektromanyetizma ve daha fazlası.",
    ),
    "ontology": (
        "z7-sembol-ontolojisi",
        "Z⁷ Fiziksel Sembol Ontolojisi — 658 Sembol ve SI Boyutları | Citadel-Math",
        "658 fiziksel sembolün SI boyut vektörleri (Z⁷), birimleri ve anlamları. Boyutsal analiz için tekil doğruluk kaynağı.",
    ),
    "codata": (
        "nist-codata-sabitleri",
        "NIST CODATA 2022 Fiziksel Sabitler Tablosu — 355 Sabit | Citadel-Math",
        "355 NIST CODATA 2022 temel fiziksel sabiti: değer, birim ve tam hassasiyetli dize. Aranabilir sabitler tablosu.",
    ),
    "materials": (
        "muhendislik-malzemeleri",
        "Mühendislik Malzemeleri Veritabanı — 88 Malzeme, Ashby Grafiği | Citadel-Math",
        "88 havacılık, İHA gövde, yapısal ve termal koruma malzemesinin mekanik ve termal özellikleri. Kategori filtresi, sıralama ve Ashby grafiği.",
    ),
    "mcp": (
        "kmath-mcp-sunucusu",
        "kmath MCP Sunucusu — 16 Araçlı Çevrimdışı Fizik & İHA MCP | Citadel-Math",
        "Claude Desktop, Cursor ve Windsurf için 16 araçlı deterministik fizik, boyut analizi ve 3B İHA CFD MCP sunucusu. Docker, uvx ve yerel Python kurulumu.",
    ),
    "benchmarks": (
        "performans-ve-indir",
        "Citadel-Math Performans Kıyaslaması ve v0.2.3 İndirme | Matematik Çekirdeği",
        "Citadel-Math v0.2.3 gecikme ölçümleri, standart ve literatür kıyaslaması, sorun giderme ve indirme bağlantıları.",
    ),
}


def _set_meta(doc: str, pattern: str, new_tag: str) -> str:
    out, n = re.subn(pattern, lambda _m: new_tag, doc, count=1)
    if n != 1:
        raise RuntimeError(f"meta not found: {pattern}")
    return out


def build_page(src: str, sec: str, slug: str, title: str, desc: str) -> str:
    url = f"{BASE_URL}{slug}/"
    t = html.escape(title, quote=False)
    d = html.escape(desc, quote=True)
    doc = src
    doc = _set_meta(doc, r"<title>.*?</title>", f"<title>{t}</title>")
    doc = _set_meta(doc, r'<meta name="description"[^>]*>', f'<meta name="description" content="{d}">')
    doc = _set_meta(doc, r'<meta property="og:title"[^>]*>', f'<meta property="og:title" content="{html.escape(title, quote=True)}">')
    doc = _set_meta(doc, r'<meta property="og:description"[^>]*>', f'<meta property="og:description" content="{d}">')
    doc = _set_meta(doc, r'<meta property="og:url"[^>]*>', f'<meta property="og:url" content="{url}">')
    doc = _set_meta(doc, r'<meta name="twitter:title"[^>]*>', f'<meta name="twitter:title" content="{html.escape(title, quote=True)}">')
    doc = _set_meta(doc, r'<meta name="twitter:description"[^>]*>', f'<meta name="twitter:description" content="{d}">')
    doc = _set_meta(doc, r'<link rel="canonical"[^>]*>', f'<link rel="canonical" href="{url}">')

    # JSON-LD: ana sayfadaki FAQ/Software şeması yerine bölüme özgü WebPage + BreadcrumbList.
    ld = (
        '<script type="application/ld+json">{"@context":"https://schema.org","@graph":['
        f'{{"@type":"WebPage","name":{_js(title)},"description":{_js(desc)},"url":"{url}","inLanguage":"tr",'
        f'"isPartOf":{{"@type":"WebSite","name":"Citadel-Math","url":"{BASE_URL}"}}}},'
        '{"@type":"BreadcrumbList","itemListElement":['
        f'{{"@type":"ListItem","position":1,"name":"Citadel-Math","item":"{BASE_URL}"}},'
        f'{{"@type":"ListItem","position":2,"name":{_js(title.split(" | ")[0])},"item":"{url}"}}]}}]}}</script>'
    )
    doc, n = re.subn(r'<script type="application/ld\+json">.*?</script>', lambda _m: ld, doc, count=1, flags=re.S)
    if n != 1:
        raise RuntimeError("ld+json block not found")

    # Göreli varlık yolları bir seviye yukarı.
    doc = doc.replace('href="./styles.css', 'href="../styles.css')
    doc = doc.replace('src="./data/ssot_bundle.js', 'src="../data/ssot_bundle.js')
    doc = doc.replace('src="./app.js', 'src="../app.js')
    doc = doc.replace('src="./uav-3d-preview.png', 'src="../uav-3d-preview.png')
    doc = doc.replace('href="./uav-3d-studio/', 'href="../uav-3d-studio/')
    doc = doc.replace('href="./slop-audit/', 'href="../slop-audit/')

    # Bölümü statik olarak aktif yap (JS'siz tarayıcı/bot da doğru içeriği görsün).
    doc = doc.replace('<section id="sec-overview" class="section active">', '<section id="sec-overview" class="section">')
    doc = doc.replace(f'<section id="sec-{sec}" class="section">', f'<section id="sec-{sec}" class="section active">')
    doc = doc.replace('<button class="nav-pill active" data-sec="overview">', '<button class="nav-pill" data-sec="overview">')
    doc = doc.replace(f'<button class="nav-pill" data-sec="{sec}">', f'<button class="nav-pill active" data-sec="{sec}">')
    doc = doc.replace('<body>', f'<body data-sec="{sec}">', 1)
    doc = doc.replace('<a href="#overview" class="brand" data-nav="overview">', '<a href="../" class="brand" data-nav="overview">', 1)
    return doc


def _js(s: str) -> str:
    import json
    return json.dumps(s, ensure_ascii=False)


def write_sitemap(today: str) -> None:
    rows = [(BASE_URL, "1.0")] + [(f"{BASE_URL}{slug}/", "0.8") for slug, _t, _d in PAGES.values()]
    if os.path.isfile(os.path.join(SITE_DIR, "slop-audit", "index.html")):
        rows.append((f"{BASE_URL}slop-audit/", "0.8"))
    body = "\n".join(
        f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{today}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>{pr}</priority>\n  </url>"
        for loc, pr in rows
    )
    with open(os.path.join(SITE_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "\n</urlset>\n")


def main() -> None:
    with open(INDEX, "r", encoding="utf-8") as f:
        src = f.read()
    if "<body>" not in src:
        raise RuntimeError("index.html <body> etiketi beklenen biçimde değil")
    for sec, (slug, title, desc) in PAGES.items():
        out_dir = os.path.join(SITE_DIR, slug)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(build_page(src, sec, slug, title, desc))
    write_sitemap(date.today().isoformat())
    print(f"[OK] {len(PAGES)} bölüm sayfası + sitemap.xml üretildi")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        print(f"[HATA] build_pages: {e}", file=sys.stderr)
        sys.exit(1)
