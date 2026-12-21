<!-- SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial -->
<!-- Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md). -->

# MATEMATİK ÇEKİRDEĞİ (`citadel_math_core` / `kmath-mcp`) — MÜHENDİSLİK YOL HARİTASI

> **Güncel Durum (`v0.2.3` — `main`):** Bu belge, ilk Faz 0 (20 yasa) taslağının yerini alan güncel yol haritasıdır. Planlanan ilk 7 fazın tamamı uygulanmış ve doğrulanmıştır; güncel kullanım, kurulum ve canlı benchmark tabloları için [`README.md`](../README.md), sürüm geçmişi için [`CHANGELOG.md`](../CHANGELOG.md) belgelerine bakın.
>
> **Vizyon:** Yapay zekâ ajanlarının ve mühendislerin fiziksel/mühendislik hesaplarında **birim ölçek hatası (`kN` vs `N`), düşürülmüş tekillik (`x != 1`), kayan nokta yuvarlama sapması ve rejim ihlali** yaşamamasını sağlayan; saf Rust (`#![forbid(unsafe_code)]`) çekirdekli, çevrimdışı ve deterministik doğrulama katmanı.

---

## Mevcut Doğrulanmış Temel (`v0.2.3`)

| Metrik | Doğrulanmış Değer (`main`) |
| :--- | :--- |
| **Kanonik Fizik Yasaları** | **381** yasa (`40` disiplin, `%100` altın sayısal çapa, her biri `≥3` kaynak) |
| **SSOT Ontoloji & Sabitler** | **658** tekil sembol (`7/7` SI ekseni: `M, L, T, I, Θ, N, J`) + **355** NIST CODATA 2022 / IAU sabiti |
| **Sertifikalı Malzemeler** | **88** malzeme (`17` Ashby kategorisi, aralık & kırılma modu, `≥3` kaynak) |
| **MCP Araçları & Profiller** | **16** araç (`KMATH_PROFILE=core\|physics\|aerospace\|all`; `core` 5 araçta **%69.0** şema tasarrufu) |
| **MCP Şema & Kalite** | **MCP `ToolAnnotations`** aktif (`readOnlyHint`, `idempotentHint`, `destructiveHint=false`, `openWorldHint=false`); Glama TDQS **`A` (`4.5/5`, 16/16 araç)** |
| **Güvenlik & Otomatik Testler** | `#![forbid(unsafe_code)]`, `0 eval()` (`11/11` RCE reddi), **33** öz-denetim kapısı (`13` Python + `20` Rust), **99** Rust testi, **45** Python testi |
| **İHA Aero & 3B CFD Süiti** | `kmath flow` / `kmath_flow_sim`: 72-panel Panel+BL, 48-panel 3B VLM, QPROP BEMT, 2B D2Q9 + 3B D3Q19 TRT-LBM (`129k` voksel), `.stl`/`.vtk` & yerel WebGL2 stüdyosu |
| **Ölçüm & Yönetişim** | `scripts/bench_mcp.py` (`p50`/`p95`/`p99`), `glama.json`, `.github/dependabot.yml`, SPDX çift lisans başlıkları, dengeli `robots.txt` + AB TDM çekincesi |

---

## Tamamlanan Fazlar Özeti (`v0.1.0` → `v0.2.3`)

| Faz | Durum | Çıktı ve Modüller |
| :--- | :---: | :--- |
| **Faz 0 — Çekirdek İskelet** | Tamamlandı | $\mathbb{Z}^7$ AST boyut kalkanı (`dimensions.py`, `dimensions.rs`), `checked_i64` `PolyZ` / `GuardedPoly` (`proof_kernel.rs`), AND-OR hipergraf (`graph.rs`), 2D RK4 + Von Mises + Sutton-Graves. |
| **Faz 1 — SSOT & Ölçekli SI Birim Kalkanı** | Tamamlandı | Tekil JSON kaynağı (`canonical_laws.json`, `materials.json`, `ONTOLOGY.json`), `ScaledUnit` (`kN` vs `N` 1000× ölçek tespiti), `DomainBounds` rejim kalkanı (`kmath_regime_check`). |
| **Faz 2 — Kapalı Döngü Ters Tasarım & Pareto** | Tamamlandı | `designer.rs` (`6,912` aday taraması), NASA SP-8007 burkulma + PICA-X ablatif TPS (`materials.rs`), kesin Pareto Skyline + NSGA-II kalabalık mesafesi + 2B hiperhacim (`pareto.rs`). |
| **Faz 3 — Çok Değişkenli Cebir, Aralık & RK4(5)** | Tamamlandı | `MultiPolyZ` (`grevlex`), IEEE 1788-2015 dışa yuvarlamalı `Interval64` + `Dual64` (`interval.rs`, `25k+` `BigInt` ikili + `80`-basamak `Decimal` kahini), adaptif Dormand-Prince RK4(5), `VerifiedCodegen` (`codegen.rs`). |
| **Faz 4 — Dikey Kütüphaneler & Astrodinamik** | Tamamlandı | `20 → 381` kanonik yasa, `8 → 88` malzeme, USSA-1976 7-katmanlı atmosfer, WGS84 $J_2$ pertürbasyon ve evrensel-değişkenli Lambert çözücüsü (`astrodynamics.rs`), 4-katmanlı epistemik denetim (`epistemic_audit.rs`). |
| **Faz 5 — Çevrimdışı MCP & Paketleme** | Tamamlandı | Zero-`eval` AST güvenlikli `kmath_mcp.py`, `resolve_rust_bin()`, Python `.whl`/`.tar.gz`, güçlendirilmiş non-root GHCR/Docker (`--network=none`), `AGPL-3.0-only` + Ticari çift lisans. |
| **Faz 6 — 3B İHA Aerodinamik & Hacimsel CFD** | Tamamlandı | `panel_bl.rs`, `vlm3d.rs`, `propulsion.rs`, `flow.rs`, `cfd3d.rs`, yerel 3B WebGL2 stüdyosu (`kmath flow --serve`) ve 16. araç `kmath_flow_sim`. |
| **Faz 7 (`v0.2.3`) — Ajan Ergonomisi & Dağıtım** | Tamamlandı | `KMATH_PROFILE=core\|physics\|aerospace\|all` (**-%69** token), tüm 16 araçta `ToolAnnotations` + İngilizce yönlendirme dokstrings, `scripts/bench_mcp.py`, Önce/Sonra oturum logu, `AGPL`/`Ticari` tablosu, `glama.json`, Dependabot, SPDX başlıkları ve AB TDM opt-out. |

