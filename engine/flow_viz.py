# Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
# Matematik Çekirdeği — Profesyonel 3D Havacılık / CFD Post-Processor (XFLR5 + OpenVSP + SimScale + ParaView Standardı)

"""
Saf Rust (TRT-LBM + XFOIL Panel+BL + QPROP BEMT + 3D VLM + 15-Mod Lifting-Line + 72-Adım Görev)
verilerini donanım hızlandırmalı, WDDM/DWM-güvenli, sıfır dış bağımlılıklı 3D mühendislik stüdyosuna dönüştürür.

Endüstri Standardı Görsel Bileşenler:
  1. XFLR5 / flow5: Kanat üzerinde yüzen gerçek 3D Taşıma Perdesi c_l(z) + yük çubukları
  2. OpenVSP / SimScale: 3D VLM Panel Tel Kafesi (Mesh Edges), ferah sol sahne ağacı & sağ denetçi, Koyu/Aydınlık CAD tema
  3. ParaView / Tecplot 360: Bilimsel Viridis & Moreland Cool-to-Warm paletleri + ters eksenli -Cp(x/c) grafiği (x_tr işaretli)
  4. ANSYS CFD-Post: Hücum kenarı tırmık (upstream rake) akım çizgileri + kaydırılabilir kesit düzlemi hız vektörleri
  5. Windows WDDM/DWM Zırhı: On-Demand Render (boşta 0% GPU), 0 backdrop-filter, dpr=1, 0-alloc çizim, tam gl.delete* temizliği
"""

import html
import json
from typing import Dict, Any


