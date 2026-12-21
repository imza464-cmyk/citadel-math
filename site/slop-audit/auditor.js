// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
// Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License.
// Citadel Anti-AI-Slop v2.1 — Browser-Side 32-Rule Deterministic Auditor (zero external dependencies)
(function () {
  "use strict";

  const EN_TIER1 = new Set([
    "delve","delves","delving","tapestry","testament","beacon","underscore","underscores","underscoring",
    "spearhead","spearheading","bolster","bolstering","garner","garnered","foster","fostering",
    "embark","embarking","realm","nuanced","multifaceted","ever-evolving","intricate","pivotal",
    "paramount","meticulous","meticulously","cornerstone","testimony","resonate","resonates","bustling",
    "interplay","showcase","showcasing","illuminating","underpinning"
  ]);

  const EN_SAAS = new Set([
    "seamless","seamlessly","unleash","supercharge","elevate","revolutionize","revolutionizing",
    "revolutionary","game-changer","game-changing","cutting-edge","next-gen","world-class",
    "enterprise-grade","empower","empowering","streamline","streamlining","synergy","holistic",
    "transformative","effortless","effortlessly","frictionless","skyrocket","turbocharge",
    "reimagine","redefining","unparalleled","bespoke","groundbreaking","trailblazing"
  ]);

  const TR_LLM = [
    /\bhızla\s+gelişen\b/gi, /\bönemli\s+bir\s+rol\s+oyna/gi, /\bderinlemesine\b/gi,
    /\bsonuç\s+olarak\b/gi, /\bsorunsuz\s+bir\s+şekilde\b/gi, /\bdevrim\s+niteliğinde\b/gi,
    /\boyun\s+değiştirici\b/gi, /\bvazgeçilmez\s+bir\b/gi, /\byeni\s+bir\s+boyut\b/gi,
    /\bkapsamlı\s+bir\s+şekilde\b/gi, /\bgünümüz\s+dünyasında\b/gi, /\bbenzersiz\s+bir\s+deneyim\b/gi,
    /\bgüçlü\s+ve\s+esnek\b/gi, /\bdijital\s+dönüşüm\b/gi
  ];

  const FORTRESS_RE = /\b(?:kalkan[ıiu]?|zırh[ıiu]?|mühürlü|sıfır[\s-]taviz|güvenlik\s+duvarı|guardrail|guardrails|firewall|fortress|unbreakable|bulletproof|armor)\b/gi;
  const SHALLOW_ING_RE = /,\s+(?:ensuring|highlighting|showcasing|fostering|underscoring|emphasizing|reflecting|demonstrating|paving\s+the\s+way|making\s+it\s+ideal\s+for|contributing\s+to\s+a\s+broader)\b/gi;
  const EMOJI_RE = /[🚀✨⚡🛡️🔥💡🎯🌟✅💎🧠🔮🎉📈🏆🙌]/g;

  const PRESETS = {
    clean: {
      html: `<!DOCTYPE html>\n<html lang="en" data-theme="light">\n<head><title>libfft 2.1 Reference</title></head>\n<body>\n  <main>\n    <h1>libfft 2.1 — Fixed-Point Radix-2 Transform</h1>\n    <p>libfft executes in-place Q15 Fourier transforms in C99 with zero heap allocation. It targets Cortex-M4 and x86_64 Linux hosts.</p>\n    <h2>Measured Latency</h2>\n    <p>At 168 MHz on an STM32F407, a 1024-point transform finishes in 0.41 ms with 128 bytes of stack. On x86_64 AVX2 it completes in 4.2 microseconds.</p>\n    <h2>Known Limitations</h2>\n    <p>Only power-of-two sizes from 16 to 4096 are built in. Prime lengths require external Bluestein padding.</p>\n  </main>\n</body>\n</html>`,
      css: `body { font-family: Inter, system-ui, sans-serif; background: #fafaf8; color: #16181d; line-height: 1.65; }\nmain { max-width: 780px; margin: 0 auto; padding: 32px 20px; }`
    },
    slop: {
      html: `<!DOCTYPE html>\n<html lang="en" data-theme="dark">\n<head><title>NextGen AI</title><script type="application/ld+json">{"@type":"FAQPage"}</script></head>\n<body>\n  <div class="eyebrow"><span class="live-dot animate-pulse"></span>v2.0 Live</div>\n  <h1>The Future of <span class="bg-clip-text text-transparent from-indigo-500 to-purple-500">Seamless</span> Workflows</h1>\n  <div class="browser-demo-preview rounded-3xl backdrop-blur-lg">\n    <p>NextGen AI is not just a tool — it's a revolutionary, cutting-edge, world-class firewall and guardrail that lets you delve into an intricate tapestry of multifaceted realms, fostering synergy and showcasing seamless, effortless, and transformative results.</p>\n    <p>It is fast, secure, and scalable, ensuring effortless onboarding, highlighting key metrics, and underscoring our pivotal testament to excellence.</p>\n  </div>\n  <div class="telemetry-grid">99.99% uptime · 10x faster · 10,000+ developers</div>\n  <div>01 · PRIMARY USE CASE · 02 · ENTERPRISE · 03 · SCALE</div>\n  <div class="card"><div class="card"><div class="card"><div class="card">Nested</div></div></div></div>\n  <h2>🚀 Features</h2><h3>✨ Why Us</h3>\n  <ul>\n    <li><strong>Speed:</strong> Blazing fast.</li>\n    <li><strong>Power:</strong> Supercharged engine.</li>\n    <li><strong>Scale:</strong> Enterprise-grade.</li>\n    <li><strong>Trust:</strong> Bulletproof armor.</li>\n    <li><strong>Magic:</strong> Effortless setup.</li>\n    <li><strong>Focus:</strong> Seamless flow.</li>\n  </ul>\n  <p>"Best tool ever!" — Sarah Chen, Acme Corp ★★★★★ ★★★★★</p>\n  <p>Most Popular — Book a Demo — As an AI, let's dive in!</p>\n</body>\n</html>`,
      css: `.hero { background-image: radial-gradient(rgba(255,255,255,0.12) 1px, transparent 1px); backdrop-filter: blur(16px); border-radius: 24px; }`
    },
    tr_llm: {
      html: `<article>\n  <h1>Hızla Gelişen Yapay Zekâ Ekosistemi</h1>\n  <p>Günümüz dünyasında yapay zekâ araçları yazılım geliştirmede önemli bir rol oynamaktadır. Bu platform yalnızca bir yardımcı değil, aynı zamanda devrim niteliğinde ve benzersiz bir deneyim sunan güçlü ve esnek bir çözümdür.</p>\n  <p>Kullanıcılar karmaşık süreçleri derinlemesine analiz edebilir ve sorunsuz bir şekilde üretime geçebilir. Sonuç olarak dijital dönüşüm yolculuğunda vazgeçilmez bir adım atılır.</p>\n</article>`,
      css: ``
    }
  };

  function parseHtml(htmlRaw) {
    const doc = new DOMParser().parseFromString(htmlRaw, "text/html");
    const inlineStyles = Array.from(doc.querySelectorAll("style")).map(s => s.textContent || "").join("\n");
    const hasFaqSchema = Array.from(doc.querySelectorAll("script")).some(s => /["']FAQPage["']/.test(s.textContent || ""));
    const allClassAttrs = [];
    let badgePillCount = 0;
    let iconTileCount = 0;
    let nestedCardHits = 0;

    function walk(el, cardDepth) {
      if (!el || el.nodeType !== 1) return;
      const tag = el.tagName.toLowerCase();
      if (tag === "script" || tag === "style" || tag === "noscript" || tag === "template") return;
      const cls = el.getAttribute("class") || "";
      let nextDepth = cardDepth;
      if (cls) {
        allClassAttrs.push(cls);
        const toks = cls.split(/\s+/).filter(Boolean);
        const clsL = cls.toLowerCase();
        const isNavCtrl = /(nav-pill|nav-item|nav-link|tab-pill)/.test(clsL);
        if (!isNavCtrl && (/(badge|pill|chip|eyebrow|kicker)/.test(clsL) || (toks.includes("rounded-full") && toks.some(t => /^(text-xs|text-\[10|text-\[11|uppercase)/.test(t))))) {
          badgePillCount++;
        }
        if (toks.some(t => /^rounded-(lg|xl|2xl|full)$/.test(t)) && toks.some(t => /^(w|h|size)-(10|12)$/.test(t)) && toks.some(t => /^bg-(indigo|purple|violet|blue|cyan|emerald|primary\/)/.test(t))) {
          iconTileCount++;
        }
        const isCard = toks.some(t => ["card","panel-card","bento-card","feature-card","audience-card"].includes(t)) || (toks.some(t => t === "rounded-2xl" || t === "rounded-3xl") && toks.includes("border"));
        if (isCard) {
          if (cardDepth >= 1) nestedCardHits++;
          nextDepth = cardDepth + 1;
        }
      }
      for (const ch of el.children) walk(ch, nextDepth);
    }
    walk(doc.body || doc.documentElement, 0);

    const headings = Array.from(doc.querySelectorAll("h1,h2,h3")).map(h => [h.tagName.toLowerCase(), (h.textContent || "").trim()]).filter(x => x[1]);
    const h1Els = Array.from(doc.querySelectorAll("h1"));
    const h1Texts = h1Els.map(h => (h.textContent || "").trim()).filter(Boolean);
    const h1StyledWord = h1Els.some(h => !!h.querySelector("em, i, [class*='accent'], [class*='gradient'], [class*='highlight'], [class*='bg-clip-text'], [class*='text-transparent']"));
    const listItems = Array.from(doc.querySelectorAll("li")).map(li => {
      const firstEl = li.firstElementChild;
      const startsStrong = !!firstEl && (firstEl.tagName === "STRONG" || firstEl.tagName === "B") && !(li.childNodes[0] && li.childNodes[0].nodeType === 3 && li.childNodes[0].textContent.trim());
      return [startsStrong, (li.textContent || "").trim()];
    }).filter(x => x[1]);

    const clone = (doc.body || doc.documentElement).cloneNode(true);
    clone.querySelectorAll("script,style,noscript,template,svg").forEach(n => n.remove());
    const visibleText = (clone.textContent || "").replace(/\s+/g, " ").trim();
    const htmlEl = doc.documentElement;
    return {
      htmlTheme: (htmlEl && htmlEl.getAttribute("data-theme") || "").toLowerCase(),
      htmlClass: (htmlEl && htmlEl.getAttribute("class") || ""),
      inlineStyles, hasFaqSchema, allClassAttrs, badgePillCount, iconTileCount, nestedCardHits,
      headings, h1Texts, h1StyledWord, listItems, visibleText
    };
  }

  function analyze(htmlRaw, cssRaw) {
    const parsed = parseHtml(htmlRaw);
    const combinedCss = (cssRaw || "") + "\n" + parsed.inlineStyles;
    const text = parsed.visibleText;
    const words = (text.match(/[A-Za-zÇĞİÖŞÜçğıöşü]+(?:-[A-Za-zÇĞİÖŞÜçğıöşü]+)?/g) || []).map(w => w.toLowerCase());
    const wordCount = Math.max(1, words.length);
    const findings = [];
    const dims = { visual: 0, layout: 0, lexicon: 0, rhetoric: 0, padding: 0 };

    function add(rule_id, dim, points, evidence, fix_hint) {
      findings.push({ rule_id, dim, points, evidence: String(evidence).slice(0, 120), fix_hint });
      dims[dim] += points;
    }

    const htmlAndCss = htmlRaw + "\n" + combinedCss;

    // 1. Indigo/Violet gradient
    const mGrad = htmlAndCss.match(/from-(?:indigo|purple|violet)-[4567]00[^\n"']*(?:to|via)-(?:purple|violet|pink|fuchsia|cyan|blue)-[4567]00|linear-gradient\([^)]*(?:#6366f1|#8b5cf6|#a855f7|#7c3aed|rgb\(\s*99\s*,\s*102\s*,\s*241)/i);
    if (mGrad) add("VIS_INDIGO_VIOLET_GRADIENT", "visual", 10, mGrad[0], "Indigo/mor Tailwind AI gradyanını kaldır; düz mühendislik paleti kullan.");

    // 2. Gradient / styled word H1
    if (parsed.h1StyledWord) {
      add("VIS_GRADIENT_HEADLINE", "visual", 9, "H1 içinde gradyan/vurgulu/italik kelime: " + (parsed.h1Texts[0] || ""), "H1 başlığında tek kelimeyi gradyana/italiğe boyama.");
    } else if (/bg-clip-text[^\n"']*text-transparent|class="[^"]*(?:accent-word|gradient-text)/i.test(htmlAndCss)) {
      add("VIS_GRADIENT_HEADLINE", "visual", 9, "bg-clip-text / gradient-text başlık klişesi", "Gradyan metin efektini kaldır.");
    }

    // 3. Glowing status dot
    const mDot = htmlRaw.match(/class="[^"]*(?:live-dot|status-dot|pulse-dot|animate-pulse|animate-ping)[^"]*"/i);
    if (mDot) add("VIS_GLOWING_STATUS_DOT", "visual", 9, mDot[0], "Yanıp sönen sahte 'canlı' nokta/rozet efektlerini kaldır.");

    // 4. Dot-grid / glow blob
    const mGrid = htmlAndCss.match(/--grid-dot|radial-gradient\([^;]{0,100}1px\s*,\s*transparent|blur-3xl[^\n"']*opacity-(?:10|20|30)|bg-grid-/i);
    if (mGrid) add("VIS_DOT_GRID_OR_GLOW_BLOB", "visual", 9, mGrid[0], "Noktalı ızgara arka planı veya blur-3xl neon bulutlarını kaldır.");

    // 5. Glassmorphism + big radius (same element or same non-nav CSS block)
    const sameElGlass = parsed.allClassAttrs.some(c => /\bbackdrop-blur(?:-(?:sm|md|lg|xl|2xl))?\b/.test(c) && /\brounded-(?:xl|2xl|3xl)\b/.test(c));
    let sameBlockGlass = false;
    if (!sameElGlass) {
      const reBlock = /([^{};]{0,120})\{([^{}]{10,700})\}/gi;
      let mb;
      while ((mb = reBlock.exec(combinedCss)) !== null) {
        if (/\b(?:nav|header|topbar|navbar|modal-backdrop)\b/i.test(mb[1])) continue;
        if (/backdrop-filter\s*:\s*blur/i.test(mb[2]) && /border-radius\s*:\s*(?:1[6-9]|2\d|3\d)px/i.test(mb[2])) { sameBlockGlass = true; break; }
      }
    }
    if (sameElGlass || sameBlockGlass) add("VIS_GLASSMORPHISM_MAX_RADIUS", "visual", 8, "Aynı öğe/blokta backdrop-blur + yüksek border-radius", "Cam efektini ve 20px+ köşe yuvarlatmayı sadeleştir.");

    // 6. Colored left-border cards (excludes blockquote/admonition)
    const twLeft = parsed.allClassAttrs.filter(c => /\bborder-l-[48]\b/.test(c) && /\bborder-(?:indigo|purple|violet|blue|cyan|emerald|amber|pink|rose|teal|sky|fuchsia)-\d{2,3}\b/.test(c)).length;
    let cssLeft = 0;
    const reLeft = /([^{};]{1,120})\{([^{}]{5,500})\}/gi;
    let ml;
    while ((ml = reLeft.exec(combinedCss)) !== null) {
      if (/blockquote|admonition|alert|note|tip|warning|caution|diff|code|pre|toc|sidebar|nav/i.test(ml[1])) continue;
      if (/\b(?:card|feature|callout|bento|highlight|metric|stat|panel)\b/i.test(ml[1]) && /border-left\s*:\s*[3-6]px\s+solid/i.test(ml[2])) cssLeft++;
    }
    if (twLeft >= 3 || cssLeft >= 3) add("VIS_COLORED_LEFT_BORDER_CARD", "visual", 6, Math.max(twLeft, cssLeft) + " adet kalın renkli sol-kenarlıklı kart", "Her karta renkli sol şerit koyma.");

    // 7. Rounded icon tiles
    if (parsed.iconTileCount >= 3) add("VIS_ROUNDED_ICON_TILES", "visual", 8, parsed.iconTileCount + " adet renkli yuvarlak/kare ikon kutusu", "Kart tepelerindeki dekoratif ikon kutularını kaldır.");

    // 8. Badge/pill spam
    if (parsed.badgePillCount >= 10) add("VIS_BADGE_PILL_SPAM", "visual", 7, parsed.badgePillCount + " adet rozet/hap öğesi", "Rozet ve etiket kalabalığını azalt.");

    // 9. Fake terminal hero
    const mTerm = htmlAndCss.match(/browser-[a-z0-9_-]+-preview|\/\/\s*zero-eval|#ff5f56[^;]{0,80}#ffbd2e|bg-red-500[^\n]{0,120}bg-yellow-500[^\n]{0,120}bg-green-500/i);
    if (mTerm) add("VIS_FAKE_TERMINAL_HERO", "visual", 8, mTerm[0], "Hero içine sahte macOS/terminal penceresi koyma.");

    // 10. Dark SaaS default
    if (parsed.htmlTheme === "dark" || /\bdark\b/.test(parsed.htmlClass)) {
      add("VIS_DARK_SAAS_DEFAULT", "visual", 5, 'Varsayılan koyu tema (<html data-theme="dark"> veya class="dark")', "Teknik sitelerde varsayılan aydınlık/kağıt tema seç.");
    }

    // 11. Generic AI font stack
    if (dims.visual >= 14 && /Space\s+Grotesk|Plus\s+Jakarta\s+Sans/i.test(htmlAndCss)) {
      add("VIS_GENERIC_AI_FONT_STACK", "visual", 4, "Diğer görsel klişelerle birlikte Space Grotesk / Plus Jakarta Sans", "Tipografiyi görsel klişeler olmadan sakin kur.");
    }

    // 12. Numbered bento markers
    if (/01\s*[·.\-:/].{0,90}02\s*[·.\-:/].{0,90}03\s*[·.\-:/]/.test(text) || /class="[^"]*(?:audience-num|bento-num|step-number)[^"]*"/i.test(htmlRaw)) {
      add("LAY_NUMBERED_BENTO_MARKERS", "layout", 8, "01 / 02 / 03 numaralı bento şablonu", "Numaralı bento kutuları yerine net tablo veya liste kullan.");
    }

    // 13. KPI brag strip
    if (/telemetry-grid|kpi-strip|stat-card|metrics-bar/i.test(htmlRaw) || (text.match(/\b(?:99\.9\d?%\s*uptime|10x\s+faster|100x\s+faster|\d{2,},?\d*\+\s+(?:users|developers|teams|customers))\b/gi) || []).length >= 2) {
      add("LAY_KPI_BRAG_STRIP", "layout", 8, "Abartılı KPI / istatistik övünme şeridi", "Büyük rakamlı övünme şeridini kaldır; gerçek ölçüm tablosu koy.");
    }

    // 14. Cards inside cards
    if (parsed.nestedCardHits >= 3) add("LAY_CARDS_INSIDE_CARDS", "layout", 7, parsed.nestedCardHits + " adet iç içe kart yığılması", "Kart içinde kart katmanlarını düzleştir.");

    // 15. Fake testimonials
    const mTest = text.match(/\b(?:Sarah\s+Chen|Alex\s+Rivera|Marcus\s+Vance|Emily\s+Zhang|Jane\s+Doe|Acme\s+Corp|TechCorp|InnovateCo)\b|(?:★{5}.*★{5})/i);
    if (mTest) add("LAY_TESTIMONIAL_CLICHE", "layout", 9, mTest[0], "Jenerik sahte referans isimlerini ve 5 yıldız kalıplarını kaldır.");

    // 16. Cookie-cutter pricing
    if (/\bMost\s+Popular\b/i.test(text) && /\b(?:Book\s+a\s+Demo|Contact\s+Sales|Custom\s+Pricing|Start\s+Free\s+Trial)\b/i.test(text)) {
      add("LAY_PRICING_MOST_POPULAR", "layout", 6, "'Most Popular' + 'Book a Demo' klişe fiyatlandırma", "Klişe 3 sütunlu SaaS fiyat kutusunu sadeleştir.");
    }

    // 17. EN Tier-1 excess words
    const t1 = words.filter(w => EN_TIER1.has(w));
    const t1Rate = (t1.length * 1000) / wordCount;
    if (t1.length >= 3 && t1Rate >= 3.0) {
      add("LEX_EN_TIER1_EXCESS", "lexicon", 10, t1.length + " Kobak/Liang aşırı LLM kelimesi (" + [...new Set(t1)].slice(0, 6).join(", ") + ")", "delve/tapestry/realm/pivotal gibi LLM sözcüklerini sade teknik fiillerle değiştir.");
    }

    // 18. EN SaaS buzzwords
    const sb = words.filter(w => EN_SAAS.has(w));
    const sbRate = (sb.length * 1000) / wordCount;
    if (sb.length >= 3 && sbRate >= 3.5) {
      add("LEX_EN_SAAS_BUZZWORDS", "lexicon", 9, sb.length + " SaaS pazarlama klişesi (" + [...new Set(sb)].slice(0, 6).join(", ") + ")", "seamless/unleash/supercharge yerine ölçülebilir teknik veri yaz.");
    }

    // 19. TR excess LLM phrases
    const trHits = [];
    for (const rx of TR_LLM) {
      const ms = text.match(rx);
      if (ms) trHits.push(...ms);
    }
    if (trHits.length >= 3) {
      add("LEX_TR_LLM_EXCESS", "lexicon", 9, trHits.length + " Türkçe LLM kalıbı (" + [...new Set(trHits.map(x => x.toLowerCase()))].slice(0, 5).join(", ") + ")", "'hızla gelişen', 'önemli bir rol oynar', 'sonuç olarak' kalıplarını çıkar.");
    }

    // 20. Fortress hype
    const fh = text.match(FORTRESS_RE) || [];
    if (fh.length >= 3) add("LEX_FORTRESS_HYPE", "lexicon", 8, fh.length + " askeri/kale abartısı (" + [...new Set(fh.map(x => x.toLowerCase()))].slice(0, 5).join(", ") + ")", "kalkan/zırh/guardrail/firewall abartısı yerine ne doğruladığını yaz.");

    // 21. Cliché H1
    const h1All = parsed.h1Texts.join(" ");
    if (/(?:LLM\s+Hallucination|Yapay\s+Zek[âa]\s+Halüsinasyon|The\s+Future\s+of\s+|Unlock\s+the\s+Power\s+of|Supercharge\s+Your|Next-?Gen\s+AI)/i.test(h1All)) {
      add("LEX_CLICHE_AI_HEADLINE", "lexicon", 8, "Klişe AI H1: " + h1All.slice(0, 70), "H1'de doğrudan ürünün teknik işlevini yaz.");
    }

    // 22. Not just X, it's Y
    const nj = text.match(/\b(?:not\s+just\s+[^.!?\n]{2,55},?\s*(?:it(?:'s|\s+is)|but)|isn't\s+just\s+[^.!?\n]{2,55}—|yalnızca\s+[^.!?\n]{2,45}\s+değil,?\s*(?:aynı\s+zamanda)?)/gi) || [];
    if (nj.length >= 1) add("RHE_NOT_JUST_X_BUT_Y", "rhetoric", 7, nj[0], "'Not just X, it's Y' / 'yalnızca X değil' kalıbını doğrudan cümleye çevir.");

    // 23. Shallow -ing tails
    const sh = text.match(SHALLOW_ING_RE) || [];
    if (sh.length >= 2) add("RHE_SHALLOW_ING_TAILS", "rhetoric", 6, sh.length + " yüzeysel '-ing' eki (" + sh.slice(0, 3).join("; ") + ")", "', ensuring...' / ', highlighting...' cümle sonu eklerini kes.");

    // 24. Bold lead colon bullets
    const boldColon = parsed.listItems.filter(([st, t]) => st && /^[^:]{2,40}:/.test(t));
    if (boldColon.length >= 6 && boldColon.length / Math.max(1, parsed.listItems.length) >= 0.45) {
      add("RHE_BOLD_LEAD_COLON_BULLETS", "rhetoric", 7, boldColon.length + "/" + parsed.listItems.length + " liste maddesi 'Kalın Başlık: ...' kalıbında", "Kalın başlık+iki nokta madde fabrikasını doğal paragraf veya tabloya çevir.");
    }

    // 25. Emoji headings
    const emH = parsed.headings.filter(([, h]) => { EMOJI_RE.lastIndex = 0; return EMOJI_RE.test(h); });
    if (emH.length >= 2) add("RHE_EMOJI_HEADING_SPAM", "rhetoric", 6, emH.length + " başlıkta dekoratif emoji (" + emH.slice(0, 2).map(x => x[1]).join(" | ") + ")", "Başlıklardan dekoratif emojileri çıkar.");

    // 26. Em-dash overuse
    const emCount = (text.match(/—/g) || []).length;
    const emRate = (emCount * 1000) / wordCount;
    if (emCount >= 6 && emRate >= 9.0) add("RHE_EM_DASH_OVERUSE", "rhetoric", 5, emCount + " adet em-dash (—) · " + emRate.toFixed(1) + "/1k kelime", "Aşırı em-dash (—) yerine kısa cümle, virgül veya parantez kullan.");

    // 27. Forced triads
    const mTri = text.match(/\b(?:fast|faster|quick|simple|smart|clean|modern|reliable|secure|scalable|powerful|seamless|effortless|intuitive|instant|accurate),\s+(?:fast|faster|quick|simple|smart|clean|modern|reliable|secure|scalable|powerful|seamless|effortless|intuitive|instant|accurate),?\s+and\s+(?:fast|faster|quick|simple|smart|clean|modern|reliable|secure|scalable|powerful|seamless|effortless|intuitive|instant|accurate)\b/i);
    if (mTri) add("RHE_FORCED_TRIADS", "rhetoric", 6, mTri[0], "'Fast, secure, and scalable' üçlüsü yerine tek ölçülebilir özellik yaz.");

    // 28. Sentence burstiness CV
    const sents = text.split(/[.!?]+\s+/).map(s => (s.match(/\b\w+\b/g) || []).length).filter(n => n >= 6 && n <= 55);
    let burstCv = null;
    if (sents.length >= 14) {
      const mean = sents.reduce((a, b) => a + b, 0) / sents.length;
      const std = Math.sqrt(sents.reduce((a, b) => a + (b - mean) * (b - mean), 0) / sents.length);
      burstCv = Number((std / Math.max(mean, 1e-6)).toFixed(3));
      if (burstCv < 0.28 && mean >= 14.0) {
        add("RHE_LOW_SENTENCE_BURSTINESS", "rhetoric", 6, "Tekdüze cümle ritmi (CV=" + burstCv.toFixed(2) + " < 0.28, n=" + sents.length + ")", "Kısa keskin cümlelerle uzun açıklamaları dengele.");
      }
    }

    // 29. SEO FAQ stuffing
    const hasFaqHeading = parsed.headings.some(([, h]) => /Sıkça\s+Sorulan\s+Sorular|Frequently\s+Asked\s+Questions|\bFAQ\b/i.test(h));
    if (parsed.hasFaqSchema || hasFaqHeading) add("PAD_SEO_FAQ_STUFFING", "padding", 9, "FAQPage şeması veya SSS/FAQ bölüm başlığı", "SEO SSS dolgusu yerine gerçek dokümantasyon/sınırlar bölümü koy.");

    // 30. Loud startup callouts
    const mLoud = text.match(/AIR-GAPPED\s*\/\s*KURUMSAL|YASAL\s+SORUMLULUK\s+REDDİ\s+BEYANI|Trusted\s+by\s+\d[\d,+]*\s+(?:teams|companies|developers)/i);
    if (mLoud) add("PAD_LOUD_STARTUP_CALLOUTS", "padding", 8, mLoud[0], "Abartılı kurumsal/uyarı kutularını sakin dipnota çevir.");

    // 31. Chatbot residue
    const mBot = text.match(/\bAs\s+an\s+AI\b|\bCertainly!\s+Here\s+is\b|\bLet(?:'s|\s+us)\s+dive\s+in\b|\bHere(?:'s|\s+is)\s+a\s+breakdown\b|\bI\s+hope\s+this\s+helps\b/i);
    if (mBot) add("PAD_CHATBOT_RESIDUE", "padding", 12, mBot[0], "Metinde kalmış yapay zekâ sohbet kalıntısını temizle.");

    // 32. Humility counter-signal
    const hasLimits = /(?:Known\s+Limit|Non-?Goals|Caveats|Bilinen\s+Sınır|Kapsam\s+Sınır|Limitations)/i.test(text);
    const rawTotal = findings.reduce((a, f) => a + f.points, 0);
    const score = (hasLimits && dims.visual === 0 && dims.layout === 0 && rawTotal > 0) ? Math.max(0, rawTotal - 4) : Math.min(100, rawTotal);
    const verdict = score <= 15 ? "CLEAN" : (score <= 39 ? "MIXED" : "AI_SLOP");
    return { score, verdict, dims, findings, wordCount, burstCv, emCount, hasLimits };
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function renderResult(res) {
    const out = document.getElementById("auditOutput");
    if (!out) return;
    const tagCls = res.verdict === "CLEAN" ? "ok" : (res.verdict === "MIXED" ? "warn" : "err");
    const dimRows = [
      ["Visual / CSS", res.dims.visual],
      ["Layout / DOM", res.dims.layout],
      ["Lexicon (EN+TR)", res.dims.lexicon],
      ["Rhetoric & Rhythm", res.dims.rhetoric],
      ["Padding / Residue", res.dims.padding]
    ].map(([label, pts]) => {
      const pct = Math.min(100, pts * 2.5);
      return `<div class="sa-dim-row"><span>${esc(label)}</span><div class="sa-bar"><div class="sa-fill" style="width:${pct}%"></div></div><span class="mono">${pts}</span></div>`;
    }).join("");

    const listHtml = res.findings.length === 0
      ? `<p class="sa-pass">0 AI-slop parmak izi tespit edildi. Temiz teknik sunum.</p>`
      : `<div class="table-wrap"><table class="data-table"><thead><tr><th>Puan</th><th>Kural</th><th>Boyut</th><th>Kanıt &amp; Düzeltme</th></tr></thead><tbody>` +
        res.findings.map(f =>
          `<tr><td class="mono">-${f.points}</td><td class="mono">${esc(f.rule_id)}</td><td>${esc(f.dim)}</td><td><div class="mono" style="font-size:0.77rem;">${esc(f.evidence)}</div><div style="font-size:0.8rem;color:var(--text-dim);margin-top:2px;">${esc(f.fix_hint)}</div></td></tr>`
        ).join("") +
        `</tbody></table></div>`;

    out.innerHTML = `
      <div class="sa-summary">
        <div>
          <span class="sa-score mono">${res.score}<span style="font-size:1rem;color:var(--text-dim);">/100</span></span>
          <span class="tag ${tagCls}" style="margin-left:10px;">${res.verdict}</span>
        </div>
        <div class="mono" style="font-size:0.78rem;color:var(--text-dim);">
          Bulgu: ${res.findings.length} · Kelime: ${res.wordCount} · Burstiness CV: ${res.burstCv === null ? "n/a" : res.burstCv} · Em-dash: ${res.emCount}
        </div>
      </div>
      <div class="sa-dims">${dimRows}</div>
      ${listHtml}
    `;
  }

  async function loadSelfReport() {
    const box = document.getElementById("selfAuditBox");
    if (!box) return;
    try {
      const resp = await fetch("../data/slop_report.json", { cache: "no-cache" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const rep = await resp.json();
      const rows = (rep.pages || []).map(p =>
        `<tr><td class="mono">${esc(p.path)}</td><td class="mono">${p.score}/100</td><td><span class="tag ${p.score <= 15 ? "ok" : "warn"}">${esc(p.verdict)}</span></td><td class="mono">${p.word_count}</td><td class="mono">${p.burstiness_cv === null ? "—" : p.burstiness_cv}</td><td class="mono">${(p.rules && p.rules.length) ? esc(p.rules.join(", ")) : "0"}</td></tr>`
      ).join("");
      box.innerHTML = `
        <p class="mono" style="font-size:0.78rem;color:var(--text-dim);margin:0 0 10px;">
          ${esc(rep.tool)} · ${rep.pages_audited} sayfa denetlendi · Maksimum: ${rep.max_score}/100 · Ortalama: ${rep.mean_score} · CI Kapısı (&le;${rep.max_score_gate}): ${rep.passed ? "PASS" : "FAIL"} · UTC: ${esc(rep.generated_utc)}
        </p>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th>Sayfa</th><th>Skor</th><th>Karar</th><th>Kelime</th><th>Burstiness CV</th><th>Kural</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>
      `;
    } catch (e) {
      box.innerHTML = `<p class="mono" style="font-size:0.8rem;color:var(--text-dim);">Rapor dosyası (../data/slop_report.json) yüklenemedi: ${esc(e.message)}</p>`;
    }
  }

  function wireUI() {
    const htmlIn = document.getElementById("htmlInput");
    const cssIn = document.getElementById("cssInput");
    const runBtn = document.getElementById("runAuditBtn");
    const clearBtn = document.getElementById("clearAuditBtn");
    const fileIn = document.getElementById("fileUpload");
    const themeBtn = document.getElementById("themeToggle");

    function runNow() {
      const h = (htmlIn && htmlIn.value) || "";
      const c = (cssIn && cssIn.value) || "";
      if (!h.trim() && !c.trim()) return;
      renderResult(analyze(h, c));
    }

    if (runBtn) runBtn.addEventListener("click", runNow);
    if (clearBtn) clearBtn.addEventListener("click", () => {
      if (htmlIn) htmlIn.value = "";
      if (cssIn) cssIn.value = "";
      const out = document.getElementById("auditOutput");
      if (out) out.innerHTML = "";
    });

    document.querySelectorAll("[data-preset]").forEach(btn => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-preset");
        const p = PRESETS[key];
        if (!p) return;
        if (htmlIn) htmlIn.value = p.html;
        if (cssIn) cssIn.value = p.css;
        runNow();
      });
    });

    if (fileIn) {
      fileIn.addEventListener("change", async () => {
        const files = Array.from(fileIn.files || []);
        for (const f of files) {
          const txt = await f.text();
          if (f.name.toLowerCase().endsWith(".css")) {
            if (cssIn) cssIn.value = txt;
          } else {
            if (htmlIn) htmlIn.value = txt;
          }
        }
        runNow();
      });
    }

    document.querySelectorAll("[data-copy]").forEach(btn => {
      btn.addEventListener("click", () => {
        const val = btn.getAttribute("data-copy") || "";
        if (navigator.clipboard) navigator.clipboard.writeText(val).catch(() => {});
        const old = btn.textContent;
        btn.textContent = "Kopyalandı";
        setTimeout(() => { btn.textContent = old; }, 1200);
      });
    });

    if (themeBtn) {
      const saved = localStorage.getItem("citadel_theme") || "light";
      document.documentElement.setAttribute("data-theme", saved);
      themeBtn.textContent = saved === "dark" ? "☾" : "☀";
      themeBtn.addEventListener("click", () => {
        const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("citadel_theme", next);
        themeBtn.textContent = next === "dark" ? "☾" : "☀";
      });
    }

    if (htmlIn && !htmlIn.value.trim()) {
      htmlIn.value = PRESETS.clean.html;
      if (cssIn) cssIn.value = PRESETS.clean.css;
      runNow();
    }
    loadSelfReport();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireUI);
  } else {
    wireUI();
  }
})();