---

## Sıradaki Mühendislik Yol Haritası (`v0.3.0` → `v1.0.0`)

### Faz 8 (`v0.3.0`) — Paket Ekosistemi & Platform Kapsamı
- **PyPI yayını (`kmath-mcp`):** GitHub Actions OIDC Trusted Publisher ile `pip install kmath-mcp` / `uvx kmath-mcp` akışının tek komuta inmesi.
- **Bağımsız Rust crate'i (`crates.io`):** `dimensions + interval` çekirdeğinin ağır veri/Python katmanı olmadan gömülü ve bilimsel Rust projelerine (`citadel-units` / `citadel_math_core`) sunulması.
- **Official MCP Registry:** `server.json` manifest'i ile `registry.modelcontextprotocol.io` yayını.
- **macOS Apple Silicon (`aarch64-apple-darwin`) ikilisi:** Release matrisine Linux ve Windows yanına native macOS arm64 binary eklenmesi.
- **Çapraz-platform benchmark:** `scripts/bench_mcp.py` sonuçlarının CI üzerinden Linux ve Windows için karşılaştırmalı yayımlanması.

### Faz 9 (`v0.4.0`) — Kapsam Genişlemesi (Sıfır-Taviz Epistemik Kapıyla)
- **Genel birim dönüştürme aracı (`kmath_convert_unit`):** SI + Imperial/havacılık (`psi`, `lbf`, `ft`, `kn`, `slug`) dönüşümlerinin boyut doğrulamalı tek araçta toplanması.
- **Yeni dikey yasa kümeleri:** Kontrol teorisi (PID/Bode/kararlılık marjları), ısı değiştiriciler (NTU-ε / LMTD) ve elektrik güç/batarya paketleri.
- **Vektör/matris boyutsal doğrulama:** Çok boyutlu niceliklerde birim/ölçek tutarlılığı.
- *Zorunlu Kapı:* Eklenen her yasa/malzeme mevcut **`%100` altın sayısal çapa + `≥3` bağımsız kaynak + `Dual64` Jakobyen** denetiminden sıfır hatayla geçmeden `main`'e giremez.

### Faz 10 (`v1.0.0`) — Kalıcı İşçi Modu & Kararlı Sözleşme
- **Opsiyonel kalıcı JSON-RPC Rust worker modu:** Varsayılan ephemeral `shell=False` izolasyonunu koruyarak, yoğun ajan döngülerinde Windows/Linux alt süreç başlatma maliyetini (`~11–19 ms`) `< 1 ms` bandına indiren opsiyonel stdio worker.
- **Kararlı SemVer MCP/JSON sözleşmesi:** Tüm 16+ aracın girdi/çıktı şemaları için geriye dönük uyumluluk garantisi ve altın şema testleri.
- **Kurumsal genişletme paketleri:** Kapalı SaaS / savunma ortamları için isteğe bağlı özel alan yasa paketleri ve SLA ([`COMMERCIAL_LICENSE.md`](../COMMERCIAL_LICENSE.md)).

---

## Değişmez Mühendislik İlkeleri ([`AGENTS.md`](../AGENTS.md))
- **Sıfır `unsafe` & Sıfır `eval`:** Rust çekirdeğinde `#![forbid(unsafe_code)]`; kullanıcı/LLM girdilerinde yalnızca beyaz-listeli AST ayrıştırıcı.
- **Dürüst Fiziksel Sınırlar:** Citadel-Math bir **ön-eleme ve LLM güvenlik filtresidir**; sertifikalı 3B FEA/CFD onayının (`ANSYS`, `OpenFOAM`, `GMAT`) veya etkileşimli teorem ispatlayıcıların (`Lean 4`, `Coq`) yerine geçtiğini iddia etmez.
- **Kanonik Doğrulama:** Yeni özellikler ilgili birim testi + `kmath audit` + `kmath rust audit` + (site değiştiyse) `7/7` web ön-uçuş kapısını geçmeden yayınlanmaz.