def render_flow_html(data: Dict[str, Any], live_mode: bool = False) -> str:
    """Profesyonel 3D havacılık CFD post-processor HTML çıktısı üretir (WDDM/DWM güvenli)."""
    safe_json = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    live_js_flag = "true" if live_mode else "false"
    title = html.escape(
        f"Citadel-Math 3D Aero Studio — {data.get('airfoil_code', 'NACA')} | AoA {data.get('aoa_deg', 0)}° | U={data.get('velocity_ms', 0)} m/s"
    )

    return f"""<!DOCTYPE html>
<html lang="tr" data-theme="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  :root {{
    --bg: #0c1220; --panel: #11192b; --panel2: #0a101d; --border: #233250;
    --text: #e6eefc; --muted: #8ea4cc; --accent: #38bdf8; --ok: #34d399; --warn: #fbbf24;
  }}
  [data-theme="light"] {{
    --bg: #dce3ee; --panel: #f4f7fb; --panel2: #e7edf6; --border: #bcc8dc;
    --text: #0f172a; --muted: #475569; --accent: #0284c7; --ok: #059669; --warn: #d97706;
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; height: 100%; overflow: hidden; background: var(--bg); color: var(--text);
    font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    font-size: 12px;
  }}
  #glCanvas {{ position: fixed; inset: 0; width: 100vw; height: 100vh; display: block; cursor: grab; }}
  #glCanvas:active {{ cursor: grabbing; }}

  /* SimScale / ParaView Üst Araç Şeridi (40px) */
  .topbar {{
    position: fixed; top: 0; left: 0; right: 0; height: 42px; z-index: 20;
    background: var(--panel); border-bottom: 1px solid var(--border);
    display: flex; align-items: center; justify-content: space-between; padding: 0 12px; gap: 10px;
  }}
  .brand {{ display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 13px; white-space: nowrap; }}
  .badge {{
    font-size: 10px; font-weight: 700; padding: 2px 7px; border-radius: 4px;
    background: rgba(56,189,248,0.16); color: var(--accent); border: 1px solid rgba(56,189,248,0.4);
    font-family: ui-monospace, Consolas, monospace;
  }}
  .badge.ok {{ background: rgba(52,211,153,0.15); color: var(--ok); border-color: rgba(52,211,153,0.4); }}
  .top-meta {{ font-family: ui-monospace, Consolas, monospace; font-size: 11px; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .top-actions {{ display: flex; align-items: center; gap: 5px; flex-shrink: 0; }}

  button {{
    background: var(--panel2); color: var(--text); border: 1px solid var(--border); border-radius: 5px;
    padding: 4px 8px; font-size: 11px; cursor: pointer; user-select: none; white-space: nowrap;
  }}
  button:hover {{ border-color: var(--accent); }}
  button.active {{ background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 600; }}

  /* Sol Sahne Ağacı (SimScale Tree) */
  .sidebar-left {{
    position: fixed; top: 50px; left: 10px; width: 222px; max-height: calc(100vh - 110px);
    overflow-y: auto; z-index: 15; background: var(--panel); border: 1px solid var(--border);
    border-radius: 8px; padding: 10px; display: flex; flex-direction: column; gap: 10px;
  }}
  .sidebar-left.collapsed, .sidebar-right.collapsed {{ display: none; }}
  .sec-title {{
    font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.6px;
    color: var(--muted); margin-bottom: 5px; border-bottom: 1px solid var(--border); padding-bottom: 3px;
  }}
  .tree-item {{
    display: flex; align-items: center; gap: 6px; padding: 3px 4px; border-radius: 4px;
    cursor: pointer; font-size: 11.5px; user-select: none;
  }}
  .tree-item:hover {{ background: var(--panel2); }}
  .tree-item input {{ margin: 0; accent-color: var(--accent); cursor: pointer; }}
  .seg-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; }}
  input[type="range"] {{ width: 100%; accent-color: var(--accent); margin: 3px 0; }}
  .slider-head {{ display: flex; justify-content: space-between; font-size: 11px; color: var(--muted); font-family: ui-monospace, monospace; }}

  /* Sağ Denetçi Paneli (Inspector) */
  .sidebar-right {{
    position: fixed; top: 50px; right: 10px; width: 336px; max-height: calc(100vh - 110px);
    overflow-y: auto; z-index: 15; background: var(--panel); border: 1px solid var(--border);
    border-radius: 8px; padding: 10px;
  }}
  .tabs {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; margin-bottom: 8px; }}
  .tab-btn {{ padding: 4px 1px; font-size: 9.5px; text-align: center; }}
  .tab-pane {{ display: none; }}
  .tab-pane.active {{ display: block; }}

  .form-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 8px; }}
  .fld {{ display: flex; flex-direction: column; gap: 2px; }}
  .fld.full {{ grid-column: 1 / -1; }}
  .fld label {{ font-size: 9.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.3px; }}
  .fld input, .fld select {{
    width: 100%; background: var(--panel2); color: var(--text); border: 1px solid var(--border);
    border-radius: 5px; padding: 4px 6px; font-family: ui-monospace, Consolas, monospace; font-size: 11px;
  }}
  .fld input:focus, .fld select:focus {{ outline: none; border-color: var(--accent); }}
  .btn-solve {{
    width: 100%; padding: 7px 10px; font-size: 11.5px; font-weight: 700;
    background: var(--accent); color: #fff; border: 1px solid var(--accent); border-radius: 6px;
  }}
  .btn-solve:disabled {{ opacity: 0.55; cursor: wait; }}
  .dl-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 4px; margin-top: 6px; }}
  .dl-row a {{
    text-align: center; text-decoration: none; background: var(--panel2); color: var(--accent);
    border: 1px solid var(--border); border-radius: 5px; padding: 4px 4px; font-size: 10px;
    font-family: ui-monospace, monospace;
  }}
  .dl-row a:hover {{ border-color: var(--accent); }}
  .cli-box {{
    margin-top: 6px; background: var(--panel2); border: 1px solid var(--border); border-radius: 5px;
    padding: 6px; font-family: ui-monospace, Consolas, monospace; font-size: 10px; color: var(--muted);
    word-break: break-all; line-height: 1.35;
  }}
  .solve-msg {{ font-size: 10.5px; margin-top: 6px; font-family: ui-monospace, monospace; color: var(--ok); min-height: 14px; }}

  .kv-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }}
  .kv {{ background: var(--panel2); border: 1px solid var(--border); border-radius: 6px; padding: 6px 8px; }}
  .kv-l {{ font-size: 9.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.3px; }}
  .kv-v {{ font-size: 13px; font-weight: 700; font-family: ui-monospace, Consolas, monospace; margin-top: 2px; }}
  .kv-s {{ font-size: 10px; color: var(--muted); margin-top: 1px; font-family: ui-monospace, monospace; }}

  .plot-canvas {{
    width: 100%; height: 175px; display: block; background: var(--panel2);
    border: 1px solid var(--border); border-radius: 6px;
  }}
  .plot-note {{ font-size: 10.5px; color: var(--muted); margin-top: 6px; font-family: ui-monospace, monospace; line-height: 1.4; }}
  .scope-list {{ margin: 0; padding-left: 15px; font-size: 11px; color: var(--muted); line-height: 1.45; }}
  .scope-list b {{ color: var(--text); }}

  /* Alt ParaView / Tecplot Bilimsel Renk Çubuğu (Legend) */
  .legend-bar {{
    position: fixed; bottom: 12px; left: 50%; transform: translateX(-50%); z-index: 15;
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
    padding: 7px 14px; display: flex; flex-direction: column; gap: 4px; min-width: 340px;
  }}
  .legend-top {{ display: flex; justify-content: space-between; align-items: center; font-size: 10.5px; font-weight: 600; }}
  .legend-grad {{ width: 100%; height: 11px; border-radius: 3px; border: 1px solid var(--border); }}
  .legend-ticks {{ display: flex; justify-content: space-between; font-family: ui-monospace, monospace; font-size: 10px; color: var(--muted); }}

  /* Sol Alt Vektör Göstergesi & Sağ Alt 3B Prob */
  .mini-legend {{
    position: fixed; bottom: 12px; left: 10px; z-index: 15;
    background: var(--panel); border: 1px solid var(--border); border-radius: 7px;
    padding: 6px 10px; display: flex; gap: 9px; font-family: ui-monospace, monospace; font-size: 10px; color: var(--muted);
  }}
  .probe-box {{
    position: fixed; bottom: 12px; right: 10px; z-index: 15;
    background: var(--panel); border: 1px solid var(--border); border-radius: 7px;
    padding: 6px 10px; font-family: ui-monospace, Consolas, monospace; font-size: 10.5px; color: var(--muted);
    min-width: 245px; text-align: right;
  }}
  .probe-box b {{ color: var(--text); }}
  .lbl3d-layer {{ position: fixed; inset: 0; pointer-events: none; z-index: 10; overflow: hidden; }}
  .lbl3d {{
    position: absolute; top: 0; left: 0; transform: translate(-50%, -50%);
    font-family: ui-monospace, Consolas, monospace; font-size: 10px; font-weight: 700;
    padding: 1px 5px; border-radius: 4px; background: rgba(10,16,29,0.82);
    border: 1px solid currentColor; white-space: nowrap; display: none;
  }}
  [data-theme="light"] .lbl3d {{ background: rgba(244,247,251,0.88); }}
  .dot {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 4px; vertical-align: middle; }}
  @media (max-width: 1000px) {{
    .sidebar-left {{ width: 185px; }}
    .sidebar-right {{ width: 280px; }}
    .mini-legend, .probe-box {{ display: none; }}
  }}
</style>
</head>
<body>
<canvas id="glCanvas"></canvas>
<div class="lbl3d-layer" id="lbl3dLayer">
  <div class="lbl3d" id="lblL" style="color:#34d399">L</div>
  <div class="lbl3d" id="lblW" style="color:#fbbf24">W</div>
  <div class="lbl3d" id="lblD" style="color:#f87171">D</div>
  <div class="lbl3d" id="lblT" style="color:#38bdf8">T</div>
  <div class="lbl3d" id="lblCG" style="color:#fbbf24">CG</div>
  <div class="lbl3d" id="lblNP" style="color:#c084fc">NP</div>
</div>

<!-- ÜST MÜHENDİSLİK ŞERİDİ -->
<header class="topbar">
  <div class="brand">
    <span>Citadel-Math 3D Aero</span>
    <span class="badge" id="topCode">NACA</span>
    <span class="badge ok">Z⁷ · 0% Boşta GPU</span>
  </div>
  <div class="top-meta" id="topMeta"></div>
  <div class="top-actions">
    <button id="btnToggleLeft" class="active" title="Sahne Ağacı">Ağaç</button>
    <button id="btnToggleRight" class="active" title="Mühendislik Denetçisi">Denetçi</button>
    <button data-cam="iso">3D İzo</button>
    <button data-cam="side">Profil</button>
    <button data-cam="top">Üst</button>
    <button data-cam="front">Ön</button>
    <button id="btnTheme">Aydınlık CAD</button>
    <button id="btnPlay">Akışı Oynat</button>
    <button id="btnPng">PNG</button>
  </div>
</header>

<!-- SOL SAHNE AĞACI (SimScale / OpenVSP) -->
<aside class="sidebar-left" id="panelLeft">
  <div>
    <div class="sec-title">3D Alan Paleti (Bilimsel)</div>
    <div class="seg-row">
      <button data-mode="speed" class="active">Hız |u|</button>
      <button data-mode="cp">Cp</button>
      <button data-mode="vorticity">Girdap</button>
    </div>
  </div>

  <div>
    <div class="sec-title">Sahne Katmanları (3B)</div>
    <label class="tree-item"><input type="checkbox" id="chkWingCp" checked> Kanat Cp Yüzeyi</label>
    <label class="tree-item"><input type="checkbox" id="chkMesh" checked> 3D VLM Panel Ağı</label>
    <label class="tree-item"><input type="checkbox" id="chkCurtain" checked> 3D Taşıma Perdesi c_l(z)</label>
    <label class="tree-item"><input type="checkbox" id="chkVortex" checked> 3D Kanat Ucu Girdap Tüpleri</label>
    <label class="tree-item"><input type="checkbox" id="chkWakeX" checked> 3D Enine Girdap Kesiti (X)</label>
    <label class="tree-item"><input type="checkbox" id="chkQCore" checked> 3D D3Q19 Q-Kriteri Çekirdek</label>
    <label class="tree-item"><input type="checkbox" id="chkPlanXZ"> 3D CFD Yatay Kesit (XZ)</label>
    <label class="tree-item"><input type="checkbox" id="chkAirframe" checked> İHA Gövde &amp; Kuyruk</label>
    <label class="tree-item"><input type="checkbox" id="chkVectors" checked> 3D Kuvvet &amp; CG/NP Okları</label>
    <label class="tree-item"><input type="checkbox" id="chkSlice" checked> 2D/3D Kanat Kesiti (Z)</label>
    <label class="tree-item"><input type="checkbox" id="chkSliceVec"> Kesit Hız Vektörleri</label>
    <label class="tree-item"><input type="checkbox" id="chkStream"> 2D Hücum Tırmık Çizgisi</label>
    <label class="tree-item"><input type="checkbox" id="chkParticles"> Canlı Parçacık (25 FPS)</label>
  </div>

  <div>
    <div class="sec-title">Kesit Düzlemi (Z)</div>
    <div class="slider-head"><span>Açıklık Z</span><span id="sliceVal">-32% (Kanat)</span></div>
    <input type="range" id="rngSlice" min="-100" max="100" value="-32">
    <div class="slider-head"><span>Kesit Opaklığı</span><span id="alphaVal">78%</span></div>
    <input type="range" id="rngAlpha" min="10" max="100" value="78">
  </div>
</aside>

<!-- SAĞ MÜHENDİSLİK DENETÇİSİ (Inspector) -->
<aside class="sidebar-right" id="panelRight">
  <div class="tabs">
    <button class="tab-btn active" data-tab="summary">Özet</button>
    <button class="tab-btn" data-tab="design">Tasarım</button>
    <button class="tab-btn" data-tab="cp">-Cp</button>
    <button class="tab-btn" data-tab="span">c_l(z)</button>
    <button class="tab-btn" data-tab="time">t(dk)</button>
    <button class="tab-btn" data-tab="hw">Donanım</button>
    <button class="tab-btn" data-tab="scope">Kapsam</button>
  </div>

  <div id="tab-summary" class="tab-pane active"><div class="kv-grid" id="kvSummary"></div></div>
  <div id="tab-design" class="tab-pane">
    <div class="form-grid">
      <div class="fld full">
        <label>Hızlı İHA Ön Ayarı (Preset)</label>
        <select id="selPreset">
          <option value="">-- Özel / Mevcut Tasarım --</option>
          <option value="tactical">Standart Taktik İHA (NACA 2412 · 1.8m · 4.5kg)</option>
          <option value="recon">Uzun Menzil Keşif (NACA 4415 · 2.6m · 6.5kg)</option>
          <option value="fast">Yüksek Hız / Akrobasi (NACA 0012 · 1.2m · 2.5kg)</option>
          <option value="glider">Hafif Balsa Planör (NACA 2412 · 2.2m · 1.8kg)</option>
        </select>
      </div>
      <div class="fld"><label>NACA Profili</label><input id="inpAirfoil" type="text" maxlength="8" value="2412"></div>
      <div class="fld"><label>Hücum Açısı AoA [°]</label><input id="inpAoa" type="number" step="0.5" min="-18" max="18"></div>
      <div class="fld"><label>Seyir Hızı U [m/s]</label><input id="inpVel" type="number" step="1" min="4" max="85"></div>
      <div class="fld"><label>Kanat Veteri c [m]</label><input id="inpChord" type="number" step="0.01" min="0.05" max="2.0"></div>
      <div class="fld"><label>Kanat Açıklığı b [m]</label><input id="inpSpan" type="number" step="0.1" min="0.4" max="15.0"></div>
      <div class="fld"><label>İrtifa h [m]</label><input id="inpAlt" type="number" step="50" min="0" max="12000"></div>
      <div class="fld"><label>Kalkış Kütlesi [kg]</label><input id="inpMass" type="number" step="0.2" min="0.2" max="500"></div>
      <div class="fld"><label>Batarya [Wh]</label><input id="inpBat" type="number" step="10" min="15" max="5000"></div>
      <div class="fld"><label>Sivrilme λ</label><input id="inpTaper" type="number" step="0.05" min="0.35" max="1.0"></div>
      <div class="fld"><label>Washout [°]</label><input id="inpWash" type="number" step="0.5" min="-8" max="4"></div>
      <div class="fld"><label>Yük Faktörü [G]</label><input id="inpG" type="number" step="0.2" min="1.5" max="12"></div>
      <div class="fld">
        <label>Kiriş Malzemesi (SSOT)</label>
        <select id="inpMat">
          <option value="mat_toray_t300_epoxy_cfrp">Toray T300 CFRP</option>
          <option value="mat_al_7075_t6">Alüminyum 7075-T6</option>
          <option value="mat_eglass_epoxy_gfrp">E-Glass GFRP</option>
          <option value="mat_pa12_cf15_sls">PA12-CF15 (3D Baskı)</option>
          <option value="mat_balsa_medium">Balsa (Orta)</option>
          <option value="mat_finnish_birch_plywood">Fin Huş Kontrplak</option>
        </select>
      </div>
      <div class="fld full">
        <label class="tree-item" style="padding:2px 0;text-transform:none;"><input type="checkbox" id="inpCfd3d" checked> Tam 3B D3Q19 Hacimsel CFD (~4 sn)</label>
      </div>
    </div>
    <button id="btnSolveLive" class="btn-solve">Rust Çekirdeği ile Yeniden Hesapla</button>
    <div id="liveDownloads" class="dl-row" style="display:none;">
      <a href="/download/stl" download>Kanat .STL</a>
      <a href="/download/vtk3d" download>3B Hacim .VTK</a>
      <a href="/download/json" download>Tam .JSON</a>
    </div>
    <div id="offlineCliWrap" style="display:none;">
      <div class="cli-box" id="cliPreview"></div>
      <button id="btnCopyCli" style="width:100%;margin-top:5px;">CLI Komutunu Kopyala (Canlı Mod: kmath flow --serve)</button>
    </div>
    <div class="solve-msg" id="solveMsg"></div>
  </div>
  <div id="tab-cp" class="tab-pane">
    <canvas id="cpCanvas" class="plot-canvas" width="314" height="175"></canvas>
    <div class="plot-note" id="cpNote"></div>
  </div>
  <div id="tab-span" class="tab-pane">
    <canvas id="spanCanvas" class="plot-canvas" width="314" height="175"></canvas>
    <div class="plot-note" id="spanNote"></div>
  </div>
  <div id="tab-time" class="tab-pane">
    <canvas id="timeCanvas" class="plot-canvas" width="314" height="175"></canvas>
    <input type="range" id="rngTime" min="0" max="10" value="0">
    <div class="plot-note" id="timeProbe"></div>
  </div>
  <div id="tab-hw" class="tab-pane"><div class="kv-grid" id="kvHw"></div></div>
  <div id="tab-scope" class="tab-pane"><ul class="scope-list" id="scopeList"></ul></div>
</aside>

<!-- ALT BİLİMSEL RENK ÇUBUĞU (ParaView / Tecplot) -->
<div class="legend-bar">
  <div class="legend-top">
    <span id="cbLabel">Hız Büyüklüğü |u| [m/s]</span>
    <span id="cbPalette" style="color:var(--muted);font-weight:400;">Viridis (Algısal Doğrusal)</span>
  </div>
  <div class="legend-grad" id="cbGrad"></div>
  <div class="legend-ticks" id="cbTicks"><span>0</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>
</div>

<!-- SOL ALT VEKTÖR ANAHTARI & SAĞ ALT CANLI 3B PROB -->
<div class="mini-legend">
  <span><i class="dot" style="background:#34d399"></i>L</span>
  <span><i class="dot" style="background:#f87171"></i>D</span>
  <span><i class="dot" style="background:#fbbf24"></i>W/CG</span>
  <span><i class="dot" style="background:#38bdf8"></i>T</span>
  <span><i class="dot" style="background:#c084fc"></i>NP</span>
  <span><i class="dot" style="background:#ef4444"></i>+ωx</span>
  <span><i class="dot" style="background:#3b82f6"></i>-ωx</span>
</div>
<div class="probe-box" id="probeBox">Prob: <b>Fareyi kesit üzerinde gezdirin</b></div>

<script>
(() => {{
"use strict";
const D = {safe_json};
const LIVE_MODE = {live_js_flag} || window.location.protocol.startsWith("http");
const U = D.uav || {{}};
const PB = U.panel_bl || {{}}, PR = U.propulsion || {{}}, VLM = U.vlm3d || {{}}, C3 = D.cfd3d || null;
const nx = D.nx, ny = D.ny;
const uxArr = D.ux_ms, uyArr = D.uy_ms, spArr = D.speed_ms, solidArr = D.solid_mask;

// --- Üst Şerit & Denetçi Kartları ---
document.getElementById("topCode").textContent = `${{D.airfoil_code}} · AoA ${{D.aoa_deg.toFixed(1)}}°`;
document.getElementById("topMeta").textContent =
  `U=${{D.velocity_ms.toFixed(1)}} m/s · c=${{D.chord_m}}m · b=${{D.span_m}}m · λ=${{(U.taper_ratio||1).toFixed(2)}} · Re=${{D.reynolds_flight.toExponential(2)}}` +
  (C3 ? ` · 3D D3Q19 (${{C3.nx}}×${{C3.ny}}×${{C3.nz}})` : ` · 3D VLM`);

const fillKv = (id, items) => {{
  document.getElementById(id).innerHTML = items.map(([l,v,s]) =>
    `<div class="kv"><div class="kv-l">${{l}}</div><div class="kv-v">${{v}}</div><div class="kv-s">${{s}}</div></div>`
  ).join("");
}};

const prSt = PR.static_full_throttle || {{}}, prCr = PR.cruise_point || {{}};
const summaryCards = [
  ["XFOIL Panel+BL", `C_L ${{(PB.cl||0).toFixed(3)}}`, `C_D=${{(PB.cd||0).toFixed(5)}} · C_m=${{(PB.cm_quarter||0).toFixed(3)}}`],
  ["Geçiş x_tr / LSB", `${{((PB.x_tr_upper||0)*100).toFixed(0)}}% / ${{((PB.x_tr_lower||0)*100).toFixed(0)}}%`, PB.lsb_detected_upper ? "Üstte LSB tespit" : "Temiz geçiş"],
  ["3D VLM (48 pnl)", `C_L ${{(VLM.cl||0).toFixed(3)}}`, `C_Lα=${{(VLM.cl_alpha_per_rad||0).toFixed(2)}} · C_mα=${{(VLM.cm_alpha_per_rad||0).toFixed(2)}}`],
  ["VLM Statik Marj", `${{(VLM.static_margin_pct||0).toFixed(1)}}%`, `C_lβ=${{(VLM.cl_beta_per_rad||0).toFixed(3)}} · Cnβ=${{(U.cn_beta_per_rad||0).toFixed(3)}}`],
  ["3D Lifting-Line", `L/D ${{(U.ld_3d||0).toFixed(2)}}`, `L=${{(U.lift_3d_n||0).toFixed(1)}}N · D=${{(U.drag_3d_n||0).toFixed(2)}}N · e=${{(U.oswald_e||0).toFixed(2)}}`],
  ["QPROP / BEMT", `TWR ${{(PR.max_static_twr||0).toFixed(2)}}`, `Seyir %${{(PR.cruise_throttle_pct||0).toFixed(0)}} gaz · η=${{((prCr.total_efficiency||0)*100).toFixed(0)}}%`],
  ["Uçuş & Menzil", `${{(U.endurance_min||0).toFixed(0)}} dk`, `${{(U.range_km||0).toFixed(1)}} km · V_s=${{(U.stall_speed_ms||0).toFixed(1)}} m/s`],
  ["SSOT Kiriş (3.8G)", `SF ${{(U.spar_carbon_sf||0).toFixed(1)}}`, `M=${{(U.root_bending_moment_nm||0).toFixed(1)}}Nm · δ=${{(U.spar_tip_deflection_mm||0).toFixed(1)}}mm`],
];
if (C3) {{
  summaryCards.push(
    ["3D D3Q19 CFD", `${{C3.nx}}×${{C3.ny}}×${{C3.nz}}`, `${{(C3.total_voxels/1000).toFixed(0)}}k voksel · Kütle ±${{(C3.mass_conservation_rel_error*100).toFixed(2)}}%`],
    ["3D Q-Kriteri", `${{(C3.q_iso_voxels||[]).length}} çekirdek`, `Re_3D≈${{C3.reynolds_resolved.toFixed(0)}} · _3d.vtk hazır`]
  );
}}
fillKv("kvSummary", summaryCards);

fillKv("kvHw", [
  ["QPROP Tam Gaz", `${{(prSt.thrust_n||0).toFixed(1)}} N`, `${{(prSt.rpm||0).toFixed(0)}} RPM · ${{(prSt.current_a||0).toFixed(1)}} A · Ma=${{(prSt.tip_mach||0).toFixed(2)}}`],
  ["ESC & Pil-C", `ESC ≥ ${{(PR.recommended_esc_a||0).toFixed(0)}} A`, `Pil max ${{(PR.battery_max_cont_a||0).toFixed(0)}} A · ${{(PR.battery_label||"")}}`],
  ["Servo (2×SF)", `A:${{(U.aileron_servo_kg_cm||0).toFixed(2)}} E:${{(U.elevator_servo_kg_cm||0).toFixed(2)}}`, `R:${{(U.rudder_servo_kg_cm||0).toFixed(2)}} kg·cm @ 1.4×U`],
  ["Modal & Notch", `f1=${{(U.spar_first_mode_hz||0).toFixed(1)}} Hz`, `1P=${{(U.motor_1p_hz||0).toFixed(0)}}Hz · BPF=${{(U.prop_bpf_hz||0).toFixed(0)}}Hz`],
  ["3D Atalet", `Ixx=${{(U.inertia_ixx_kgm2||0).toFixed(2)}}`, `Iyy=${{(U.inertia_iyy_kgm2||0).toFixed(2)}} · Izz=${{(U.inertia_izz_kgm2||0).toFixed(2)}} kg·m²`],
  ["VTOL (4×13 inç)", `${{(U.vtol_hover_power_w||0).toFixed(0)}} W`, `DL=${{(U.vtol_disk_loading_pa||0).toFixed(0)}} Pa · ROC=${{(U.rate_of_climb_ms||0).toFixed(1)}} m/s`],
  ["RF Fresnel 10km", `Marj ${{(U.rf_fade_margin_db||0).toFixed(1)}} dB`, `F1 %60=${{(U.fresnel_clearance_60pct_m||0).toFixed(1)}}m · ${{(U.rf_rx_power_10km_dbm||0).toFixed(0)}} dBm`],
  ["SSOT Malzeme", `${{(U.spar_mass_g||0).toFixed(0)}} g`, `${{(U.spar_material_id||"").replace("mat_","")}} · Ø${{(U.spar_od_mm||0).toFixed(0)}}mm`],
]);

document.getElementById("scopeList").innerHTML = [
  `<b>Gerçek 3B Biot-Savart Girdap Akışı:</b> 48-panel 3D VLM'den RK2 ile üretilen 14 helisel kanat ucu girdap + downwash tüpü ve Trefftz X-kesiti.`,
  C3
    ? `<b>Gerçek 3B Hacimsel CFD (D3Q19 TRT-LBM):</b> ${{C3.nx}}×${{C3.ny}}×${{C3.nz}} (${{C3.total_voxels}} voksel, ${{C3.solid_voxels}} katı İHA vokseli), Hunt Q-Kriteri (${{(C3.q_iso_voxels||[]).length}} girdap çekirdeği), kütle sapması ${{(C3.mass_conservation_rel_error*100).toFixed(2)}}% ve tam 3B ParaView _3d.vtk.`
    : `<b>3B Voksel CFD:</b> Devre dışı (--no-cfd3d). Tam 3B D3Q19 hacim için --cfd3d ile çalıştırın.`,
  `<b>XFOIL-Sınıfı Panel+BL:</b> ${{PB.n_panels||72}} panel Hess-Smith + Thwaites/Michel/Head + Squire-Young viskoz C_D=${{(PB.cd||0).toFixed(5)}}.`,
  `<b>QPROP / BEMT İtki:</b> ${{PR.prop_label||""}} @ ${{PR.motor_kv||0}}Kv tork dengesi (${{PR.propulsion_status||""}}).`,
  `<b>2D Kesit TRT-LBM:</b> ${{nx}}×${{ny}} yüksek çözünürlüklü airfoil kesiti, kütle sapması ${{(D.mass_conservation_rel_error*100).toFixed(2)}}% · ${{U.lsb_regime_warning||""}}`,
].map(t => `<li>${{t}}</li>`).join("");

// --- 1. TERS EKSENLİ XFOIL -Cp(x/c) GRAFİĞİ (Havacılık Standardı: -Cp yukarıda!) ---
function drawCpPlot() {{
  const c = document.getElementById("cpCanvas"), g = c.getContext("2d");
  const pts = PB.cp_surface || [];
  g.clearRect(0, 0, c.width, c.height);
  if (pts.length < 4) return;
  const pad = {{ l: 34, r: 12, t: 16, b: 22 }}, w = c.width - pad.l - pad.r, h = c.height - pad.t - pad.b;
  let cpMin = -2.2, cpMax = 1.1;
  pts.forEach(([, cp]) => {{ if (cp < cpMin) cpMin = Math.max(-4.5, cp - 0.2); if (cp > cpMax) cpMax = Math.min(1.3, cp + 0.1); }});
  const sx = x => pad.l + Math.max(0, Math.min(1, x)) * w;
  // Ters Y ekseni: -Cp yukarıda (küçük Cp = yüksek emme = üstte)
  const sy = cp => pad.t + ((cp - cpMin) / (cpMax - cpMin)) * h;

  g.strokeStyle = "#334155"; g.lineWidth = 1; g.strokeRect(pad.l, pad.t, w, h);
  // Cp = 0 ekseni
  g.strokeStyle = "rgba(148,163,184,0.35)"; g.beginPath(); g.moveTo(pad.l, sy(0)); g.lineTo(pad.l+w, sy(0)); g.stroke();
  g.fillStyle = "#8ea4cc"; g.font = "10px monospace";
  g.fillText(cpMin.toFixed(1), 2, pad.t + 10);
  g.fillText("0.0", 6, sy(0) + 3);
  g.fillText(cpMax.toFixed(1), 4, pad.t + h);
  g.fillText("x/c: 0 (LE)", pad.l, c.height - 6);
  g.fillText("1.0 (TE)", pad.l + w - 46, c.height - 6);

  const half = Math.floor(pts.length / 2);
  // Alt yüzey (TE -> LE): turuncu
  g.strokeStyle = "#f97316"; g.lineWidth = 1.6; g.beginPath();
  for (let i = 0; i < half; i++) {{ if (i===0) g.moveTo(sx(pts[i][0]), sy(pts[i][1])); else g.lineTo(sx(pts[i][0]), sy(pts[i][1])); }}
  g.stroke();
  // Üst yüzey (LE -> TE): parlak camgöbeği (emme zirvesi!)
  g.strokeStyle = "#38bdf8"; g.lineWidth = 2.0; g.beginPath();
  for (let i = half; i < pts.length; i++) {{ if (i===half) g.moveTo(sx(pts[i][0]), sy(pts[i][1])); else g.lineTo(sx(pts[i][0]), sy(pts[i][1])); }}
  g.stroke();

  // Üst yüzey geçiş noktası x_tr
  const xtr = sx(PB.x_tr_upper || 0.25);
  g.strokeStyle = "#34d399"; g.setLineDash([3,3]); g.beginPath(); g.moveTo(xtr, pad.t); g.lineTo(xtr, pad.t+h); g.stroke(); g.setLineDash([]);
  g.fillStyle = "#38bdf8"; g.fillText("Üst (-Cp)", pad.l + 4, pad.t + 11);
  g.fillStyle = "#f97316"; g.fillText("Alt", pad.l + 68, pad.t + 11);
  g.fillStyle = "#34d399"; g.fillText(`x_tr=${{((PB.x_tr_upper||0)*100).toFixed(0)}}%`, Math.min(pad.l+w-58, xtr+3), pad.t + 22);
  document.getElementById("cpNote").textContent =
    `Ters eksenli (-Cp yukarıda) basınç dağılımı · C_L=${{(PB.cl||0).toFixed(3)}} · C_D=${{(PB.cd||0).toFixed(5)}} · C_m,c/4=${{(PB.cm_quarter||0).toFixed(4)}}`;
}}
drawCpPlot();

// --- 2. AÇIKLIK YÜKÜ c_l(z) + ELİPTİK REFERANS + M(z) ---
function drawSpanPlot() {{
  const c = document.getElementById("spanCanvas"), g = c.getContext("2d");
  const S = U.spanwise_stations || [];
  g.clearRect(0, 0, c.width, c.height);
  if (S.length < 2) return;
  const pad = {{ l: 34, r: 36, t: 16, b: 22 }}, w = c.width - pad.l - pad.r, h = c.height - pad.t - pad.b;
  let maxCl = 0.2, maxM = 1.0;
  S.forEach(s => {{ if (s.cl_local > maxCl) maxCl = s.cl_local; if (s.bending_nm > maxM) maxM = s.bending_nm; }});
  const sx = y => pad.l + y * w;
  const syCl = v => pad.t + h - (Math.max(0, v) / (maxCl * 1.15)) * h;
  const syM = v => pad.t + h - (Math.max(0, v) / (maxM * 1.15)) * h;

  g.strokeStyle = "#334155"; g.strokeRect(pad.l, pad.t, w, h);
  g.fillStyle = "#8ea4cc"; g.font = "10px monospace";
  g.fillText("c_l", 4, 14); g.fillText("M[Nm]", c.width - 34, 14);
  g.fillText("Kök 0%", pad.l, c.height - 6); g.fillText("Uç 100%", pad.l + w - 40, c.height - 6);

  // Eliptik ideal referans eğrisi (kesikli)
  g.strokeStyle = "rgba(148,163,184,0.45)"; g.setLineDash([4,3]); g.beginPath();
  S.forEach((s, i) => {{
    const ell = S[0].cl_local * Math.sqrt(Math.max(0, 1 - s.y_norm * s.y_norm));
    if (i===0) g.moveTo(sx(s.y_norm), syCl(ell)); else g.lineTo(sx(s.y_norm), syCl(ell));
  }}); g.stroke(); g.setLineDash([]);

  g.strokeStyle = "#38bdf8"; g.lineWidth = 2; g.beginPath();
  S.forEach((s, i) => {{ if (i===0) g.moveTo(sx(s.y_norm), syCl(s.cl_local)); else g.lineTo(sx(s.y_norm), syCl(s.cl_local)); }}); g.stroke();
  g.strokeStyle = "#f97316"; g.lineWidth = 1.7; g.beginPath();
  S.forEach((s, i) => {{ if (i===0) g.moveTo(sx(s.y_norm), syM(s.bending_nm)); else g.lineTo(sx(s.y_norm), syM(s.bending_nm)); }}); g.stroke();

  g.fillStyle = "#38bdf8"; g.fillText("c_l(y)", pad.l + 4, pad.t + 11);
  g.fillStyle = "#f97316"; g.fillText("M(y)", pad.l + 48, pad.t + 11);
  g.fillStyle = "#94a3b8"; g.fillText("Eliptik", pad.l + 84, pad.t + 11);
  document.getElementById("spanNote").textContent =
    `${{U.tip_stall_status||""}} · M_kök=${{(U.root_bending_moment_nm||0).toFixed(1)}} Nm (3.8G) · e=${{(U.oswald_e||0).toFixed(2)}}`;
}}
drawSpanPlot();

// --- 3. ZAMANA BAĞLI UÇUŞ GÖREVİ ---
const M = U.mission_timeline || [];
const rngTime = document.getElementById("rngTime");
rngTime.max = Math.max(0, M.length - 1);
function drawMissionTime(selIdx) {{
  const c = document.getElementById("timeCanvas"), g = c.getContext("2d");
  g.clearRect(0, 0, c.width, c.height);
  if (M.length < 2) return;
  const pad = {{ l: 30, r: 10, t: 16, b: 20 }}, w = c.width - pad.l - pad.r, h = c.height - pad.t - pad.b;
  const tMax = M[M.length - 1].t_min || 1;
  let maxI = 10, maxT = 60;
  M.forEach(p => {{ if (p.current_a > maxI) maxI = p.current_a; if (p.motor_temp_c > maxT) maxT = p.motor_temp_c; }});
  const sx = t => pad.l + (t / tMax) * w;
  const syPct = v => pad.t + h - (Math.max(0, Math.min(100, v)) / 100) * h;
  const syV = v => pad.t + h - ((Math.max(18, Math.min(26, v)) - 18) / 8) * h;
  const syI = v => pad.t + h - (v / (maxI * 1.15)) * h;
  const syT = v => pad.t + h - (v / (maxT * 1.15)) * h;

  g.strokeStyle = "#334155"; g.strokeRect(pad.l, pad.t, w, h);
  g.fillStyle = "#8ea4cc"; g.font = "10px monospace";
  g.fillText("0 dk", pad.l, c.height - 5); g.fillText(`${{tMax.toFixed(0)}} dk`, pad.l + w - 34, c.height - 5);
  const drawL = (fn, col) => {{
    g.strokeStyle = col; g.lineWidth = 1.7; g.beginPath();
    M.forEach((p, i) => {{ if (i===0) g.moveTo(sx(p.t_min), fn(p)); else g.lineTo(sx(p.t_min), fn(p)); }}); g.stroke();
  }};
  drawL(p => syPct(p.soc_pct), "#34d399");
  drawL(p => syV(p.voltage_v), "#38bdf8");
  drawL(p => syI(p.current_a), "#fbbf24");
  drawL(p => syT(p.motor_temp_c), "#f87171");

  const pt = M[Math.min(M.length - 1, Math.max(0, selIdx))];
  const px = sx(pt.t_min);
  g.strokeStyle = "#e2e8f0"; g.setLineDash([3,3]); g.beginPath(); g.moveTo(px, pad.t); g.lineTo(px, pad.t+h); g.stroke(); g.setLineDash([]);
  g.fillStyle = "#34d399"; g.fillText("SoC", pad.l+4, pad.t+11);
  g.fillStyle = "#38bdf8"; g.fillText("V", pad.l+30, pad.t+11);
  g.fillStyle = "#fbbf24"; g.fillText("I[A]", pad.l+44, pad.t+11);
  g.fillStyle = "#f87171"; g.fillText("T_m", pad.l+74, pad.t+11);
  document.getElementById("timeProbe").textContent =
    `t=${{pt.t_min.toFixed(1)}}dk [${{pt.phase}}] · h=${{pt.altitude_m.toFixed(0)}}m · SoC=${{pt.soc_pct.toFixed(0)}}% · V=${{pt.voltage_v.toFixed(1)}}V · I=${{pt.current_a.toFixed(1)}}A · T=${{pt.motor_temp_c.toFixed(0)}}°C · ${{pt.distance_km.toFixed(1)}}km`;
}}
const midIdx = Math.floor(M.length / 2);
rngTime.value = midIdx;
drawMissionTime(midIdx);
rngTime.addEventListener("input", e => drawMissionTime(Number(e.target.value)));

document.querySelectorAll(".tab-btn").forEach(btn => btn.addEventListener("click", () => {{
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
  document.querySelectorAll(".tab-pane").forEach(p => p.classList.remove("active"));
  btn.classList.add("active");
  document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
}}));

// --- WebGL2 Başlatma (WDDM/DWM Güvenli — 0 backdrop-filter, dpr=1, On-Demand) ---
const canvas = document.getElementById("glCanvas");
const gl = canvas.getContext("webgl2", {{ antialias: true, preserveDrawingBuffer: false, powerPreference: "default" }});
if (!gl) {{
  document.body.innerHTML = "<div style='padding:32px;color:#f87171;font-family:monospace;'>WebGL2 desteklenmiyor.</div>";
  return;
}}

const gpuBuffers = [], gpuVaos = [], gpuPrograms = [], gpuTextures = [];
const trackBuf = b => (gpuBuffers.push(b), b);
const trackVao = v => (gpuVaos.push(v), v);
const trackTex = t => (gpuTextures.push(t), t);

function compileShader(type, src) {{
  const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {{ const e = gl.getShaderInfoLog(s); gl.deleteShader(s); throw new Error(e); }}
  return s;
}}
function createProgram(vs, fs) {{
  const sv = compileShader(gl.VERTEX_SHADER, vs), sf = compileShader(gl.FRAGMENT_SHADER, fs);
  const p = gl.createProgram(); gl.attachShader(p, sv); gl.attachShader(p, sf); gl.linkProgram(p);
  gl.detachShader(p, sv); gl.detachShader(p, sf); gl.deleteShader(sv); gl.deleteShader(sf);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {{ const e = gl.getProgramInfoLog(p); gl.deleteProgram(p); throw new Error(e); }}
  gpuPrograms.push(p); return p;
}}

const progMesh = createProgram(`#version 300 es
  layout(location=0) in vec3 aPos;
  layout(location=1) in vec3 aNorm;
  layout(location=2) in vec3 aCol;
  uniform mat4 uMVP;
  out vec3 vNorm; out vec3 vCol; out vec3 vPos;
  void main() {{ vNorm = aNorm; vCol = aCol; vPos = aPos; gl_Position = uMVP * vec4(aPos, 1.0); }}
`, `#version 300 es
  precision highp float;
  in vec3 vNorm; in vec3 vCol; in vec3 vPos;
  uniform vec3 uCamPos; uniform float uUseCp; uniform float uAlpha;
  out vec4 fragColor;
  void main() {{
    vec3 N = normalize(vNorm);
    vec3 L1 = normalize(vec3(0.55, 1.0, 0.65));
    vec3 L2 = normalize(vec3(-0.7, -0.3, -0.6));
    vec3 V = normalize(uCamPos - vPos);
    vec3 H = normalize(L1 + V);
    float diff = max(dot(N, L1), 0.0) * 0.72 + max(dot(N, L2), 0.0) * 0.28;
    float spec = pow(max(dot(N, H), 0.0), 48.0) * 0.32;
    vec3 baseCol = mix(vec3(0.78, 0.82, 0.88), vCol, uUseCp);
    fragColor = vec4(baseCol * (0.32 + diff) + vec3(spec), uAlpha);
  }}
`);
const locMesh = {{
  uMVP: gl.getUniformLocation(progMesh, "uMVP"),
  uCamPos: gl.getUniformLocation(progMesh, "uCamPos"),
  uUseCp: gl.getUniformLocation(progMesh, "uUseCp"),
  uAlpha: gl.getUniformLocation(progMesh, "uAlpha"),
}};

const progLine = createProgram(`#version 300 es
  layout(location=0) in vec3 aPos;
  layout(location=1) in vec4 aCol;
  uniform mat4 uMVP; uniform float uPointSize; uniform float uZShift;
  out vec4 vCol;
  void main() {{ vCol = aCol; gl_PointSize = uPointSize; gl_Position = uMVP * vec4(aPos.x, aPos.y, aPos.z + uZShift, 1.0); }}
`, `#version 300 es
  precision highp float;
  in vec4 vCol; uniform float uIsPoint;
  out vec4 fragColor;
  void main() {{
    if (uIsPoint > 0.5) {{ vec2 d = gl_PointCoord - vec2(0.5); if (dot(d, d) > 0.25) discard; }}
    fragColor = vCol;
  }}
`);
const locLine = {{
  uMVP: gl.getUniformLocation(progLine, "uMVP"),
  uPointSize: gl.getUniformLocation(progLine, "uPointSize"),
  uIsPoint: gl.getUniformLocation(progLine, "uIsPoint"),
  uZShift: gl.getUniformLocation(progLine, "uZShift"),
}};

const progSlice = createProgram(`#version 300 es
  layout(location=0) in vec3 aPos;
  layout(location=1) in vec2 aUv;
  uniform mat4 uMVP;
  out vec2 vUv;
  void main() {{ vUv = aUv; gl_Position = uMVP * vec4(aPos, 1.0); }}
`, `#version 300 es
  precision highp float;
  in vec2 vUv; uniform sampler2D uTex; uniform float uAlpha;
  out vec4 fragColor;
  void main() {{ vec4 t = texture(uTex, vUv); fragColor = vec4(t.rgb, t.a * uAlpha); }}
`);
const locSlice = {{
  uMVP: gl.getUniformLocation(progSlice, "uMVP"),
  uTex: gl.getUniformLocation(progSlice, "uTex"),
  uAlpha: gl.getUniformLocation(progSlice, "uAlpha"),
}};

// --- Zero-Alloc Matris Tamponları ---
const mProj = new Float32Array(16), mView = new Float32Array(16), mMVP = new Float32Array(16), eyeVec = new Float32Array(3);
function writePersp(out, fovRad, aspect, near, far) {{
  const f = 1.0 / Math.tan(fovRad * 0.5), nf = 1.0 / (near - far);
  out.fill(0); out[0] = f / aspect; out[5] = f; out[10] = (far + near) * nf; out[11] = -1.0; out[14] = (2.0 * far * near) * nf;
}}
function writeLookAt(out, ex, ey, ez, tx, ty, tz) {{
  let zx = ex - tx, zy = ey - ty, zz = ez - tz;
  let zl = Math.hypot(zx, zy, zz) || 1.0; zx /= zl; zy /= zl; zz /= zl;
  let xx = zz, xz = -zx; let xl = Math.hypot(xx, xz) || 1.0; xx /= xl; xz /= xl;
  const yx = zy * xz, yy = zz * xx - zx * xz, yz = -zy * xx;
  out[0]=xx; out[1]=yx; out[2]=zx; out[3]=0;
  out[4]=0;  out[5]=yy; out[6]=zy; out[7]=0;
  out[8]=xz; out[9]=yz; out[10]=zz; out[11]=0;
  out[12]=-(xx*ex + xz*ez); out[13]=-(yx*ex + yy*ey + yz*ez); out[14]=-(zx*ex + zy*ey + zz*ez); out[15]=1;
}}
function writeMul(out, a, b) {{
  for (let c = 0; c < 4; c++) {{
    const c4 = c * 4, b0 = b[c4], b1 = b[c4+1], b2 = b[c4+2], b3 = b[c4+3];
    out[c4]   = a[0]*b0 + a[4]*b1 + a[8]*b2  + a[12]*b3;
    out[c4+1] = a[1]*b0 + a[5]*b1 + a[9]*b2  + a[13]*b3;
    out[c4+2] = a[2]*b0 + a[6]*b1 + a[10]*b2 + a[14]*b3;
    out[c4+3] = a[3]*b0 + a[7]*b1 + a[11]*b2 + a[15]*b3;
  }}
}}

// --- BİLİMSEL RENK PALETLERİ (ParaView / Tecplot: Viridis & Kenneth Moreland Cool-to-Warm) ---
const VIRIDIS = [
  [0.267, 0.005, 0.329], [0.230, 0.322, 0.546], [0.128, 0.567, 0.551],
  [0.369, 0.789, 0.383], [0.993, 0.906, 0.144]
];
const COOLWARM = [
  [0.230, 0.299, 0.754], [0.483, 0.622, 0.975], [0.865, 0.865, 0.865],
  [0.958, 0.598, 0.478], [0.706, 0.016, 0.150]
];
function clamp01(t) {{ return t < 0 ? 0 : (t > 1 ? 1 : t); }}
function writeRampTo(dst, off, t, ramp) {{
  t = clamp01(t) * 4.0;
  const i = t >= 4.0 ? 3 : (t | 0), f = t - i;
  const a = ramp[i], b = ramp[i + 1];
  dst[off]   = a[0] + (b[0] - a[0]) * f;
  dst[off+1] = a[1] + (b[1] - a[1]) * f;
  dst[off+2] = a[2] + (b[2] - a[2]) * f;
}}
function rampRGB(t, ramp) {{
  const out = [0, 0, 0]; writeRampTo(out, 0, t, ramp); return out;
}}

// --- Dünya Koordinat Dönüşümü ---
const domW = nx * D.dx_m, domH = ny * D.dx_m, scale3D = 2.6 / domW;
const worldW = domW * scale3D, worldH = domH * scale3D;
const chord3D = D.chord_m * scale3D;
const wingSpan3D = Math.min(2.35, Math.max(1.0, D.span_m * scale3D * 0.64));
const invNx1 = 1.0 / (nx - 1), invNy1 = 1.0 / (ny - 1);
const gridToWorld = (gx, gy, z) => [(gx * invNx1 - 0.42) * worldW, (gy * invNy1 - 0.50) * worldH, z];
const pivotW = gridToWorld((nx - 1) * 0.28, (ny - 1) * 0.50, 0);
const spanScale3D = wingSpan3D / Math.max(0.01, D.span_m);
const physToWorld = (xm, ymSpan, zmUp) => [
  pivotW[0] + (xm - 0.25 * D.chord_m) * scale3D,
  pivotW[1] + zmUp * scale3D,
  ymSpan * spanScale3D
];

function sampleField(arr, gx, gy) {{
  const x0 = gx < 0 ? 0 : (gx > nx - 2 ? nx - 2 : gx | 0);
  const y0 = gy < 0 ? 0 : (gy > ny - 2 ? ny - 2 : gy | 0);
  const fx = gx - x0, fy = gy - y0, i00 = y0 * nx + x0;
  return (1-fx)*(1-fy)*arr[i00] + fx*(1-fy)*arr[i00+1] + (1-fx)*fy*arr[i00+nx] + fx*fy*arr[i00+nx+1];
}}
function sampleNearestFluidCp(gx, gy) {{
  const cx = Math.round(gx), cy = Math.round(gy);
  for (let rad = 1; rad <= 4; rad++) {{
    let sum = 0, cnt = 0;
    for (let dy = -rad; dy <= rad; dy++) for (let dx = -rad; dx <= rad; dx++) {{
      const x = cx + dx, y = cy + dy;
      if (x >= 0 && y >= 0 && x < nx && y < ny && !solidArr[y*nx+x]) {{ sum += D.cp[y*nx+x]; cnt++; }}
    }}
    if (cnt > 0) return sum / cnt;
  }}
  return 0;
}}

function pushTri(pos, norm, col, a, b, c, rgb) {{
  const ux = b[0]-a[0], uy = b[1]-a[1], uz = b[2]-a[2];
  const vx = c[0]-a[0], vy = c[1]-a[1], vz = c[2]-a[2];
  let nxv = uy*vz - uz*vy, nyv = uz*vx - ux*vz, nzv = ux*vy - uy*vx;
  const l = Math.hypot(nxv, nyv, nzv) || 1; nxv /= l; nyv /= l; nzv /= l;
  for (const p of [a, b, c]) {{ pos.push(p[0],p[1],p[2]); norm.push(nxv,nyv,nzv); col.push(rgb[0],rgb[1],rgb[2]); }}
}}
function pushQuad(pos, norm, col, a, b, c, d, rgb) {{ pushTri(pos,norm,col,a,b,c,rgb); pushTri(pos,norm,col,a,c,d,rgb); }}
function pushBox(pos, norm, col, cx, cy, cz, sx, sy, sz, rgb) {{
  const x0=cx-sx/2, x1=cx+sx/2, y0=cy-sy/2, y1=cy+sy/2, z0=cz-sz/2, z1=cz+sz/2;
  pushQuad(pos,norm,col,[x0,y1,z0],[x1,y1,z0],[x1,y1,z1],[x0,y1,z1],rgb);
  pushQuad(pos,norm,col,[x0,y0,z1],[x1,y0,z1],[x1,y0,z0],[x0,y0,z0],rgb);
  pushQuad(pos,norm,col,[x0,y0,z1],[x0,y1,z1],[x1,y1,z1],[x1,y0,z1],rgb);
  pushQuad(pos,norm,col,[x1,y0,z0],[x1,y1,z0],[x0,y1,z0],[x0,y0,z0],rgb);
  pushQuad(pos,norm,col,[x1,y0,z1],[x1,y1,z1],[x1,y1,z0],[x1,y0,z0],rgb);
  pushQuad(pos,norm,col,[x0,y0,z0],[x0,y1,z0],[x0,y1,z1],[x0,y0,z1],rgb);
}}
function makeMeshVao(pos, norm, col) {{
  const vao = trackVao(gl.createVertexArray()); gl.bindVertexArray(vao);
  const bindBuf = (loc, arr, sz) => {{
    const b = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(arr), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, sz, gl.FLOAT, false, 0, 0);
  }};
  bindBuf(0, pos, 3); bindBuf(1, norm, 3); bindBuf(2, col, 3);
  gl.bindVertexArray(null);
  return {{ vao, count: pos.length / 3 }};
}}
function makeLineVao(pos, col) {{
  const vao = trackVao(gl.createVertexArray()); gl.bindVertexArray(vao);
  const b1 = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, b1);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pos), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
  const b2 = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, b2);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(col), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);
  return {{ vao, count: pos.length / 3 }};
}}

// --- 1. ANA KANAT (XFOIL 72-Panel Cp Haritalı + Smooth Normaller + 3D VLM Tel Kafesi) ---
function buildWingAndMesh() {{
  const pts = D.airfoil_contour_cells, m = pts.length;
  const taper = Math.max(0.35, Math.min(1.0, U.taper_ratio || 1.0));
  const washRad = ((U.washout_deg || 0) * Math.PI) / 180.0;
  const sweepRad = ((VLM.sweep_deg || 0) * Math.PI) / 180.0;
  const dihRad = ((VLM.dihedral_deg || 0) * Math.PI) / 180.0;
  const rootScale = 2.0 / (1.0 + taper);
  const nRings = 16, halfSpan = wingSpan3D * 0.5;
  const pos = [], norm = [], col = [];
  const wPos = [], wCol = [];

  const stations = U.spanwise_stations || [];
  let maxCl = 0.01; stations.forEach(s => {{ if (s.cl_local > maxCl) maxCl = s.cl_local; }});
  const spanLoadFactor = absZ => {{
    if (stations.length < 2) return 1.0;
    const idx = Math.min(stations.length - 1, Math.round(absZ * (stations.length - 1)));
    return Math.max(0.20, Math.min(1.0, stations[idx].cl_local / maxCl));
  }};

  // Gerçek XFOIL Panel+BL yüzey Cp dağılımını 3D kanat konturuna eşle (yüksek kontrastlı emme zirvesi + durma çizgisi!)
  const cpSurf = PB.cp_surface || [];
  const halfCp = Math.floor(cpSurf.length / 2);
  let xMinC = Infinity, xMaxC = -Infinity;
  pts.forEach(([x]) => {{ if (x < xMinC) xMinC = x; if (x > xMaxC) xMaxC = x; }});
  const xSpanC = (xMaxC - xMinC) || 1;
  const halfM = Math.floor(m / 2);

  const sampleXfoilCp = (idx) => {{
    if (cpSurf.length < 10) return sampleNearestFluidCp(pts[idx][0], pts[idx][1]);
    const xFrac = (pts[idx][0] - xMinC) / xSpanC;
    const isUpper = idx <= halfM;
    const start = isUpper ? halfCp : 0;
    const end = isUpper ? cpSurf.length - 1 : halfCp - 1;
    let bestCp = 0, bestD = 99;
    for (let k = start; k <= end; k++) {{
      const d = Math.abs(cpSurf[k][0] - xFrac);
      if (d < bestD) {{ bestD = d; bestCp = cpSurf[k][1]; }}
    }}
    return bestCp;
  }};
  const cpBase = pts.map((_, i) => sampleXfoilCp(i));
  const px = pivotW[0], py = pivotW[1];

  // Kontur boyunca yumuşak vertex normalleri
  const contourNorms = pts.map((_, i) => {{
    const pPrev = pts[(i - 1 + m) % m], pNext = pts[(i + 1) % m];
    const dx = pNext[0] - pPrev[0], dy = pNext[1] - pPrev[1], l = Math.hypot(dx, dy) || 1;
    return [-dy / l, dx / l];
  }});

  const makeRing = zFrac => {{
    const absZ = Math.abs(zFrac);
    const cScale = rootScale * (1.0 - (1.0 - taper) * absZ);
    const tw = washRad * absZ, ct = Math.cos(tw), st = Math.sin(tw);
    const z = zFrac * halfSpan;
    const xSweep = absZ * halfSpan * Math.tan(sweepRad);
    const yDih = absZ * halfSpan * Math.tan(dihRad);
    const loadF = spanLoadFactor(absZ);
    const ringPts = [], ringCols = [], ringNorms = [];
    for (let i = 0; i < m; i++) {{
      const w0 = gridToWorld(pts[i][0], pts[i][1], 0);
      const dx = (w0[0] - px) * cScale, dy = (w0[1] - py) * cScale;
      ringPts.push([px + xSweep + (dx*ct + dy*st), py + yDih + (-dx*st + dy*ct), z]);
      const [nx0, ny0] = contourNorms[i];
      ringNorms.push([nx0*ct + ny0*st, -nx0*st + ny0*ct, 0]);
      // -2.0 .. +1.0 yüksek kontrastlı Moreland Cool-to-Warm Cp haritası
      const cpEff = cpBase[i] * loadF;
      ringCols.push(rampRGB((cpEff + 2.0) / 3.0, COOLWARM));
    }}
    return {{ pts: ringPts, cols: ringCols, norms: ringNorms }};
  }};

  const rings = [];
  for (let r = 0; r <= nRings; r++) rings.push(makeRing(-1.0 + (2.0 * r) / nRings));

  for (let r = 0; r < nRings; r++) {{
    const a = rings[r], b = rings[r + 1];
    for (let i = 0; i < m; i++) {{
      const j = (i + 1) % m;
      const pushV = (p, n, c) => {{ pos.push(p[0],p[1],p[2]); norm.push(n[0],n[1],n[2]); col.push(c[0],c[1],c[2]); }};
      pushV(a.pts[i], a.norms[i], a.cols[i]);
      pushV(a.pts[j], a.norms[j], a.cols[j]);
      pushV(b.pts[j], b.norms[j], b.cols[j]);
      pushV(a.pts[i], a.norms[i], a.cols[i]);
      pushV(b.pts[j], b.norms[j], b.cols[j]);
      pushV(b.pts[i], b.norms[i], b.cols[i]);
    }}
  }}
  for (const [ri, nz] of [[0, -1], [nRings, 1]]) {{
    const rp = rings[ri].pts;
    let cx = 0, cy = 0; rp.forEach(p => {{ cx += p[0]; cy += p[1]; }}); cx /= m; cy /= m;
    const cPt = [cx, cy, rp[0][2]];
    for (let i = 0; i < m; i++) {{
      const j = (i + 1) % m;
      (nz > 0 ? [cPt, rp[i], rp[j]] : [cPt, rp[j], rp[i]]).forEach(p => {{
        pos.push(p[0],p[1],p[2]); norm.push(0,0,nz); col.push(0.55,0.62,0.75);
      }});
    }}
  }}

  // 3D Panel Tel Kafesi (OpenVSP / flow5 tarzı kesit + açıklık çizgileri)
  const wireCol = [0.06, 0.10, 0.18, 0.50];
  const addW = (a, b) => {{ wPos.push(a[0],a[1]+0.0012,a[2], b[0],b[1]+0.0012,b[2]); wCol.push(...wireCol, ...wireCol); }};
  for (let r = 0; r <= nRings; r += 2) {{
    const rp = rings[r].pts;
    for (let i = 0; i < m; i += 2) addW(rp[i], rp[(i + 2) % m]);
  }}
  const chordMarks = [0, Math.floor(m*0.18), Math.floor(m*0.35), Math.floor(m*0.50), Math.floor(m*0.68), Math.floor(m*0.84)];
  for (const ci of chordMarks) {{
    for (let r = 0; r < nRings; r++) addW(rings[r].pts[ci], rings[r+1].pts[ci]);
  }}

  return {{ wing: makeMeshVao(pos, norm, col), mesh: makeLineVao(wPos, wCol), sweepRad, dihRad }};
}}

// --- 2. XFLR5 / flow5 İKONİK 3D TAŞIMA PERDESİ c_l(z) (Kanat Üstünde Yüzen 3D Yük Eğrisi) ---
function buildLiftCurtainGeometry(sweepRad, dihRad) {{
  const S = U.spanwise_stations || [];
  const pos = [], norm = [], col = [];
  const lPos = [], lCol = [];
  if (S.length < 2) return {{ curtain: makeMeshVao([],[],[]), outline: makeLineVao([],[]) }};

  let maxCl = 0.1; S.forEach(s => {{ if (s.cl_local > maxCl) maxCl = s.cl_local; }});
  const halfSpan = wingSpan3D * 0.5, px = pivotW[0], py = pivotW[1];
  const maxH = 0.46;

  // Tam kanat açıklığı (-1 .. +1) simetrik istasyon listesi
  const full = [];
  for (let i = S.length - 1; i >= 1; i--) full.push([-S[i].y_norm, S[i].cl_local]);
  for (let i = 0; i < S.length; i++) full.push([S[i].y_norm, S[i].cl_local]);

  const ptsBase = [], ptsTop = [];
  for (const [zf, clv] of full) {{
    const az = Math.abs(zf);
    const x = px + az * halfSpan * Math.tan(sweepRad);
    const y0 = py + az * halfSpan * Math.tan(dihRad) + 0.04;
    const z = zf * halfSpan;
    const h = Math.max(0, clv / maxCl) * maxH;
    ptsBase.push([x, y0, z]);
    ptsTop.push([x, y0 + h, z]);
  }}

  const cRgb = [0.22, 0.74, 0.97];
  const topLineCol = [0.22, 0.88, 1.0, 0.95];
  const ribCol = [0.22, 0.74, 0.97, 0.45];
  for (let i = 0; i < full.length - 1; i++) {{
    pushQuad(pos, norm, col, ptsBase[i], ptsBase[i+1], ptsTop[i+1], ptsTop[i], cRgb);
    pushQuad(pos, norm, col, ptsTop[i], ptsTop[i+1], ptsBase[i+1], ptsBase[i], cRgb);
    lPos.push(...ptsTop[i], ...ptsTop[i+1]); lCol.push(...topLineCol, ...topLineCol);
    if (i % 2 === 0) {{ lPos.push(...ptsBase[i], ...ptsTop[i]); lCol.push(...ribCol, ...ribCol); }}
  }}
  return {{ curtain: makeMeshVao(pos, norm, col), outline: makeLineVao(lPos, lCol) }};
}}

// --- 3. PÜRÜZSÜZ 3D İHA GÖVDESİ (Smooth Lofted Gövde + Kanopi + Küresel EO/IR + NACA0012 Kuyruk + Eliptik Pervane) ---
function buildAirframeGeometry(sweepRad, dihRad) {{
  const pos = [], norm = [], col = [];
  const px = pivotW[0], py = pivotW[1], c = chord3D;
  const tailArm = (U.tail_arm_m || D.chord_m * 2.6) * scale3D;
  const bodyCol = [0.84, 0.87, 0.92], canopyCol = [0.10, 0.16, 0.26], boomCol = [0.22, 0.27, 0.35];
  const accentCol = [0.12, 0.45, 0.82], propCol = [0.16, 0.18, 0.22], tipCol = [0.95, 0.65, 0.15];

  const pushSmoothQuad = (p00, n00, p10, n10, p11, n11, p01, n01, rgb) => {{
    const addV = (p, n) => {{ pos.push(p[0],p[1],p[2]); norm.push(n[0],n[1],n[2]); col.push(rgb[0],rgb[1],rgb[2]); }};
    addV(p00,n00); addV(p10,n10); addV(p11,n11);
    addV(p00,n00); addV(p11,n11); addV(p01,n01);
  }};

  // A) 24-Segment Smooth Aerodinamik Gövde + Kuyruk Bomu
  const stations = [
    [px - 1.18*c, py - 0.06*c, 0.008*c, 0.008*c, canopyCol],
    [px - 1.02*c, py - 0.055*c, 0.11*c, 0.10*c, bodyCol],
    [px - 0.72*c, py - 0.04*c, 0.18*c, 0.16*c, bodyCol],
    [px - 0.25*c, py - 0.03*c, 0.21*c, 0.18*c, bodyCol],
    [px + 0.35*c, py - 0.03*c, 0.19*c, 0.16*c, bodyCol],
    [px + 0.76*c, py - 0.02*c, 0.12*c, 0.11*c, bodyCol],
    [px + 0.96*c, py - 0.01*c, 0.048*c, 0.048*c, boomCol],
    [px + tailArm + 0.22*c, py + 0.02*c, 0.036*c, 0.036*c, boomCol],
  ];
  const segs = 24;
  for (let s = 0; s < stations.length - 1; s++) {{
    const [x0,y0,ry0,rz0,c0] = stations[s], [x1,y1,ry1,rz1] = stations[s+1];
    for (let k = 0; k < segs; k++) {{
      const a0 = (k/segs)*Math.PI*2, a1 = ((k+1)/segs)*Math.PI*2;
      const sa0 = Math.sin(a0), ca0 = Math.cos(a0), sa1 = Math.sin(a1), ca1 = Math.cos(a1);
      // Üst ön bölgede koyu aviyonik kanopi şeridi
      const isCanopy = (s === 1 || s === 2) && sa0 > 0.45 && sa1 > 0.45;
      const rgb = isCanopy ? canopyCol : c0;
      const n0 = [0, sa0, ca0], n1 = [0, sa1, ca1];
      pushSmoothQuad(
        [x0, y0+sa0*ry0, ca0*rz0], n0, [x1, y1+sa0*ry1, ca0*rz1], n0,
        [x1, y1+sa1*ry1, ca1*rz1], n1, [x0, y0+sa1*ry0, ca1*rz0], n1, rgb
      );
    }}
  }}

  // B) Küresel EO/IR Kamera Gimbal Taret (Burun altı)
  const gx = px - 0.62*c, gy = py - 0.23*c, gr = 0.11*c;
  for (let i = 0; i < 8; i++) {{
    const t0 = -Math.PI/2 + (i/8)*Math.PI, t1 = -Math.PI/2 + ((i+1)/8)*Math.PI;
    for (let j = 0; j < 14; j++) {{
      const p0 = (j/14)*Math.PI*2, p1 = ((j+1)/14)*Math.PI*2;
      const pt = (t, p) => [Math.cos(t)*Math.cos(p), Math.sin(t), Math.cos(t)*Math.sin(p)];
      const n00=pt(t0,p0), n10=pt(t1,p0), n11=pt(t1,p1), n01=pt(t0,p1);
      const sc = n => [gx+n[0]*gr, gy+n[1]*gr, n[2]*gr];
      pushSmoothQuad(sc(n00),n00, sc(n10),n10, sc(n11),n11, sc(n01),n01, (n00[0] < -0.65 ? accentCol : canopyCol));
    }}
  }}

  // C) Gerçek Simetrik NACA 0012 Kesitli 3D Aerodinamik Yüzey Üretici (Yatay/Dikey Kuyruk & Winglet için!)
  const naca0012 = (nPts) => {{
    const arr = [];
    for (let i = 0; i < nPts; i++) {{
      const a = (i / nPts) * Math.PI * 2;
      const x = 0.5 * (1.0 - Math.cos(a));
      const yt = 0.60 * (0.2969*Math.sqrt(x) - 0.1260*x - 0.3516*x*x + 0.2843*x*x*x - 0.1036*x*x*x*x);
      arr.push([x, Math.sin(a) >= 0 ? yt : -yt]);
    }}
    return arr;
  }};
  const symFoil = naca0012(20);
  const addAirfoilSurface = (pRoot, cRoot, pTip, cTip, axisDir, thickDir, rgb) => {{
    const mF = symFoil.length;
    const mk = (base, ch, pt) => [
      base[0] + (pt[0] - 0.25) * ch,
      base[1] + pt[1] * ch * thickDir[1],
      base[2] + pt[1] * ch * thickDir[2]
    ];
    for (let i = 0; i < mF; i++) {{
      const j = (i + 1) % mF;
      pushQuad(pos, norm, col, mk(pRoot,cRoot,symFoil[i]), mk(pRoot,cRoot,symFoil[j]), mk(pTip,cTip,symFoil[j]), mk(pTip,cTip,symFoil[i]), rgb);
    }}
  }};

  // D) Zarif Sivrilen Aerodinamik Winglet'ler (Cant 74°)
  const halfSpan = wingSpan3D * 0.5;
  const xTipOff = halfSpan * Math.tan(sweepRad), yTipOff = halfSpan * Math.tan(dihRad);
  for (const sgn of [-1, 1]) {{
    const zTip = sgn * halfSpan;
    addAirfoilSurface(
      [px + xTipOff, py + yTipOff, zTip], 0.58 * c,
      [px + xTipOff + 0.22 * c, py + yTipOff + 0.34 * c, zTip + sgn * 0.09 * c], 0.26 * c,
      [0,1,0], [0, 0, sgn], accentCol
    );
  }}

  // E) Gerçek NACA 0012 Profilli Yatay Stabilizatör (Sivrilen Sol & Sağ)
  const htSpanH = wingSpan3D * 0.19;
  addAirfoilSurface([px+tailArm, py+0.03*c, 0], 0.48*c, [px+tailArm+0.08*c, py+0.03*c, htSpanH], 0.30*c, [0,0,1], [0,1,0], bodyCol);
  addAirfoilSurface([px+tailArm+0.08*c, py+0.03*c, -htSpanH], 0.30*c, [px+tailArm, py+0.03*c, 0], 0.48*c, [0,0,1], [0,1,0], bodyCol);

  // F) Gerçek NACA 0012 Profilli Ok Açılı Dikey Stabilizatör
  addAirfoilSurface([px+tailArm-0.02*c, py+0.02*c, 0], 0.50*c, [px+tailArm+0.20*c, py+0.64*c, 0], 0.24*c, [0,1,0], [0,0,1], accentCol);

  // G) Konik Spinner + Motor Yuvası + 2-Kanatlı Geniş Eliptik İtici Pervane (Pusher Prop)
  const xProp = px + 0.86 * c, yProp = py - 0.015 * c;
  for (let k = 0; k < 14; k++) {{
    const a0 = (k/14)*Math.PI*2, a1 = ((k+1)/14)*Math.PI*2, rs = 0.085*c;
    pushTri(pos, norm, col, [xProp+0.15*c, yProp, 0], [xProp-0.02*c, yProp+Math.sin(a0)*rs, Math.cos(a0)*rs], [xProp-0.02*c, yProp+Math.sin(a1)*rs, Math.cos(a1)*rs], tipCol);
  }}
  for (const ang of [0.42, 0.42 + Math.PI]) {{
    const cs = Math.cos(ang), sn = Math.sin(ang);
    const bladeSteps = 7, rMax = 0.52 * c;
    for (let s = 0; s < bladeSteps; s++) {{
      const r0 = (0.14 + 0.86*(s/bladeSteps)) * rMax, r1 = (0.14 + 0.86*((s+1)/bladeSteps)) * rMax;
      const w0 = 0.072*c * Math.sin(Math.PI * (s+0.45)/bladeSteps);
      const w1 = 0.072*c * Math.sin(Math.PI * (s+1.15)/(bladeSteps+0.45));
      const rgb = (s === bladeSteps - 1) ? tipCol : propCol;
      const pA = [xProp + 0.016*c, yProp + r0*cs - w0*sn, r0*sn + w0*cs];
      const pB = [xProp - 0.016*c, yProp + r0*cs + w0*sn, r0*sn - w0*cs];
      const pC = [xProp - 0.016*c, yProp + r1*cs + w1*sn, r1*sn - w1*cs];
      const pD = [xProp + 0.016*c, yProp + r1*cs - w1*sn, r1*sn + w1*cs];
      pushQuad(pos, norm, col, pA, pB, pC, pD, rgb);
      pushQuad(pos, norm, col, pD, pC, pB, pA, rgb);
    }}
  }}

  return makeMeshVao(pos, norm, col);
}}

// --- 3B. YUMUŞAK ZEMİN GÖLGESİ (Stüdyo Derinlik Algısı — 0 GPU Maliyeti) ---
function buildGroundShadowGeometry(sweepRad) {{
  const pos = [], norm = [], col = [];
  const yS = -worldH * 0.56 + 0.004;
  const px = pivotW[0], c = chord3D, hs = wingSpan3D * 0.5;
  const xs = hs * Math.tan(sweepRad), tailArm = (U.tail_arm_m || D.chord_m * 2.6) * scale3D;
  const shCol = [0.02, 0.03, 0.06];
  // Kanat planform gölgesi
  pushQuad(pos, norm, col, [px-0.25*c,yS,0], [px+0.75*c,yS,0], [px+xs+0.55*c,yS,hs], [px+xs-0.20*c,yS,hs], shCol);
  pushQuad(pos, norm, col, [px+xs-0.20*c,yS,-hs], [px+xs+0.55*c,yS,-hs], [px+0.75*c,yS,0], [px-0.25*c,yS,0], shCol);
  // Gövde + yatay kuyruk gölgesi
  pushQuad(pos, norm, col, [px-1.05*c,yS,-0.16*c], [px+0.80*c,yS,-0.12*c], [px+0.80*c,yS,0.12*c], [px-1.05*c,yS,0.16*c], shCol);
  pushQuad(pos, norm, col, [px+tailArm-0.12*c,yS,-wingSpan3D*0.18], [px+tailArm+0.30*c,yS,-wingSpan3D*0.18], [px+tailArm+0.30*c,yS,wingSpan3D*0.18], [px+tailArm-0.12*c,yS,wingSpan3D*0.18], shCol);
  return makeMeshVao(pos, norm, col);
}}

// --- 4. 3D KATI KONİ BAŞLIKLI KUVVET OKLARI & CG/NP KÜRELERİ (ANSYS / SimScale Tarzı) ---
const lblAnchors = [];
function buildVectorsGeometry() {{
  const pos = [], norm = [], col = [];
  const addCylCone = (orig, dir, len, rShaft, rHead, rgb) => {{
    const seg = 10, lShaft = len * 0.78;
    // Ortogonal taban (u, v)
    let ux = Math.abs(dir[1]) < 0.9 ? 0 : 1, uy = Math.abs(dir[1]) < 0.9 ? 1 : 0, uz = 0;
    let vx = dir[1]*uz - dir[2]*uy, vy = dir[2]*ux - dir[0]*uz, vz = dir[0]*uy - dir[1]*ux;
    let vl = Math.hypot(vx, vy, vz) || 1; vx /= vl; vy /= vl; vz /= vl;
    ux = vy*dir[2] - vz*dir[1]; uy = vz*dir[0] - vx*dir[2]; uz = vx*dir[1] - vy*dir[0];
    const pt = (t, r, a) => {{
      const ca = Math.cos(a), sa = Math.sin(a);
      return [
        orig[0] + dir[0]*t + (ux*ca + vx*sa)*r,
        orig[1] + dir[1]*t + (uy*ca + vy*sa)*r,
        orig[2] + dir[2]*t + (uz*ca + vz*sa)*r
      ];
    }};
    const tip = [orig[0]+dir[0]*len, orig[1]+dir[1]*len, orig[2]+dir[2]*len];
    for (let k = 0; k < seg; k++) {{
      const a0 = (k/seg)*Math.PI*2, a1 = ((k+1)/seg)*Math.PI*2;
      pushQuad(pos, norm, col, pt(0,rShaft,a0), pt(0,rShaft,a1), pt(lShaft,rShaft,a1), pt(lShaft,rShaft,a0), rgb);
      pushTri(pos, norm, col, pt(lShaft,rHead,a0), pt(lShaft,rHead,a1), tip, rgb);
    }}
    return tip;
  }};
  const addOcta = (center, r, rgb) => {{
    const [cx, cy, cz] = center;
    const xp=[cx+r,cy,cz], xm=[cx-r,cy,cz], yp=[cx,cy+r,cz], ym=[cx,cy-r,cz], zp=[cx,cy,cz+r], zm=[cx,cy,cz-r];
    pushTri(pos,norm,col,yp,zp,xp,rgb); pushTri(pos,norm,col,yp,xp,zm,rgb);
    pushTri(pos,norm,col,yp,zm,xm,rgb); pushTri(pos,norm,col,yp,xm,zp,rgb);
    pushTri(pos,norm,col,ym,xp,zp,rgb); pushTri(pos,norm,col,ym,zm,xp,rgb);
    pushTri(pos,norm,col,ym,xm,zm,rgb); pushTri(pos,norm,col,ym,zp,xm,rgb);
  }};
  const px = pivotW[0], py = pivotW[1], c = chord3D, xLE = px - 0.25*c;
  const xCG = xLE + (U.cg_mac_frac || 0.28) * c;
  const npFrac = VLM.neutral_point_mac_frac || U.neutral_point_mac_frac || 0.42;
  const xNP = xLE + npFrac * c;
  const tipL = addCylCone([px, py + 0.08*c, 0], [0, 1, 0], 0.56, 0.010, 0.028, [0.20, 0.85, 0.58]);
  const tipW = addCylCone([xCG, py - 0.08*c, 0], [0, -1, 0], 0.46, 0.010, 0.028, [0.98, 0.76, 0.16]);
  const tipD = addCylCone([px + 0.30*c, py + 0.02*c, 0], [1, 0, 0], 0.38, 0.009, 0.024, [0.96, 0.35, 0.35]);
  const tipT = addCylCone([px - 0.52*c, py - 0.03*c, 0], [-1, 0, 0], 0.38, 0.009, 0.024, [0.22, 0.75, 0.98]);
  const pCG = [xCG, py + 0.18*c, 0], pNP = [xNP, py + 0.18*c, 0];
  addOcta(pCG, 0.032, [0.98, 0.76, 0.16]);
  addOcta(pNP, 0.032, [0.75, 0.52, 0.99]);

  lblAnchors.length = 0;
  lblAnchors.push(
    {{ id: "lblL", pos: [tipL[0], tipL[1] + 0.045, tipL[2]], text: `L ${{(U.lift_3d_n||0).toFixed(1)}}N` }},
    {{ id: "lblW", pos: [tipW[0], tipW[1] - 0.045, tipW[2]], text: `W ${{(U.weight_n||0).toFixed(1)}}N` }},
    {{ id: "lblD", pos: [tipD[0] + 0.05, tipD[1], tipD[2]], text: `D ${{(U.drag_3d_n||0).toFixed(1)}}N` }},
    {{ id: "lblT", pos: [tipT[0] - 0.05, tipT[1], tipT[2]], text: `T ${{(U.thrust_required_n||0).toFixed(1)}}N` }},
    {{ id: "lblCG", pos: [pCG[0], pCG[1] + 0.055, pCG[2]], text: `CG ${{((U.cg_mac_frac||0.28)*100).toFixed(0)}}%` }},
    {{ id: "lblNP", pos: [pNP[0], pNP[1] + 0.055, pNP[2]], text: `NP ${{(npFrac*100).toFixed(0)}}%` }}
  );
  return makeMeshVao(pos, norm, col);
}}

// --- 4B. GERÇEK 3B BİOT-SAVART KANAT UCU GİRDAP TÜPLERİ & DOWNWASH ŞERİTLERİ (3B Üçgen Mesh) ---
function build3DVortexRibbons() {{
  const pos = [], norm = [], col = [];
  const streams = VLM.streamlines_3d || [];
  const tmpRgb = [0, 0, 0];
  for (const st of streams) {{
    const pts = st.points || [];
    if (pts.length < 3) continue;
    const isLeft = st.kind === "tip_vortex_left";
    const isRight = st.kind === "tip_vortex_right";
    const isTip = isLeft || isRight;
    const wPts = pts.map(p => physToWorld(p[0], p[1], p[2]));
    const rings = [];
    for (let i = 0; i < wPts.length; i++) {{
      const pPrev = wPts[Math.max(0, i - 1)], pNext = wPts[Math.min(wPts.length - 1, i + 1)];
      let tx = pNext[0]-pPrev[0], ty = pNext[1]-pPrev[1], tz = pNext[2]-pPrev[2];
      const tl = Math.hypot(tx, ty, tz) || 1; tx /= tl; ty /= tl; tz /= tl;
      let ux = Math.abs(ty) < 0.9 ? 0 : 1, uy = Math.abs(ty) < 0.9 ? 1 : 0, uz = 0;
      let bx = ty*uz - tz*uy, by = tz*ux - tx*uz, bz = tx*uy - ty*ux;
      const bl = Math.hypot(bx, by, bz) || 1; bx /= bl; by /= bl; bz /= bl;
      ux = by*tz - bz*ty; uy = bz*tx - bx*tz; uz = bx*ty - by*tx;
      const frac = i / (wPts.length - 1);
      const env = Math.sin(Math.min(1, frac * 1.6) * Math.PI * 0.5) * (1.0 - 0.52 * frac);
      const rad = isTip ? (0.0035 + 0.0085 * env) : (0.0034 * (1.0 - 0.30 * frac));
      const p = wPts[i];
      const ring = [
        [p[0] + ux*rad, p[1] + uy*rad, p[2] + uz*rad],
        [p[0] + bx*rad, p[1] + by*rad, p[2] + bz*rad],
        [p[0] - ux*rad, p[1] - uy*rad, p[2] - uz*rad],
        [p[0] - bx*rad, p[1] - by*rad, p[2] - bz*rad],
      ];
      let rgb;
      if (isLeft) {{
        const k = Math.min(1, 0.35 + Math.abs(pts[i][4]) * 0.45);
        rgb = [0.16 + 0.14*k, 0.56 + 0.32*k, 0.98];
      }} else if (isRight) {{
        const k = Math.min(1, 0.35 + Math.abs(pts[i][4]) * 0.45);
        rgb = [0.98, 0.42 + 0.25*(1-k), 0.20 + 0.15*(1-k)];
      }} else {{
        writeRampTo(tmpRgb, 0, (pts[i][3] - 0.72) / 0.55, VIRIDIS);
        rgb = [tmpRgb[0], tmpRgb[1], tmpRgb[2]];
      }}
      rings.push({{ ring, rgb }});
    }}
    for (let i = 0; i < rings.length - 1; i++) {{
      const a = rings[i], b = rings[i + 1];
      for (let s = 0; s < 4; s++) {{
        const sn = (s + 1) % 4;
        pushQuad(pos, norm, col, a.ring[s], a.ring[sn], b.ring[sn], b.ring[s], a.rgb);
      }}
    }}
  }}
  return makeMeshVao(pos, norm, col);
}}

// --- 4C. GERÇEK 3B D3Q19 Q-KRİTERİ GİRDAP ÇEKİRDEĞİ İZO-YÜZEYLERİ (İz & Kanat Ucu Odaklı) ---
function buildQCoreGeometry() {{
  const pos = [], norm = [], col = [];
  if (!C3 || !C3.q_iso_voxels || C3.q_iso_voxels.length === 0) return makeMeshVao([], [], []);
  // Kanat üstü kaba duvar basamak gürültüsünü süz, yalnızca gerçek firar/iz & kanat ucu Q-çekirdeklerini göster
  const wakeCores = C3.q_iso_voxels.filter(([xm, ymSpan]) =>
    xm > 0.72 * D.chord_m || Math.abs(ymSpan) > 0.44 * D.span_m
  );
  const src = wakeCores.length >= 20 ? wakeCores : C3.q_iso_voxels;
  for (const [xm, ymSpan, zmUp, qn, wxSign] of src) {{
    const [cx, cy, cz] = physToWorld(xm, ymSpan, zmUp);
    const r = 0.009 + 0.014 * Math.sqrt(Math.max(0, qn));
    const rgb = wxSign >= 0
      ? [0.98, 0.36 + 0.20*(1-qn), 0.22]
      : [0.22, 0.62 + 0.24*qn, 0.98];
    const xp=[cx+r*1.5,cy,cz], xm0=[cx-r*1.5,cy,cz], yp=[cx,cy+r,cz], ym=[cx,cy-r,cz], zp=[cx,cy,cz+r], zm=[cx,cy,cz-r];
    pushTri(pos,norm,col,yp,zp,xp,rgb); pushTri(pos,norm,col,yp,xp,zm,rgb);
    pushTri(pos,norm,col,yp,zm,xm0,rgb); pushTri(pos,norm,col,yp,xm0,zp,rgb);
    pushTri(pos,norm,col,ym,xp,zp,rgb); pushTri(pos,norm,col,ym,zm,xp,rgb);
    pushTri(pos,norm,col,ym,xm0,zm,rgb); pushTri(pos,norm,col,ym,zp,xm0,rgb);
  }}
  return makeMeshVao(pos, norm, col);
}}

// --- 4D. GERÇEK 3B TREFFTZ ENİNE GİRDAP KESİTİ (X-Düzlemi: Pürüzsüz Ters Dönen Kanat Ucu Girdap Gözleri) ---
function buildWakeXPlane() {{
  const tw = VLM.trefftz_wake;
  if (!tw || !tw.vorticity_x || tw.ny < 4 || tw.nz < 4) return null;
  const wNy = tw.ny, wNz = tw.nz;
  const rgba = new Uint8Array(wNy * wNz * 4);
  const maxW = Math.max(1e-4, tw.max_abs_vorticity_x * 0.58);
  const cTmp = [0, 0, 0];
  for (let iz = 0; iz < wNz; iz++) {{
    // Düzlem kenarlarında yumuşak kenar sönümlemesi (keskin dikdörtgen kesilmesini önler)
    const ez = Math.min(iz / 3.0, (wNz - 1 - iz) / 3.0, 1.0);
    for (let iy = 0; iy < wNy; iy++) {{
      const ey = Math.min(iy / 3.0, (wNy - 1 - iy) / 3.0, 1.0);
      const idx = iz * wNy + iy, o = idx * 4;
      const wx = tw.vorticity_x[idx];
      const mag = clamp01(Math.abs(wx) / maxW);
      const t = clamp01(0.5 + 0.5 * (wx / maxW));
      writeRampTo(cTmp, 0, t, COOLWARM);
      rgba[o]   = (cTmp[0] * 255) | 0;
      rgba[o+1] = (cTmp[1] * 255) | 0;
      rgba[o+2] = (cTmp[2] * 255) | 0;
      const a = mag < 0.05 ? 0 : Math.min(230, (Math.pow(mag, 0.92) * ez * ey * 230) | 0);
      rgba[o+3] = a;
    }}
  }}
  const tex = trackTex(gl.createTexture());
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, wNy, wNz, 0, gl.RGBA, gl.UNSIGNED_BYTE, rgba);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

  const p00 = physToWorld(tw.x_m, tw.y_min_m, tw.z_min_m);
  const p10 = physToWorld(tw.x_m, tw.y_max_m, tw.z_min_m);
  const p11 = physToWorld(tw.x_m, tw.y_max_m, tw.z_max_m);
  const p01 = physToWorld(tw.x_m, tw.y_min_m, tw.z_max_m);

  const vao = trackVao(gl.createVertexArray()); gl.bindVertexArray(vao);
  const pb = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, pb);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([...p00,...p10,...p11, ...p00,...p11,...p01]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
  const ub = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, ub);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0,0, 1,0, 1,1, 0,0, 1,1, 0,1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);

  // Çerçeve + enine girdap dönüş vektörleri
  const lPos = [], lCol = [];
  const fc = [0.38, 0.54, 0.78, 0.42];
  for (const [a,b] of [[p00,p10],[p10,p11],[p11,p01],[p01,p00]]) {{ lPos.push(...a,...b); lCol.push(...fc,...fc); }}
  const dy = (tw.y_max_m - tw.y_min_m) / (wNy - 1), dz = (tw.z_max_m - tw.z_min_m) / (wNz - 1);
  for (let iz = 2; iz < wNz - 2; iz += 3) {{
    for (let iy = 2; iy < wNy - 2; iy += 3) {{
      const idx = iz * wNy + iy;
      const vy = tw.vy_norm[idx], vz = tw.vz_norm[idx], sp = Math.hypot(vy, vz);
      if (sp < 0.025) continue;
      const y0 = tw.y_min_m + iy * dy, z0 = tw.z_min_m + iz * dz;
      const w0 = physToWorld(tw.x_m, y0, z0);
      const sc = Math.min(0.11, sp * 0.24);
      const w1 = [w0[0], w0[1] + (vz / sp) * sc, w0[2] + (vy / sp) * sc];
      const vc = tw.vorticity_x[idx] >= 0 ? [0.98, 0.52, 0.42, 0.75] : [0.42, 0.74, 0.98, 0.75];
      lPos.push(...w0, ...w1); lCol.push(...vc, ...vc);
    }}
  }}
  return {{ vao, tex, frame: makeLineVao(lPos, lCol) }};
}}

// --- 4E. GERÇEK 3B D3Q19 YATAY PLANFORM KESİTİ (XZ Düzlemi) ---
function buildPlanXZPlane() {{
  if (!C3 || !C3.slice_xz) return null;
  const s = C3.slice_xz;
  const nu = s.n_u, nv = s.n_v;
  const rgba = new Uint8Array(nu * nv * 4);
  const cTmp = [0, 0, 0];
  const uMin = D.velocity_ms * 0.35, uMax = D.velocity_ms * 1.28;
  for (let i = 0; i < nu * nv; i++) {{
    const o = i * 4;
    if (s.solid_mask[i]) {{ rgba[o]=10; rgba[o+1]=15; rgba[o+2]=28; rgba[o+3]=0; continue; }}
    const sp = s.speed_ms[i];
    const t = clamp01((sp - uMin) / (uMax - uMin));
    writeRampTo(cTmp, 0, t, VIRIDIS);
    const dev = Math.abs(sp - D.velocity_ms) / (D.velocity_ms * 0.22);
    rgba[o]=(cTmp[0]*255)|0; rgba[o+1]=(cTmp[1]*255)|0; rgba[o+2]=(cTmp[2]*255)|0;
    rgba[o+3]= dev < 0.10 ? 0 : Math.min(225, (clamp01(dev) * 225) | 0);
  }}
  const tex = trackTex(gl.createTexture());
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, nu, nv, 0, gl.RGBA, gl.UNSIGNED_BYTE, rgba);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

  const p00 = physToWorld(s.u_min_m, s.v_min_m, s.plane_coord_m);
  const p10 = physToWorld(s.u_max_m, s.v_min_m, s.plane_coord_m);
  const p11 = physToWorld(s.u_max_m, s.v_max_m, s.plane_coord_m);
  const p01 = physToWorld(s.u_min_m, s.v_max_m, s.plane_coord_m);
  const vao = trackVao(gl.createVertexArray()); gl.bindVertexArray(vao);
  const pb = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, pb);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([...p00,...p10,...p11, ...p00,...p11,...p01]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
  const ub = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, ub);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0,0, 1,0, 1,1, 0,0, 1,1, 0,1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 0, 0);
  gl.bindVertexArray(null);
  return {{ vao, tex }};
}}

// --- 5. ZEMİN IZGARASI & 3D EKSEN ÜÇLÜSÜ ---
function buildGridGeometry() {{
  const pos = [], col = [], yFloor = -worldH * 0.56;
  const addL = (a, b, c) => {{ pos.push(...a, ...b); col.push(...c, ...c); }};
  for (let i = -6; i <= 6; i++) {{
    const t = i / 6;
    addL([t*1.7, yFloor, -1.5], [t*1.7, yFloor, 1.5], [0.28, 0.36, 0.50, 0.32]);
    addL([-1.7, yFloor, t*1.5], [1.7, yFloor, t*1.5], [0.28, 0.36, 0.50, 0.32]);
  }}
  const o = [-1.55, yFloor + 0.01, -1.35];
  addL(o, [o[0]+0.35, o[1], o[2]], [0.95, 0.30, 0.30, 0.95]);
  addL(o, [o[0], o[1]+0.35, o[2]], [0.22, 0.85, 0.48, 0.95]);
  addL(o, [o[0], o[1], o[2]+0.35], [0.25, 0.65, 0.98, 0.95]);
  return makeLineVao(pos, col);
}}

// --- 6. HÜCUM KENARI TIRMIK (UPSTREAM RAKE) AKIM ÇİZGİLERİ (ANSYS / Tecplot) ---
function buildStreamlinesGeometry() {{
  const pos = [], col = [];
  const zPlanes = [-0.46, -0.22, 0.0, 0.22, 0.46].map(f => f * wingSpan3D);
  let vmax = D.velocity_ms * 1.35;
  for (let i = 0; i < spArr.length; i++) if (!solidArr[i] && spArr[i] > vmax) vmax = spArr[i];
  const tmpRgb = new Float32Array(3);

  // Sadece kanat hücum kenarı önündeki odaklı dikey tırmıktan (y: 0.30..0.70 ny) 9 temiz çizgi
  for (const z0 of zPlanes) {{
    const isTip = Math.abs(z0) > wingSpan3D * 0.4;
    for (let s = 0; s < 9; s++) {{
      let gx = Math.max(4.0, nx * 0.14);
      let gy = ny * (0.30 + 0.40 * (s / 8));
      let prev = null, prevC = null;
      for (let k = 0; k < 185; k++) {{
        const ix = gx | 0, iy = gy | 0;
        if (ix < 0 || iy < 0 || ix >= nx - 2 || iy >= ny - 2 || solidArr[iy*nx+ix]) break;
        const ux = sampleField(uxArr, gx, gy), uy = sampleField(uyArr, gx, gy), sp = Math.hypot(ux, uy);
        if (sp < 0.05) break;
        let zCur = z0, yOff = 0;
        const xNorm = gx / nx;
        if (isTip && xNorm > 0.42 && Math.abs(gy - ny * 0.5) < ny * 0.14) {{
          const swirl = (xNorm - 0.42) * 14.0 * Math.sign(z0), rad = 0.032 * (1.0 + (xNorm - 0.42) * 1.5);
          zCur = z0 + Math.cos(swirl) * rad; yOff = Math.sin(swirl) * rad;
        }}
        const p = gridToWorld(gx, gy, zCur); p[1] += yOff;
        // Dar yüksek-kontrastlı hız ölçeği (0.45*U .. 1.32*U) -> kanat üstü parlak altın, iz koyu çivit
        writeRampTo(tmpRgb, 0, (sp - D.velocity_ms * 0.45) / (vmax - D.velocity_ms * 0.45), VIRIDIS);
        const c = [tmpRgb[0], tmpRgb[1], tmpRgb[2], Math.abs(z0) < 0.01 ? 0.92 : 0.60];
        if (prev) {{ pos.push(...prev, ...p); col.push(...prevC, ...c); }}
        prev = p; prevC = c; gx += 1.2 * (ux / sp); gy += 1.2 * (uy / sp);
      }}
    }}
  }}
  return {{ ...makeLineVao(pos, col), vmax }};
}}

// --- 7. KESİT DÜZLEMİ HIZ VEKTÖRLERİ (SimScale / ANSYS Cutting Plane Vectors — uZShift ile 0-alloc kayar!) ---
function buildSliceVectorsGeometry(vmax) {{
  const pos = [], col = [];
  const stepX = Math.max(8, (nx / 26) | 0), stepY = Math.max(5, (ny / 14) | 0);
  const tmpRgb = new Float32Array(3);
  for (let y = 4; y < ny - 4; y += stepY) {{
    for (let x = 4; x < nx - 4; x += stepX) {{
      const idx = y * nx + x;
      if (solidArr[idx]) continue;
      const ux = uxArr[idx], uy = uyArr[idx], sp = spArr[idx];
      const p0 = gridToWorld(x, y, 0);
      const len = 0.075 * (sp / D.velocity_ms);
      const dx = (ux / (sp || 1)) * len, dy = (uy / (sp || 1)) * len;
      const p1 = [p0[0] + dx, p0[1] + dy, 0];
      writeRampTo(tmpRgb, 0, sp / vmax, VIRIDIS);
      const c = [tmpRgb[0], tmpRgb[1], tmpRgb[2], 0.90];
      pos.push(...p0, ...p1); col.push(...c, ...c);
    }}
  }}
  return makeLineVao(pos, col);
}}

// --- 8. CANLI PARÇACIK SÜRÜSÜ (400 Parçacık · Tek Interleaved VBO · 0-Alloc) ---
const NUM_PARTS = 400;
const parts = new Float32Array(NUM_PARTS * 3);
const partInterleaved = new Float32Array(NUM_PARTS * 7);
function resetPart(i, randomX) {{
  const i3 = i * 3;
  parts[i3]   = randomX ? (2 + Math.random() * (nx - 6)) : (1 + Math.random() * 4);
  parts[i3+1] = 3 + Math.random() * (ny - 6);
  parts[i3+2] = (Math.random() - 0.5) * wingSpan3D * 1.08;
}}
for (let i = 0; i < NUM_PARTS; i++) resetPart(i, true);

const partVao = trackVao(gl.createVertexArray()); gl.bindVertexArray(partVao);
const partBuf = trackBuf(gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, partBuf);
gl.bufferData(gl.ARRAY_BUFFER, partInterleaved, gl.DYNAMIC_DRAW);
gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 28, 0);
gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 4, gl.FLOAT, false, 28, 12);
gl.bindVertexArray(null);

// --- 9. 3D KESİT DÜZLEMİ ---
const sliceTex = trackTex(gl.createTexture());
const sliceVao = trackVao(gl.createVertexArray());
const slicePosBuf = trackBuf(gl.createBuffer());
const sliceVerts = new Float32Array(18);
const sliceRgba = new Uint8Array(nx * ny * 4);
let sliceTexAllocated = false, currentSliceZ = 0, sliceAlpha = 0.52;

gl.bindVertexArray(sliceVao);
gl.bindBuffer(gl.ARRAY_BUFFER, slicePosBuf);
gl.bufferData(gl.ARRAY_BUFFER, sliceVerts, gl.DYNAMIC_DRAW);
gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
const sliceUvBuf = trackBuf(gl.createBuffer());
gl.bindBuffer(gl.ARRAY_BUFFER, sliceUvBuf);
gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0,0, 1,0, 1,1, 0,0, 1,1, 0,1]), gl.STATIC_DRAW);
gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 0, 0);
gl.bindVertexArray(null);

const x0W = -0.42 * worldW, x1W = 0.58 * worldW, y0W = -0.50 * worldH, y1W = 0.50 * worldH;
// Z-kesit düzleminin zarif ince çerçevesi (uZShift ile 0-alloc kayar)
const sliceFrameGeom = (() => {{
  const fc = [0.35, 0.55, 0.80, 0.36];
  const p0=[x0W,y0W,0], p1=[x1W,y0W,0], p2=[x1W,y1W,0], p3=[x0W,y1W,0];
  return makeLineVao([...p0,...p1, ...p1,...p2, ...p2,...p3, ...p3,...p0], [...fc,...fc,...fc,...fc,...fc,...fc,...fc,...fc]);
}})();
function updateSlicePlane(zVal) {{
  currentSliceZ = zVal;
  sliceVerts[0]=x0W; sliceVerts[1]=y0W; sliceVerts[2]=zVal;
  sliceVerts[3]=x1W; sliceVerts[4]=y0W; sliceVerts[5]=zVal;
  sliceVerts[6]=x1W; sliceVerts[7]=y1W; sliceVerts[8]=zVal;
  sliceVerts[9]=x0W; sliceVerts[10]=y0W; sliceVerts[11]=zVal;
  sliceVerts[12]=x1W; sliceVerts[13]=y1W; sliceVerts[14]=zVal;
  sliceVerts[15]=x0W; sliceVerts[16]=y1W; sliceVerts[17]=zVal;
  gl.bindBuffer(gl.ARRAY_BUFFER, slicePosBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, sliceVerts);
}}

const wmPack = buildWingAndMesh();
const curtainPack = buildLiftCurtainGeometry(wmPack.sweepRad, wmPack.dihRad);
const airframeGeom = buildAirframeGeometry(wmPack.sweepRad, wmPack.dihRad);
const shadowGeom = buildGroundShadowGeometry(wmPack.sweepRad);
const vecGeom = buildVectorsGeometry();
const vortexGeom = build3DVortexRibbons();
const qCoreGeom = buildQCoreGeometry();
const wakeXPack = buildWakeXPlane();
const planXZPack = buildPlanXZPlane();
const gridGeom = buildGridGeometry();
const streamGeom = buildStreamlinesGeometry();
const sliceVecGeom = buildSliceVectorsGeometry(streamGeom.vmax);

if (!C3) {{
  document.getElementById("chkQCore").checked = false;
  document.getElementById("chkQCore").disabled = true;
  document.getElementById("chkPlanXZ").disabled = true;
}}

let mode = "speed";
const tmpC = new Float32Array(3);
function updateSliceTexture() {{
  let arr, vmin, vmax, ramp, label, palName, unit, grad, wmVort = 1e-5;
  if (mode === "speed") {{
    arr = spArr; vmin = D.velocity_ms * 0.45; vmax = streamGeom.vmax; ramp = VIRIDIS;
    label = "Hız Büyüklüğü |u| [m/s]"; palName = "Viridis · Adaptif Opaklık + İzo-Kontur"; unit = "";
    grad = "linear-gradient(90deg,#440154,#3b528b,#21918c,#5ec962,#fde725)";
  }} else if (mode === "vorticity") {{
    for (let i = 0; i < D.vorticity_1_s.length; i++) if (!solidArr[i]) wmVort = Math.max(wmVort, Math.abs(D.vorticity_1_s[i]));
    arr = D.vorticity_1_s; vmin = -wmVort * 0.35; vmax = wmVort * 0.35; ramp = COOLWARM;
    label = "Girdaplılık ω [1/s]"; palName = "Moreland Cool-to-Warm · Adaptif Opaklık"; unit = "";
    grad = "linear-gradient(90deg,#3b4cc0,#7b9ff9,#dddddd,#f4987a,#b40426)";
  }} else {{
    arr = D.cp; vmin = -1.5; vmax = 1.0; ramp = COOLWARM;
    label = "Basınç Katsayısı Cp [-]"; palName = "Moreland Cool-to-Warm · Adaptif Opaklık"; unit = "";
    grad = "linear-gradient(90deg,#3b4cc0,#7b9ff9,#dddddd,#f4987a,#b40426)";
  }}
  document.getElementById("cbLabel").textContent = label;
  document.getElementById("cbPalette").textContent = palName;
  document.getElementById("cbGrad").style.background = grad;
  const ticks = [0, 0.25, 0.5, 0.75, 1.0].map(f => (vmin + f * (vmax - vmin)).toFixed(mode === "cp" ? 2 : 1));
  document.getElementById("cbTicks").innerHTML = ticks.map(t => `<span>${{t}}${{unit}}</span>`).join("");

  const invSpan = 1.0 / ((vmax - vmin) || 1.0);
  const nLevels = 10.0;
  for (let i = 0, n = nx * ny; i < n; i++) {{
    const o = i * 4;
    if (solidArr[i]) {{ sliceRgba[o]=10; sliceRgba[o+1]=15; sliceRgba[o+2]=28; sliceRgba[o+3]=0; }}
    else {{
      const v = arr[i];
      const t = clamp01((v - vmin) * invSpan);
      writeRampTo(tmpC, 0, t, ramp);
      // Adaptif fiziksel opaklık: serbest akış şeffaflaşır -> sadece hızlanma zirvesi ve iz net görünür!
      let dev;
      if (mode === "speed") dev = Math.abs(v - D.velocity_ms) / (D.velocity_ms * 0.26);
      else if (mode === "vorticity") dev = Math.abs(v) / (wmVort * 0.14);
      else dev = Math.abs(v) / 0.34;
      const alphaF = 0.08 + 0.92 * Math.pow(clamp01(dev), 0.78);
      const frac = (t * nLevels) % 1.0;
      const isLine = (dev > 0.12 && (frac < 0.045 || frac > 0.955)) ? 0.72 : 1.0;
      sliceRgba[o]=(tmpC[0]*255*isLine)|0;
      sliceRgba[o+1]=(tmpC[1]*255*isLine)|0;
      sliceRgba[o+2]=(tmpC[2]*255*isLine)|0;
      sliceRgba[o+3]=Math.min(242, (alphaF * 242) | 0);
    }}
  }}
  gl.bindTexture(gl.TEXTURE_2D, sliceTex);
  if (!sliceTexAllocated) {{
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, nx, ny, 0, gl.RGBA, gl.UNSIGNED_BYTE, sliceRgba);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    sliceTexAllocated = true;
  }} else {{
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, nx, ny, gl.RGBA, gl.UNSIGNED_BYTE, sliceRgba);
  }}
}}
sliceAlpha = 0.78;
updateSlicePlane(-0.32 * wingSpan3D * 0.5);
updateSliceTexture();

// --- ON-DEMAND 3D RENDER (Boşta 0% GPU) ---
let camYaw = 0.68, camPitch = 0.36, camDist = 3.55, tx = 0.14, ty = 0.02, tz = 0.0;
let dragMode = null, lastX = 0, lastY = 0;
let playing = false, lightTheme = false;
let showWingCp = true, showMesh = true, showCurtain = true, showAirframe = true, showVectors = true;
let showVortex = true, showWakeX = true, showQCore = !!C3, showPlanXZ = false;
let showSlice = true, showSliceVec = false, showStream = false, showParts = false;
let pendingPng = false, contextLost = false, dirty = true, rafId = 0, lastAnimTs = 0;

// 0-Alloc 4x4 Ters Matris (3B Fare Probu için)
const mInvMVP = new Float32Array(16);
function invertMat4(out, m) {{
  const a00=m[0],a01=m[1],a02=m[2],a03=m[3],a10=m[4],a11=m[5],a12=m[6],a13=m[7];
  const a20=m[8],a21=m[9],a22=m[10],a23=m[11],a30=m[12],a31=m[13],a32=m[14],a33=m[15];
  const b00=a00*a11-a01*a10,b01=a00*a12-a02*a10,b02=a00*a13-a03*a10,b03=a01*a12-a02*a11;
  const b04=a01*a13-a03*a11,b05=a02*a13-a03*a12,b06=a20*a31-a21*a30,b07=a20*a32-a22*a30;
  const b08=a20*a33-a23*a30,b09=a21*a32-a22*a31,b10=a21*a33-a23*a31,b11=a22*a33-a23*a32;
  let det = b00*b11-b01*b10+b02*b09+b03*b08-b04*b07+b05*b06;
  if (Math.abs(det) < 1e-12) return false;
  det = 1.0 / det;
  out[0]=(a11*b11-a12*b10+a13*b09)*det; out[1]=(a02*b10-a01*b11-a03*b09)*det;
  out[2]=(a31*b05-a32*b04+a33*b03)*det; out[3]=(a22*b04-a21*b05-a23*b03)*det;
  out[4]=(a12*b08-a10*b11-a13*b07)*det; out[5]=(a00*b11-a02*b08+a03*b07)*det;
  out[6]=(a32*b02-a30*b05-a33*b01)*det; out[7]=(a20*b05-a22*b02+a23*b01)*det;
  out[8]=(a10*b10-a11*b08+a13*b06)*det; out[9]=(a01*b08-a00*b10-a03*b06)*det;
  out[10]=(a30*b04-a31*b02+a33*b00)*det; out[11]=(a21*b02-a20*b04-a23*b00)*det;
  out[12]=(a11*b07-a10*b09-a12*b06)*det; out[13]=(a00*b09-a01*b07+a02*b06)*det;
  out[14]=(a31*b01-a30*b03-a32*b00)*det; out[15]=(a20*b03-a21*b01+a22*b00)*det;
  return true;
}}

const lblEls = {{}};
lblAnchors.forEach(a => {{ const el = document.getElementById(a.id); if (el) {{ el.textContent = a.text; lblEls[a.id] = el; }} }});
function updateProjectedLabels() {{
  const w = canvas.width, h = canvas.height;
  for (let i = 0; i < lblAnchors.length; i++) {{
    const a = lblAnchors[i], el = lblEls[a.id];
    if (!el) continue;
    if (!showVectors) {{ el.style.display = "none"; continue; }}
    const p = a.pos;
    const cx = mMVP[0]*p[0] + mMVP[4]*p[1] + mMVP[8]*p[2] + mMVP[12];
    const cy = mMVP[1]*p[0] + mMVP[5]*p[1] + mMVP[9]*p[2] + mMVP[13];
    const cw = mMVP[3]*p[0] + mMVP[7]*p[1] + mMVP[11]*p[2] + mMVP[15];
    if (cw <= 0.05) {{ el.style.display = "none"; continue; }}
    const sx = (cx / cw * 0.5 + 0.5) * w, sy = (-cy / cw * 0.5 + 0.5) * h;
    if (sx < 220 || sx > w - 340 || sy < 48 || sy > h - 65) {{ el.style.display = "none"; continue; }}
    el.style.display = "block";
    el.style.left = sx.toFixed(1) + "px";
    el.style.top = sy.toFixed(1) + "px";
  }}
}}

const invVel = 1.0 / D.velocity_ms, invVmax = 1.0 / streamGeom.vmax;
function stepParticles(advance) {{
  for (let i = 0; i < NUM_PARTS; i++) {{
    const i3 = i * 3, i7 = i * 7;
    let gx = parts[i3], gy = parts[i3+1], z = parts[i3+2];
    const ix = gx | 0, iy = gy | 0;
    if (ix < 1 || iy < 1 || ix >= nx - 2 || iy >= ny - 2 || solidArr[iy*nx+ix]) {{
      resetPart(i, false); gx = parts[i3]; gy = parts[i3+1]; z = parts[i3+2];
    }}
    const ux = sampleField(uxArr, gx, gy), uy = sampleField(uyArr, gx, gy), sp = Math.hypot(ux, uy);
    if (advance) {{
      gx += ux * invVel * 1.4; gy += uy * invVel * 1.4;
      if (gx >= nx - 2 || gy <= 1 || gy >= ny - 2) {{ resetPart(i, false); gx = parts[i3]; gy = parts[i3+1]; z = parts[i3+2]; }}
      else {{ parts[i3] = gx; parts[i3+1] = gy; }}
    }}
    partInterleaved[i7]   = (gx * invNx1 - 0.42) * worldW;
    partInterleaved[i7+1] = (gy * invNy1 - 0.50) * worldH;
    partInterleaved[i7+2] = z;
    writeRampTo(partInterleaved, i7 + 3, sp * invVmax, VIRIDIS);
    partInterleaved[i7+6] = 0.92;
  }}
  gl.bindBuffer(gl.ARRAY_BUFFER, partBuf);
  gl.bufferSubData(gl.ARRAY_BUFFER, 0, partInterleaved);
}}
stepParticles(false);

function renderOnce() {{
  if (contextLost) return;
  if (lightTheme) gl.clearColor(0.86, 0.89, 0.93, 1.0);
  else gl.clearColor(0.047, 0.071, 0.125, 1.0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

  const cosP = Math.cos(camPitch);
  eyeVec[0] = tx + camDist * cosP * Math.sin(camYaw);
  eyeVec[1] = ty + camDist * Math.sin(camPitch);
  eyeVec[2] = tz + camDist * cosP * Math.cos(camYaw);

  writePersp(mProj, Math.PI / 4.2, canvas.width / canvas.height, 0.05, 30.0);
  writeLookAt(mView, eyeVec[0], eyeVec[1], eyeVec[2], tx, ty, tz);
  writeMul(mMVP, mProj, mView);
  invertMat4(mInvMVP, mMVP);

  // 1. Zemin Izgarası & Yumuşak Zemin Gölgesi
  gl.useProgram(progLine);
  gl.uniformMatrix4fv(locLine.uMVP, false, mMVP);
  gl.uniform1f(locLine.uIsPoint, 0.0);
  gl.uniform1f(locLine.uPointSize, 1.0);
  gl.uniform1f(locLine.uZShift, 0.0);
  gl.bindVertexArray(gridGeom.vao);
  gl.drawArrays(gl.LINES, 0, gridGeom.count);

  // 2. Opak 3D Meshler (Kanat + Gövde/Kuyruk + 3D Kuvvet Okları + 3D Biot-Savart Girdap Tüpleri)
  gl.useProgram(progMesh);
  gl.uniformMatrix4fv(locMesh.uMVP, false, mMVP);
  gl.uniform3fv(locMesh.uCamPos, eyeVec);
  gl.uniform1f(locMesh.uAlpha, 0.28);
  gl.uniform1f(locMesh.uUseCp, 1.0);
  gl.bindVertexArray(shadowGeom.vao);
  gl.drawArrays(gl.TRIANGLES, 0, shadowGeom.count);

  gl.uniform1f(locMesh.uAlpha, 1.0);
  gl.uniform1f(locMesh.uUseCp, showWingCp ? 1.0 : 0.0);
  gl.bindVertexArray(wmPack.wing.vao);
  gl.drawArrays(gl.TRIANGLES, 0, wmPack.wing.count);

  if (showAirframe) {{
    gl.uniform1f(locMesh.uUseCp, 1.0);
    gl.bindVertexArray(airframeGeom.vao);
    gl.drawArrays(gl.TRIANGLES, 0, airframeGeom.count);
  }}
  if (showVectors) {{
    gl.uniform1f(locMesh.uUseCp, 1.0);
    gl.bindVertexArray(vecGeom.vao);
    gl.drawArrays(gl.TRIANGLES, 0, vecGeom.count);
  }}
  if (showVortex && vortexGeom.count > 0) {{
    gl.uniform1f(locMesh.uUseCp, 1.0);
    gl.uniform1f(locMesh.uAlpha, 0.92);
    gl.bindVertexArray(vortexGeom.vao);
    gl.drawArrays(gl.TRIANGLES, 0, vortexGeom.count);
  }}

  // 3. 3D VLM Panel Tel Kafesi + Kesit Çerçeveleri + Akım Çizgileri
  gl.useProgram(progLine);
  gl.uniformMatrix4fv(locLine.uMVP, false, mMVP);
  gl.uniform1f(locLine.uIsPoint, 0.0);
  gl.uniform1f(locLine.uZShift, 0.0);
  if (showMesh) {{ gl.bindVertexArray(wmPack.mesh.vao); gl.drawArrays(gl.LINES, 0, wmPack.mesh.count); }}
  if (showStream) {{ gl.bindVertexArray(streamGeom.vao); gl.drawArrays(gl.LINES, 0, streamGeom.count); }}
  if (showWakeX && wakeXPack) {{ gl.bindVertexArray(wakeXPack.frame.vao); gl.drawArrays(gl.LINES, 0, wakeXPack.frame.count); }}
  if (showSlice) {{
    gl.uniform1f(locLine.uZShift, currentSliceZ);
    gl.bindVertexArray(sliceFrameGeom.vao); gl.drawArrays(gl.LINES, 0, sliceFrameGeom.count);
    if (showSliceVec) {{ gl.bindVertexArray(sliceVecGeom.vao); gl.drawArrays(gl.LINES, 0, sliceVecGeom.count); }}
    gl.uniform1f(locLine.uZShift, 0.0);
  }}
  if (showCurtain) {{ gl.bindVertexArray(curtainPack.outline.vao); gl.drawArrays(gl.LINES, 0, curtainPack.outline.count); }}
  if (showParts) {{
    gl.uniform1f(locLine.uIsPoint, 1.0); gl.uniform1f(locLine.uPointSize, 4.0);
    gl.bindVertexArray(partVao); gl.drawArrays(gl.POINTS, 0, NUM_PARTS);
  }}

  // 4. Yarı-Saydam Katmanlar (Q-Kriteri Çekirdek + 3D Taşıma Perdesi + Adaptif Kesit Düzlemleri)
  gl.depthMask(false);
  if (showQCore && qCoreGeom.count > 0) {{
    gl.useProgram(progMesh);
    gl.uniformMatrix4fv(locMesh.uMVP, false, mMVP);
    gl.uniform3fv(locMesh.uCamPos, eyeVec);
    gl.uniform1f(locMesh.uUseCp, 1.0);
    gl.uniform1f(locMesh.uAlpha, 0.62);
    gl.bindVertexArray(qCoreGeom.vao);
    gl.drawArrays(gl.TRIANGLES, 0, qCoreGeom.count);
  }}
  if (showCurtain) {{
    gl.useProgram(progMesh);
    gl.uniformMatrix4fv(locMesh.uMVP, false, mMVP);
    gl.uniform3fv(locMesh.uCamPos, eyeVec);
    gl.uniform1f(locMesh.uUseCp, 1.0);
    gl.uniform1f(locMesh.uAlpha, 0.24);
    gl.bindVertexArray(curtainPack.curtain.vao);
    gl.drawArrays(gl.TRIANGLES, 0, curtainPack.curtain.count);
  }}
  if (showPlanXZ && planXZPack) {{
    gl.useProgram(progSlice);
    gl.uniformMatrix4fv(locSlice.uMVP, false, mMVP);
    gl.uniform1f(locSlice.uAlpha, sliceAlpha);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, planXZPack.tex);
    gl.uniform1i(locSlice.uTex, 0);
    gl.bindVertexArray(planXZPack.vao);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }}
  if (showSlice) {{
    gl.useProgram(progSlice);
    gl.uniformMatrix4fv(locSlice.uMVP, false, mMVP);
    gl.uniform1f(locSlice.uAlpha, sliceAlpha);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, sliceTex);
    gl.uniform1i(locSlice.uTex, 0);
    gl.bindVertexArray(sliceVao);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }}
  if (showWakeX && wakeXPack) {{
    gl.useProgram(progSlice);
    gl.uniformMatrix4fv(locSlice.uMVP, false, mMVP);
    gl.uniform1f(locSlice.uAlpha, 0.88);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, wakeXPack.tex);
    gl.uniform1i(locSlice.uTex, 0);
    gl.bindVertexArray(wakeXPack.vao);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }}
  gl.depthMask(true);
  updateProjectedLabels();

  if (pendingPng) {{
    pendingPng = false;
    const a = document.createElement("a");
    a.download = `citadel_3d_aero_${{D.airfoil_code.replace(/\\s+/g,"_")}}_aoa${{D.aoa_deg}}.png`;
    a.href = canvas.toDataURL("image/png"); a.click();
  }}
}}

function scheduleRender() {{ dirty = true; if (!rafId) rafId = requestAnimationFrame(tick); }}
function tick(ts) {{
  rafId = 0;
  if (contextLost || document.hidden) return;
  if (playing && showParts && ts - lastAnimTs >= 40) {{ lastAnimTs = ts; stepParticles(true); dirty = true; }}
  if (dirty) {{ dirty = false; renderOnce(); }}
  if (playing && showParts) rafId = requestAnimationFrame(tick);
}}

function resize() {{
  const w = Math.max(1, window.innerWidth | 0), h = Math.max(1, window.innerHeight | 0);
  if (canvas.width !== w || canvas.height !== h) {{ canvas.width = w; canvas.height = h; }}
  gl.viewport(0, 0, w, h); scheduleRender();
}}
window.addEventListener("resize", resize);
canvas.addEventListener("webglcontextlost", e => {{ e.preventDefault(); contextLost = true; }});
canvas.addEventListener("webglcontextrestored", () => {{ contextLost = false; scheduleRender(); }});
canvas.addEventListener("contextmenu", e => e.preventDefault());
canvas.addEventListener("mousedown", e => {{ dragMode = (e.button === 2 || e.shiftKey) ? "pan" : "orbit"; lastX = e.clientX; lastY = e.clientY; }});
window.addEventListener("mouseup", () => {{ dragMode = null; }});
const probeEl = document.getElementById("probeBox");
function unproject(ndcX, ndcY, ndcZ) {{
  const x = mInvMVP[0]*ndcX + mInvMVP[4]*ndcY + mInvMVP[8]*ndcZ + mInvMVP[12];
  const y = mInvMVP[1]*ndcX + mInvMVP[5]*ndcY + mInvMVP[9]*ndcZ + mInvMVP[13];
  const z = mInvMVP[2]*ndcX + mInvMVP[6]*ndcY + mInvMVP[10]*ndcZ + mInvMVP[14];
  const w = mInvMVP[3]*ndcX + mInvMVP[7]*ndcY + mInvMVP[11]*ndcZ + mInvMVP[15] || 1;
  return [x/w, y/w, z/w];
}}
window.addEventListener("mousemove", e => {{
  if (dragMode) {{
    const dx = e.clientX - lastX, dy = e.clientY - lastY; lastX = e.clientX; lastY = e.clientY;
    if (dragMode === "orbit") {{ camYaw -= dx * 0.0065; camPitch = Math.max(-1.45, Math.min(1.45, camPitch + dy * 0.0065)); }}
    else {{ const s = camDist * 0.0014; tx -= Math.cos(camYaw)*dx*s; tz -= Math.sin(camYaw)*dx*s; ty += dy*s; }}
    scheduleRender();
    return;
  }}
  if (!showSlice || e.target !== canvas) return;
  const ndcX = (e.clientX / canvas.width) * 2 - 1, ndcY = 1 - (e.clientY / canvas.height) * 2;
  const p0 = unproject(ndcX, ndcY, -1), p1 = unproject(ndcX, ndcY, 1);
  const dz = p1[2] - p0[2];
  if (Math.abs(dz) < 1e-6) return;
  const t = (currentSliceZ - p0[2]) / dz;
  if (t <= 0) return;
  const wx = p0[0] + t * (p1[0] - p0[0]), wy = p0[1] + t * (p1[1] - p0[1]);
  const gx = (wx / worldW + 0.42) * (nx - 1), gy = (wy / worldH + 0.50) * (ny - 1);
  if (gx >= 1 && gx < nx - 2 && gy >= 1 && gy < ny - 2) {{
    if (solidArr[(gy|0)*nx + (gx|0)]) {{
      probeEl.innerHTML = `Prob: <b>Katı Kanat Profili</b> (Z=${{(currentSliceZ/(wingSpan3D*0.5)*100).toFixed(0)}}%)`;
    }} else {{
      const sp = sampleField(spArr, gx, gy), cp = sampleField(D.cp, gx, gy), wv = sampleField(D.vorticity_1_s, gx, gy);
      const xc = (wx - (pivotW[0] - 0.25*chord3D)) / chord3D;
      probeEl.innerHTML = `x/c=<b>${{xc.toFixed(2)}}</b> · |u|=<b>${{sp.toFixed(1)}}</b> m/s · Cp=<b>${{cp.toFixed(2)}}</b> · ω=<b>${{wv.toFixed(0)}}</b>`;
    }}
  }}
}});
canvas.addEventListener("wheel", e => {{ e.preventDefault(); camDist = Math.max(0.75, Math.min(8.5, camDist * (1 + e.deltaY * 0.001))); scheduleRender(); }}, {{ passive: false }});

document.querySelectorAll("button[data-mode]").forEach(b => b.addEventListener("click", () => {{
  document.querySelectorAll("button[data-mode]").forEach(x => x.classList.remove("active"));
  b.classList.add("active"); mode = b.dataset.mode; updateSliceTexture(); scheduleRender();
}}));
document.querySelectorAll("button[data-cam]").forEach(b => b.addEventListener("click", () => {{
  tx = 0.14; ty = 0.02; tz = 0;
  if (b.dataset.cam === "iso") {{ camYaw = 0.68; camPitch = 0.36; camDist = 3.55; }}
  if (b.dataset.cam === "side") {{ camYaw = 0.0; camPitch = 0.0; camDist = 2.65; }}
  if (b.dataset.cam === "top") {{ camYaw = 0.0; camPitch = 1.44; camDist = 3.35; }}
  if (b.dataset.cam === "front") {{ camYaw = -1.57; camPitch = 0.14; camDist = 2.85; }}
  scheduleRender();
}}));
document.getElementById("btnToggleLeft").addEventListener("click", e => {{
  document.getElementById("panelLeft").classList.toggle("collapsed"); e.target.classList.toggle("active");
}});
document.getElementById("btnToggleRight").addEventListener("click", e => {{
  document.getElementById("panelRight").classList.toggle("collapsed"); e.target.classList.toggle("active");
}});
document.getElementById("btnTheme").addEventListener("click", e => {{
  lightTheme = !lightTheme;
  document.documentElement.setAttribute("data-theme", lightTheme ? "light" : "dark");
  e.target.textContent = lightTheme ? "Koyu Stüdyo" : "Aydınlık CAD";
  scheduleRender();
}});

const bindChk = (id, fn) => document.getElementById(id).addEventListener("change", e => {{ fn(e.target.checked); scheduleRender(); }});
bindChk("chkWingCp", v => showWingCp = v);
bindChk("chkMesh", v => showMesh = v);
bindChk("chkCurtain", v => showCurtain = v);
bindChk("chkVortex", v => showVortex = v);
bindChk("chkWakeX", v => showWakeX = v);
bindChk("chkQCore", v => showQCore = v);
bindChk("chkPlanXZ", v => showPlanXZ = v);
bindChk("chkAirframe", v => showAirframe = v);
bindChk("chkVectors", v => showVectors = v);
bindChk("chkSlice", v => showSlice = v);
bindChk("chkSliceVec", v => showSliceVec = v);
bindChk("chkStream", v => showStream = v);
bindChk("chkParticles", v => showParts = v);

document.getElementById("rngSlice").addEventListener("input", e => {{
  const pct = Number(e.target.value);
  document.getElementById("sliceVal").textContent = `${{pct}}%` + (pct === 0 ? " (Kök)" : "");
  updateSlicePlane((pct / 100) * wingSpan3D * 0.5);
  scheduleRender();
}});
document.getElementById("rngAlpha").addEventListener("input", e => {{
  const pct = Number(e.target.value);
  document.getElementById("alphaVal").textContent = `${{pct}}%`;
  sliceAlpha = pct / 100;
  scheduleRender();
}});
document.getElementById("btnPlay").addEventListener("click", e => {{
  playing = !playing;
  if (playing && !showParts) {{ showParts = true; document.getElementById("chkParticles").checked = true; }}
  e.target.textContent = playing ? "Duraklat" : "Akışı Oynat";
  scheduleRender();
}});
document.getElementById("btnPng").addEventListener("click", () => {{ pendingPng = true; scheduleRender(); }});

// --- TASARIM PARAMETRE FORMU & CANLI RUST SUNUCU BAĞLANTISI (kmath flow --serve) ---
const afDigits = String(D.airfoil_code || "2412").replace(/[^0-9]/g, "") || "2412";
const flds = {{
  airfoil: document.getElementById("inpAirfoil"),
  aoa: document.getElementById("inpAoa"),
  velocity: document.getElementById("inpVel"),
  chord: document.getElementById("inpChord"),
  span: document.getElementById("inpSpan"),
  altitude: document.getElementById("inpAlt"),
  mass: document.getElementById("inpMass"),
  battery_wh: document.getElementById("inpBat"),
  taper: document.getElementById("inpTaper"),
  washout: document.getElementById("inpWash"),
  load_factor: document.getElementById("inpG"),
  spar_material: document.getElementById("inpMat"),
  cfd3d: document.getElementById("inpCfd3d"),
}};
flds.airfoil.value = afDigits;
flds.aoa.value = Number(D.aoa_deg || 6).toFixed(1);
flds.velocity.value = Number(D.velocity_ms || 20).toFixed(1);
flds.chord.value = Number(D.chord_m || 0.25).toFixed(2);
flds.span.value = Number(D.span_m || 1.8).toFixed(2);
flds.altitude.value = Math.round(D.altitude_m || 500);
flds.mass.value = Number(U.mass_kg || 4.5).toFixed(1);
flds.battery_wh.value = Math.round(U.battery_wh || 222);
flds.taper.value = Number(U.taper_ratio || 0.75).toFixed(2);
flds.washout.value = Number(U.washout_deg ?? -2.0).toFixed(1);
flds.load_factor.value = Number(U.load_factor_g || 3.8).toFixed(1);
if (U.spar_material_id) flds.spar_material.value = U.spar_material_id;
flds.cfd3d.checked = !!C3;

const PRESETS = {{
  tactical: {{ airfoil:"2412", aoa:6.0, velocity:20, chord:0.25, span:1.8, altitude:500, mass:4.5, battery_wh:222, taper:0.75, washout:-2.0, load_factor:3.8, spar_material:"mat_toray_t300_epoxy_cfrp" }},
  recon:    {{ airfoil:"4415", aoa:5.5, velocity:19, chord:0.28, span:2.6, altitude:1200, mass:6.5, battery_wh:444, taper:0.65, washout:-2.5, load_factor:3.5, spar_material:"mat_toray_t300_epoxy_cfrp" }},
  fast:     {{ airfoil:"0012", aoa:4.0, velocity:34, chord:0.22, span:1.2, altitude:300, mass:2.5, battery_wh:148, taper:0.60, washout:-1.0, load_factor:6.0, spar_material:"mat_al_7075_t6" }},
  glider:   {{ airfoil:"2412", aoa:6.5, velocity:14, chord:0.20, span:2.2, altitude:400, mass:1.8, battery_wh:111, taper:0.70, washout:-2.0, load_factor:3.0, spar_material:"mat_balsa_medium" }},
}};
const readDesignPayload = () => ({{
  airfoil: flds.airfoil.value.replace(/[^0-9]/g, "") || "2412",
  aoa: parseFloat(flds.aoa.value) || 6.0,
  velocity: parseFloat(flds.velocity.value) || 20.0,
  chord: parseFloat(flds.chord.value) || 0.25,
  span: parseFloat(flds.span.value) || 1.8,
  altitude: parseFloat(flds.altitude.value) || 500.0,
  mass: parseFloat(flds.mass.value) || 4.5,
  battery_wh: parseFloat(flds.battery_wh.value) || 222.0,
  taper: parseFloat(flds.taper.value) || 0.75,
  washout: parseFloat(flds.washout.value) || -2.0,
  load_factor: parseFloat(flds.load_factor.value) || 3.8,
  spar_material: flds.spar_material.value || "mat_toray_t300_epoxy_cfrp",
  cfd3d: !!flds.cfd3d.checked,
}});
const updateCliPreview = () => {{
  const p = readDesignPayload();
  const cmd = `python kmath.py flow --airfoil ${{p.airfoil}} --aoa ${{p.aoa}} --velocity ${{p.velocity}} --chord ${{p.chord}} --span ${{p.span}} --altitude ${{p.altitude}} --mass ${{p.mass}} --battery-wh ${{p.battery_wh}} --taper ${{p.taper}} --washout ${{p.washout}} --load-factor ${{p.load_factor}} --spar-material ${{p.spar_material}}${{p.cfd3d ? "" : " --no-cfd3d"}}`;
  document.getElementById("cliPreview").textContent = cmd;
  return cmd;
}};
Object.values(flds).forEach(el => el.addEventListener("input", updateCliPreview));
document.getElementById("selPreset").addEventListener("change", e => {{
  const pr = PRESETS[e.target.value];
  if (!pr) return;
  Object.entries(pr).forEach(([k, v]) => {{ if (flds[k]) flds[k].value = v; }});
  updateCliPreview();
}});
updateCliPreview();

const btnSolve = document.getElementById("btnSolveLive");
const solveMsg = document.getElementById("solveMsg");
if (LIVE_MODE) {{
  document.getElementById("liveDownloads").style.display = "grid";
  btnSolve.addEventListener("click", async () => {{
    btnSolve.disabled = true;
    solveMsg.style.color = "var(--accent)";
    solveMsg.textContent = "Rust çekirdeği çözüyor (XFOIL + 3B VLM + D3Q19)...";
    try {{
      const resp = await fetch("/api/solve", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify(readDesignPayload()),
      }});
      const js = await resp.json();
      if (!resp.ok || js.status !== "ok") throw new Error(js.message || "Çözüm hatası");
      solveMsg.style.color = "var(--ok)";
      solveMsg.textContent = `Tamamlandı (${{(js.elapsed_ms/1000).toFixed(2)}} sn). 3B sahne yenileniyor...`;
      window.location.reload();
    }} catch (err) {{
      solveMsg.style.color = "#f87171";
      solveMsg.textContent = "Hata: " + err.message;
      btnSolve.disabled = false;
    }}
  }});
}} else {{
  btnSolve.style.display = "none";
  document.getElementById("offlineCliWrap").style.display = "block";
  document.getElementById("btnCopyCli").addEventListener("click", async () => {{
    const cmd = updateCliPreview();
    try {{ await navigator.clipboard.writeText(cmd); solveMsg.textContent = "Komut panoya kopyalandı."; }}
    catch (_) {{ solveMsg.textContent = "Komutu yukarıdaki kutudan seçip kopyalayabilirsiniz."; }}
  }});
}}

function cleanup() {{
  if (rafId) cancelAnimationFrame(rafId);
  gpuBuffers.forEach(b => gl.deleteBuffer(b));
  gpuVaos.forEach(v => gl.deleteVertexArray(v));
  gpuTextures.forEach(t => gl.deleteTexture(t));
  gpuPrograms.forEach(p => gl.deleteProgram(p));
}}
window.addEventListener("pagehide", cleanup);
window.addEventListener("beforeunload", cleanup);

resize();
}})();
</script>
</body>
</html>
"""
