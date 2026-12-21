// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
// Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
// Matematik Çekirdeği — 2D D2Q9 Lattice Boltzmann (LBM-LES) İHA Kanat Profili Akış Çözücüsü
//
// AGENTS.md Değişmez 1 (Z^7 Boyutsal Kalkan), Değişmez 2 (Korunum Yasaları & Ma < 0.3),
// Değişmez 4 (Sayısal Gerçeklik & Kararlılık Sınırları) ve Değişmez 5 (Dürüstlük / Sıfır Halüsinasyon)
// uyarınca #![forbid(unsafe_code)] saf Rust ile inşa edilmiştir.

use crate::cfd3d::{Cfd3DConfig, Cfd3DResult, Cfd3DSolver};
use crate::constants::PhysicalConstants;
use crate::dimensions::{check_dimensional_consistency, Dimension};
use crate::materials::MaterialsDatabase;
use crate::panel_bl::{PanelBlResult, PanelBlSolver};
use crate::propulsion::{PropulsionConfig, PropulsionReport, PropulsionSolver};
use crate::simulator::AtmosphereModel;
use crate::vlm3d::{Vlm3DConfig, Vlm3DReport, Vlm3DSolver};
use serde::{Deserialize, Serialize};

/// D2Q9 ayrık hız yönleri (x, y)
const CX: [i32; 9] = [0, 1, 0, -1, 0, 1, -1, -1, 1];
const CY: [i32; 9] = [0, 0, 1, 0, -1, 1, 1, -1, -1];
/// D2Q9 kafes ağırlıkları
const W: [f64; 9] = [
    4.0 / 9.0,
    1.0 / 9.0,
    1.0 / 9.0,
    1.0 / 9.0,
    1.0 / 9.0,
    1.0 / 36.0,
    1.0 / 36.0,
    1.0 / 36.0,
    1.0 / 36.0,
];
/// Bounce-back karşıt yön indeksleri
const OPP: [usize; 9] = [0, 3, 4, 1, 2, 7, 8, 5, 6];

/// NACA 4-haneli kanat profili geometrisi (Abbott & von Doenhoff)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Naca4Airfoil {
    pub code: String,
    /// Maksimum kambur oranı (m = d1 / 100)
    pub max_camber: f64,
    /// Maksimum kambur konumu (p = d2 / 10)
    pub camber_pos: f64,
    /// Maksimum kalınlık oranı (t = d34 / 100)
    pub thickness: f64,
}

impl Naca4Airfoil {
    pub fn parse(code: &str) -> Result<Self, String> {
        let trimmed = code.trim().trim_start_matches("NACA").trim_start_matches("naca").trim();
        if trimmed.len() != 4 || !trimmed.chars().all(|c| c.is_ascii_digit()) {
            return Err(format!(
                "Geçersiz NACA 4-haneli kod: '{}'. Örnekler: '0012', '2412', '4415'.",
                code
            ));
        }
        let bytes = trimmed.as_bytes();
        let d1 = (bytes[0] - b'0') as f64;
        let d2 = (bytes[1] - b'0') as f64;
        let d34 = ((bytes[2] - b'0') as u32 * 10 + (bytes[3] - b'0') as u32) as f64;
        let max_camber = d1 / 100.0;
        let camber_pos = d2 / 10.0;
        let thickness = d34 / 100.0;
        if thickness <= 0.0 || thickness > 0.40 {
            return Err(format!(
                "Fiziksel olmayan kalınlık oranı t={:.2} (0 < t <= 0.40 olmalı).",
                thickness
            ));
        }
        if max_camber > 0.0 && (camber_pos <= 0.0 || camber_pos >= 1.0) {
            return Err(format!(
                "Kamburlu profilde p={:.2} (0 < p < 1) aralığında olmalıdır.",
                camber_pos
            ));
        }
        Ok(Self {
            code: format!("NACA {}", trimmed),
            max_camber,
            camber_pos,
            thickness,
        })
    }

    /// Kapalı firar kenarlı (-0.1036) NACA kalınlık dağılımı y_t(x), x in [0, 1]
    pub fn half_thickness(&self, x: f64) -> f64 {
        let x = x.clamp(0.0, 1.0);
        5.0 * self.thickness
            * (0.2969 * x.sqrt()
                - 0.1260 * x
                - 0.3516 * x * x
                + 0.2843 * x * x * x
                - 0.1036 * x * x * x * x)
    }

    /// Ortalama kambur çizgisi y_c(x) ve eğimi dy_c/dx
    pub fn camber_and_slope(&self, x: f64) -> (f64, f64) {
        let x = x.clamp(0.0, 1.0);
        if self.max_camber == 0.0 || self.camber_pos == 0.0 {
            return (0.0, 0.0);
        }
        let m = self.max_camber;
        let p = self.camber_pos;
        if x < p {
            let yc = (m / (p * p)) * (2.0 * p * x - x * x);
            let dyc = (2.0 * m / (p * p)) * (p - x);
            (yc, dyc)
        } else {
            let one_m_p = 1.0 - p;
            let yc = (m / (one_m_p * one_m_p)) * ((1.0 - 2.0 * p) + 2.0 * p * x - x * x);
            let dyc = (2.0 * m / (one_m_p * one_m_p)) * (p - x);
            (yc, dyc)
        }
    }

    /// (x_local, y_local) normalize [0,1] koordinatının profil içinde olup olmadığını kontrol eder
    pub fn contains_local(&self, x_local: f64, y_local: f64) -> bool {
        if !(0.0..=1.0).contains(&x_local) {
            return false;
        }
        let (yc, dyc) = self.camber_and_slope(x_local);
        let yt = self.half_thickness(x_local);
        // Normal projeksiyon düzeltmesi: cos(theta) = 1 / sqrt(1 + dyc^2)
        let cos_t = 1.0 / (1.0 + dyc * dyc).sqrt();
        let half_y = yt / cos_t.max(0.5);
        (y_local - yc).abs() <= half_y
    }

    /// İnce Kanat Teorisi (Thin Airfoil Theory) sıfır taşıma hücum açısı alpha_{L=0} [rad]
    /// Simpson sayısal integrasyonu: alpha_{L=0} = -(1/pi) * int_0^pi (dy_c/dx) * (cos(theta) - 1) d(theta)
    pub fn zero_lift_aoa_rad(&self) -> f64 {
        if self.max_camber == 0.0 {
            return 0.0;
        }
        let n = 200;
        let dtheta = std::f64::consts::PI / (n as f64);
        let mut sum = 0.0;
        for i in 0..=n {
            let theta = (i as f64) * dtheta;
            let x = 0.5 * (1.0 - theta.cos());
            let (_, dyc) = self.camber_and_slope(x);
            let integrand = dyc * (theta.cos() - 1.0);
            let weight = if i == 0 || i == n {
                1.0
            } else if i % 2 == 1 {
                4.0
            } else {
                2.0
            };
            sum += weight * integrand;
        }
        -(sum * dtheta / 3.0) / std::f64::consts::PI
    }

    /// İnce Kanat Teorisi analitik referans taşıma katsayısı: C_L = 2 * pi * (alpha - alpha_{L=0})
    pub fn thin_airfoil_cl(&self, aoa_deg: f64) -> f64 {
        let alpha = aoa_deg.to_radians();
        2.0 * std::f64::consts::PI * (alpha - self.zero_lift_aoa_rad())
    }

    /// Görselleştirme için profil kontur noktaları (normalize x, y)
    pub fn contour_points(&self, n_per_side: usize) -> Vec<[f64; 2]> {
        let mut upper = Vec::with_capacity(n_per_side + 1);
        let mut lower = Vec::with_capacity(n_per_side + 1);
        for i in 0..=n_per_side {
            let beta = std::f64::consts::PI * (i as f64) / (n_per_side as f64);
            let x = 0.5 * (1.0 - beta.cos());
            let (yc, dyc) = self.camber_and_slope(x);
            let yt = self.half_thickness(x);
            let theta = dyc.atan();
            upper.push([x - yt * theta.sin(), yc + yt * theta.cos()]);
            lower.push([x + yt * theta.sin(), yc - yt * theta.cos()]);
        }
        let mut pts = upper;
        for p in lower.into_iter().rev().skip(1) {
            pts.push(p);
        }
        pts
    }
}

/// Akış simülasyonu giriş yapılandırması (tam SI birimleri)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlowConfig {
    /// NACA 4-haneli profil kodu (örn. "2412", "0012", "4415")
    pub airfoil: String,
    /// Hücum açısı [derece] (-20 .. +20)
    pub aoa_deg: f64,
    /// Serbest akım hızı U_inf [m/s]
    pub velocity_ms: f64,
    /// Kanat veteri (chord) c [m]
    pub chord_m: f64,
    /// Kanat açıklığı (wingspan) b [m] — 2D kesit kuvvetlerini SI Newton'a ölçeklemek için
    pub span_m: f64,
    /// USSA-1976 uçuş irtifası [m]
    pub altitude_m: f64,
    /// Izgara genişliği (x hücre sayısı)
    pub nx: usize,
    /// Izgara yüksekliği (y hücre sayısı)
    pub ny: usize,
    /// LBM zaman adımı sayısı
    pub steps: usize,
    /// İHA toplam kalkış kütlesi (MTOW) [kg]
    pub mass_kg: f64,
    /// Batarya enerji kapasitesi [Wh] (örn. 6S 10000 mAh ≈ 222 Wh)
    pub battery_wh: f64,
    /// Pervane + motor + ESC toplam verimi (0 < eta <= 1)
    pub prop_efficiency: f64,
    /// Yapısal manevra yük faktörü [G] (örn. 3.8 G)
    pub load_factor_g: f64,
    /// Kanat sivrilme oranı (taper ratio lambda = c_tip / c_root, 0.35..1.0)
    pub taper_ratio: f64,
    /// Kanat ucu geometrik burulması (washout) [derece] (negatif = uç aşağı, tip-stall önler)
    pub washout_deg: f64,
    /// SSOT materials.json kanat kirişi malzeme ID'si (örn. mat_toray_t300_epoxy_cfrp, mat_al_7075_t6)
    pub spar_material: String,
    /// Tam 3B hacimsel D3Q19 TRT-LBM + LES CFD çözücüsünü etkinleştir (Q-Kriteri + 3B VTK)
    #[serde(default)]
    pub enable_cfd3d: bool,
    #[serde(default = "default_cfd3d_nx")]
    pub cfd3d_nx: usize,
    #[serde(default = "default_cfd3d_ny")]
    pub cfd3d_ny: usize,
    #[serde(default = "default_cfd3d_nz")]
    pub cfd3d_nz: usize,
    #[serde(default = "default_cfd3d_steps")]
    pub cfd3d_steps: usize,
}

fn default_cfd3d_nx() -> usize { 72 }
fn default_cfd3d_ny() -> usize { 32 }
fn default_cfd3d_nz() -> usize { 56 }
fn default_cfd3d_steps() -> usize { 150 }

impl Default for FlowConfig {
    fn default() -> Self {
        Self {
            airfoil: "2412".to_string(),
            aoa_deg: 6.0,
            velocity_ms: 20.0,
            chord_m: 0.25,
            span_m: 1.8,
            altitude_m: 500.0,
            nx: 220,
            ny: 84,
            steps: 1200,
            mass_kg: 4.5,
            battery_wh: 222.0,
            prop_efficiency: 0.70,
            load_factor_g: 3.8,
            taper_ratio: 0.75,
            washout_deg: -2.0,
            spar_material: "mat_toray_t300_epoxy_cfrp".to_string(),
            enable_cfd3d: false,
            cfd3d_nx: 72,
            cfd3d_ny: 32,
            cfd3d_nz: 56,
            cfd3d_steps: 150,
        }
    }
}

/// 3D Prandtl-Glauert Kaldırma Çizgisi (Lifting-Line) açıklık boyunca istasyon verisi
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SpanwiseStation {
    /// Normalize açıklık konumu y / (b/2) ∈ [0, 1] (0=kök, 1=kanat ucu)
    pub y_norm: f64,
    /// Yerel veter c(y) [m]
    pub chord_m: f64,
    /// Yerel kesit taşıma katsayısı c_l(y)
    pub cl_local: f64,
    /// Birim açıklık taşıma yükü L'(y) [N/m]
    pub lift_n_m: f64,
    /// Kesme kuvveti V(y) [N] (n-G tasarım yükünde)
    pub shear_n: f64,
    /// Eğilme momenti M(y) [Nm] (n-G tasarım yükünde)
    pub bending_nm: f64,
}

/// Zamana bağlı İHA uçuş görevi telemetri noktası (Kalkış/Tırmanma -> Seyir -> Alçalma)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MissionTimePoint {
    pub t_min: f64,
    pub phase: String,
    pub altitude_m: f64,
    pub speed_ms: f64,
    pub soc_pct: f64,
    pub voltage_v: f64,
    pub current_a: f64,
    pub power_w: f64,
    pub motor_temp_c: f64,
    pub distance_km: f64,
}

/// Sabit kanatlı İHA 3D performans, statik kararlılık, enerji ve kanat kirişi telemetrisi
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UavEngineeringReport {
    pub mass_kg: f64,
    pub weight_n: f64,
    pub wing_area_m2: f64,
    pub wing_loading_n_m2: f64,
    pub aspect_ratio: f64,
    pub oswald_e: f64,
    // Prandtl 3D Sonlu Kanat Düzeltmesi
    pub cl_3d: f64,
    pub cd_induced: f64,
    pub cd_parasitic_est: f64,
    pub cd_3d_total: f64,
    pub ld_3d: f64,
    pub lift_3d_n: f64,
    pub drag_3d_n: f64,
    // Uçuş Zarfı, Güç ve Batarya
    pub stall_speed_ms: f64,
    pub stall_margin_ratio: f64,
    pub thrust_required_n: f64,
    pub power_aero_w: f64,
    pub power_elec_w: f64,
    pub battery_wh: f64,
    pub endurance_min: f64,
    pub range_km: f64,
    // Statik Boylamsal Kararlılık & Kuyruk Hacimleri
    pub tail_arm_m: f64,
    pub htail_area_m2: f64,
    pub vtail_area_m2: f64,
    pub htail_volume_vh: f64,
    pub vtail_volume_vv: f64,
    pub cg_mac_frac: f64,
    pub neutral_point_mac_frac: f64,
    pub static_margin_pct: f64,
    pub stability_status: String,
    // Kanat Kök Kirişi (Wing Spar — Eliptik Yük + n-G Manevra)
    pub load_factor_g: f64,
    pub root_bending_moment_nm: f64,
    pub spar_od_mm: f64,
    pub spar_id_mm: f64,
    pub spar_peak_stress_mpa: f64,
    pub spar_carbon_sf: f64,
    pub spar_material_id: String,
    pub spar_material_name: String,
    pub spar_mass_g: f64,
    pub spar_tip_deflection_mm: f64,
    // Yeni SSOT Drone & İHA Kanonik Yasa Metrikleri (ROC, Dönüş, VTOL Hover, Friis RF Link)
    pub rate_of_climb_ms: f64,
    pub turn_radius_30deg_m: f64,
    pub vtol_hover_power_w: f64,
    pub vtol_disk_loading_pa: f64,
    pub rf_rx_power_10km_dbm: f64,
    // -4° .. +14° Analitik 3D Polar Eğrisi (aoa_deg, cl_3d, cd_3d, ld_3d)
    pub polar_curve: Vec<[f64; 4]>,
    // 3D Glauert Lifting-Line Kanat Planform & Açıklık Dağılımı
    pub taper_ratio: f64,
    pub washout_deg: f64,
    pub peak_cl_span_frac: f64,
    pub tip_stall_status: String,
    pub spanwise_stations: Vec<SpanwiseStation>,
    // 6-Katmanlı Eksiksiz İHA Donanım & Risk Denetimi (eCalc / Raymer / Nelson / KU Leuven / IEEE)
    pub lsb_regime_warning: String,
    pub cruise_current_a: f64,
    pub peak_current_a: f64,
    pub esc_min_rating_a: f64,
    pub battery_max_cont_a: f64,
    pub motor_rpm_loaded: f64,
    pub prop_tip_mach: f64,
    pub aileron_servo_kg_cm: f64,
    pub elevator_servo_kg_cm: f64,
    pub rudder_servo_kg_cm: f64,
    pub cn_beta_per_rad: f64,
    pub inertia_ixx_kgm2: f64,
    pub inertia_iyy_kgm2: f64,
    pub inertia_izz_kgm2: f64,
    pub spar_first_mode_hz: f64,
    pub motor_1p_hz: f64,
    pub prop_bpf_hz: f64,
    pub vibration_status: String,
    pub fresnel_r1_10km_m: f64,
    pub fresnel_clearance_60pct_m: f64,
    pub rf_fade_margin_db: f64,
    pub rf_link_status: String,
    // Zamana Bağlı Uçuş Görevi Profili (SoC(t), V(t), I(t), h(t), T_motor(t), Menzil(t))
    pub mission_timeline: Vec<MissionTimePoint>,
    pub peak_motor_temp_c: f64,
    pub min_loaded_voltage_v: f64,
    // 3 Yüksek Doğruluklu Alt Motor (XFOIL-Sınıfı Panel+BL, eCalc/QPROP İtki, XFLR5/AVL 3D VLM)
    pub panel_bl: PanelBlResult,
    pub propulsion: PropulsionReport,
    pub vlm3d: Vlm3DReport,
}

/// Sutherland yasası ile havanın dinamik viskozitesi mu(T) [Pa*s]
pub fn sutherland_air_viscosity(temp_k: f64) -> f64 {
    let t = temp_k.max(100.0);
    let mu0 = 1.716e-5;
    let t0 = 273.15;
    let s = 110.4;
    mu0 * (t / t0).powf(1.5) * (t0 + s) / (t + s)
}

/// Simülasyon yakınsama geçmişi örneği
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlowHistorySample {
    pub step: usize,
    pub cl: f64,
    pub cd: f64,
    pub max_u_lb: f64,
    pub mass_error_rel: f64,
}

/// Tam doğrulanmış İHA Akış Simülasyonu Sonucu (SI + Boyutsuz + Alanlar)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlowSimulationResult {
    pub airfoil_code: String,
    pub aoa_deg: f64,
    pub velocity_ms: f64,
    pub chord_m: f64,
    pub span_m: f64,
    pub altitude_m: f64,
    pub nx: usize,
    pub ny: usize,
    pub steps: usize,
    pub chord_cells: f64,
    pub dx_m: f64,
    pub dt_s: f64,
    // Atmosfer & Rejim Telemetrisi (USSA-1976 + Sutherland)
    pub rho_kg_m3: f64,
    pub pressure_pa: f64,
    pub temperature_k: f64,
    pub speed_of_sound_ms: f64,
    pub dynamic_viscosity_pa_s: f64,
    pub dynamic_pressure_pa: f64,
    pub mach_number: f64,
    pub reynolds_flight: f64,
    pub reynolds_lbm_resolved: f64,
    pub tau_base: f64,
    pub u_lattice: f64,
    // Aerodinamik Katsayılar ve SI Kuvvetleri (son pencere ortalaması)
    pub cl: f64,
    pub cd: f64,
    pub cl_cd_ratio: f64,
    pub cl_thin_airfoil_ref: f64,
    pub lift_n: f64,
    pub drag_n: f64,
    // Fiziksel Korunum ve Sayısal Sağlık Kapıları (AGENTS.md Değişmez 1, 2, 4)
    pub z7_dimensional_audit_passed: bool,
    pub incompressible_regime_ok: bool,
    pub mass_conservation_rel_error: f64,
    pub max_divergence: f64,
    pub solid_cell_count: usize,
    pub converged: bool,
    pub model_caveats: Vec<String>,
    pub history: Vec<FlowHistorySample>,
    // 2D Alanlar (satır öncelikli: idx = y * nx + x)
    pub solid_mask: Vec<u8>,
    pub ux_ms: Vec<f64>,
    pub uy_ms: Vec<f64>,
    pub speed_ms: Vec<f64>,
    pub vorticity_1_s: Vec<f64>,
    pub cp: Vec<f64>,
    // Izgara koordinatlarında profil konturu [x_cell, y_cell]
    pub airfoil_contour_cells: Vec<[f64; 2]>,
    // Tam Sabit Kanatlı İHA 3D Performans, Kararlılık ve Yapısal Kiriş Raporu
    pub uav: UavEngineeringReport,
    // İsteğe Bağlı Saf Rust 3D D3Q19 TRT-LBM + LES Hacimsel CFD Sonucu (Q-Kriteri + 3B Kesitler)
    pub cfd3d: Option<Cfd3DResult>,
}

/// 2D D2Q9 LBM-LES Akış Çözücüsü
pub struct LbmFlowSolver;

impl LbmFlowSolver {
    /// Z^7 Boyutsal Kalkan doğrulaması:
    ///   dim(Re) = [1], dim(Ma) = [1], dim(q_inf) = [P], dim(Lift) = [F]
    fn verify_z7_invariants() -> Result<(), String> {
        let dim_rho = Dimension::density();
        let dim_u = Dimension::velocity();
        let dim_l = Dimension::length();
        // Dinamik viskozite: [Pa * s] = [M L^-1 T^-1]
        let dim_mu = Dimension::pressure().mul_dim(&Dimension::time());
        // Re = rho * U * L / mu -> boyutsuz
        let dim_re = dim_rho.mul_dim(&dim_u).mul_dim(&dim_l).div_dim(&dim_mu);
        check_dimensional_consistency(dim_re, Dimension::dimensionless())?;

        // Ma = U / a -> boyutsuz
        let dim_ma = dim_u.div_dim(&dim_u);
        check_dimensional_consistency(dim_ma, Dimension::dimensionless())?;

        // Dinamik basınç q = 0.5 * rho * U^2 -> [P]
        let dim_q = dim_rho.mul_dim(&dim_u).mul_dim(&dim_u);
        check_dimensional_consistency(dim_q, Dimension::pressure())?;

        // Taşıma kuvveti L = q * S * C_L -> [F]
        let dim_area = dim_l.mul_dim(&dim_l);
        let dim_lift = dim_q.mul_dim(&dim_area);
        check_dimensional_consistency(dim_lift, Dimension::force())?;
        Ok(())
    }

    pub fn run(cfg: &FlowConfig) -> Result<FlowSimulationResult, String> {
        // 1. Z^7 Boyutsal Kalkan (AGENTS.md Değişmez 1)
        Self::verify_z7_invariants()?;

        // 2. Girdi Sınır Koşulları (AGENTS.md Değişmez 4)
        let airfoil = Naca4Airfoil::parse(&cfg.airfoil)?;
        if !cfg.aoa_deg.is_finite() || cfg.aoa_deg.abs() > 25.0 {
            return Err(format!(
                "Hücum açısı (AoA) [-25°, +25°] aralığında olmalıdır (girilen: {}).",
                cfg.aoa_deg
            ));
        }
        if !cfg.velocity_ms.is_finite() || cfg.velocity_ms <= 0.0 {
            return Err("Serbest akım hızı (velocity_ms) pozitif sonlu bir sayı olmalıdır.".to_string());
        }
        if !cfg.chord_m.is_finite() || cfg.chord_m <= 0.0 || !cfg.span_m.is_finite() || cfg.span_m <= 0.0 {
            return Err("Kanat veteri (chord_m) ve açıklığı (span_m) pozitif olmalıdır.".to_string());
        }
        if cfg.nx < 80 || cfg.ny < 36 || cfg.nx > 600 || cfg.ny > 300 {
            return Err("Izgara boyutları nx in [80, 600], ny in [36, 300] aralığında olmalıdır.".to_string());
        }
        if cfg.steps < 100 || cfg.steps > 20_000 {
            return Err("Adım sayısı [100, 20000] aralığında olmalıdır.".to_string());
        }

        // 3. USSA-1976 Atmosfer ve Sıkıştırılamazlık Rejim Kapısı (AGENTS.md Değişmez 2)
        let (rho, press_pa, temp_k, a_sound) = AtmosphereModel::state_at(cfg.altitude_m);
        if rho <= 0.0 || a_sound <= 0.0 {
            return Err("Seçilen irtifada atmosfer yoğunluğu sıfır; akışkan sürekliliği (Kn << 1) geçersiz.".to_string());
        }
        let mu = sutherland_air_viscosity(temp_k);
        let mach = cfg.velocity_ms / a_sound;
        if mach >= 0.30 {
            return Err(format!(
                "REJİM İHLALİ: Mach = {:.3} >= 0.30. D2Q9 sıkıştırılamaz LBM çözücüsü yalnızca Ma < 0.30 (subsonik İHA) rejiminde geçerlidir.",
                mach
            ));
        }

        let re_flight = (rho * cfg.velocity_ms * cfg.chord_m) / mu;
        let q_inf = 0.5 * rho * cfg.velocity_ms * cfg.velocity_ms;

        // 4. Kafes Ölçeklendirme & Kararlılık Kapısı
        let nx = cfg.nx;
        let ny = cfg.ny;
        let n_cells = nx * ny;
        let u_lb = 0.08_f64; // Ma_lb = u_lb * sqrt(3) ≈ 0.138 << 0.3 (düşük sıkıştırılabilirlik hatası)
        let chord_cells = (nx as f64 * 0.22).max(24.0);
        let dx_m = cfg.chord_m / chord_cells;
        let dt_s = (u_lb / cfg.velocity_ms) * dx_m;

        // BGK + Smagorinsky LES kararlılığı için taban tau >= 0.525
        let nu_target = (u_lb * chord_cells) / re_flight.max(10.0);
        let nu_min = (0.525 - 0.5) / 3.0; // tau_min = 0.525
        let nu_base = nu_target.max(nu_min);
        let tau_base = 3.0 * nu_base + 0.5;
        let re_lbm_resolved = (u_lb * chord_cells) / nu_base;

        // 5. Kanat Profilini Izgaraya Rasterize Et (Çeyrek veter pivotu: x = 0.28*nx, tam orta y = 0.5*(ny-1))
        let pivot_x = (nx - 1) as f64 * 0.28;
        let pivot_y = (ny - 1) as f64 * 0.50;
        let alpha = cfg.aoa_deg.to_radians();
        let cos_a = alpha.cos();
        let sin_a = alpha.sin();

        let mut solid = vec![0u8; n_cells];
        let mut solid_count = 0usize;
        for y in 2..(ny - 2) {
            for x in 2..(nx - 2) {
                // Izgara koordinatından çeyrek-veter eksenine göre profil-yerel koordinata ters dönüşüm
                // Pozitif AoA -> hücum kenarı (x_local=0) yukarı, firar kenarı (x_local=1) aşağı döner
                let dx = (x as f64 - pivot_x) / chord_cells;
                let dy = (y as f64 - pivot_y) / chord_cells;
                let x_rot = dx * cos_a - dy * sin_a;
                let y_rot = dx * sin_a + dy * cos_a;
                let x_local = x_rot + 0.25;
                if airfoil.contains_local(x_local, y_rot) {
                    solid[y * nx + x] = 1;
                    solid_count += 1;
                }
            }
        }
        if solid_count == 0 {
            return Err("Kanat profili ızgarada hiç katı hücre oluşturmadı; ızgara çözünürlüğünü artırın.".to_string());
        }

        let airfoil_contour_cells: Vec<[f64; 2]> = airfoil
            .contour_points(60)
            .into_iter()
            .map(|[xl, yl]| {
                let xr = xl - 0.25;
                let yr = yl;
                let gx = pivot_x + (xr * cos_a + yr * sin_a) * chord_cells;
                let gy = pivot_y + (-xr * sin_a + yr * cos_a) * chord_cells;
                [gx, gy]
            })
            .collect();

        // 6. D2Q9 Dağılım Fonksiyonlarını Denge (u = u_lb, v = 0, rho = 1) ile Başlat
        let mut f = vec![0.0_f64; n_cells * 9];
        let mut f_next = vec![0.0_f64; n_cells * 9];
        for (idx, &is_solid) in solid.iter().enumerate() {
            let base = idx * 9;
            let u0 = if is_solid == 1 { 0.0 } else { u_lb };
            let usq = u0 * u0;
            for q in 0..9 {
                let cu = (CX[q] as f64) * u0;
                f[base + q] = W[q] * (1.0 + 3.0 * cu + 4.5 * cu * cu - 1.5 * usq);
            }
        }

        // Smagorinsky sabiti (C_s = 0.14) — yüksek Re kararlılığı için
        let cs_sq = 0.14_f64 * 0.14_f64;
        let sample_every = (cfg.steps / 40).max(10);
        let avg_start = (cfg.steps * 3) / 4;
        let mut cl_sum = 0.0_f64;
        let mut cd_sum = 0.0_f64;
        let mut avg_count = 0usize;
        let mut history = Vec::new();

        // 7. Ana LBM Zaman Döngüsü
        for step in 1..=cfg.steps {
            let u_in = u_lb;

            // 7a. Çarpışma (Collision: BGK + Smagorinsky LES)
            for (idx, &is_solid) in solid.iter().enumerate() {
                if is_solid == 1 {
                    continue;
                }
                let base = idx * 9;
                let mut rho_l = 0.0;
                let mut ux = 0.0;
                let mut uy = 0.0;
                for q in 0..9 {
                    let fq = f[base + q];
                    rho_l += fq;
                    ux += fq * (CX[q] as f64);
                    uy += fq * (CY[q] as f64);
                }
                if !rho_l.is_finite() || rho_l <= 1e-6 {
                    return Err(format!("Sayısal kararsızlık: adım {} konumunda rho <= 0.", step));
                }
                ux /= rho_l;
                uy /= rho_l;
                let usq = ux * ux + uy * uy;

                // Denge dışı gerilme tensörü Pi^(1) -> Smagorinsky eddy viskozitesi
                let mut feq = [0.0_f64; 9];
                let mut p_xx = 0.0;
                let mut p_yy = 0.0;
                let mut p_xy = 0.0;
                for q in 0..9 {
                    let cx = CX[q] as f64;
                    let cy = CY[q] as f64;
                    let cu = cx * ux + cy * uy;
                    let eq = W[q] * rho_l * (1.0 + 3.0 * cu + 4.5 * cu * cu - 1.5 * usq);
                    feq[q] = eq;
                    let fneq = f[base + q] - eq;
                    p_xx += cx * cx * fneq;
                    p_yy += cy * cy * fneq;
                    p_xy += cx * cy * fneq;
                }
                let q_mag = (p_xx * p_xx + p_yy * p_yy + 2.0 * p_xy * p_xy).sqrt();
                let tau_eff = 0.5
                    * (tau_base + (tau_base * tau_base + 18.0 * std::f64::consts::SQRT_2 * cs_sq * q_mag / rho_l).sqrt());
                // TRT (Two-Relaxation-Time) çarpışma operatörü (Sihirli parametre Lambda = 1/4):
                // Bounce-back duvar konumunu viskoziteden bağımsız ve keskin kılar.
                let tau_plus = tau_eff.max(0.515);
                let omega_plus = 1.0 / tau_plus;
                let tau_minus = 0.25 / (tau_plus - 0.5) + 0.5;
                let omega_minus = 1.0 / tau_minus;

                let mut f_post = [0.0_f64; 9];
                f_post[0] = f[base] - omega_plus * (f[base] - feq[0]);
                for &q in &[1usize, 2, 5, 6] {
                    let qb = OPP[q];
                    let fp = 0.5 * (f[base + q] + f[base + qb]);
                    let fm = 0.5 * (f[base + q] - f[base + qb]);
                    let eqp = 0.5 * (feq[q] + feq[qb]);
                    let eqm = 0.5 * (feq[q] - feq[qb]);
                    let dp = omega_plus * (fp - eqp);
                    let dm = omega_minus * (fm - eqm);
                    f_post[q] = f[base + q] - dp - dm;
                    f_post[qb] = f[base + qb] - dp + dm;
                }
                f[base..(base + 9)].copy_from_slice(&f_post);
            }

            // 7b. Akış (Streaming) + Yarı-Yol Bounce-Back + Momentum Değişimi (MEM)
            let mut fx_lb = 0.0_f64;
            let mut fy_lb = 0.0_f64;
            for y in 0..ny {
                for x in 0..nx {
                    let idx = y * nx + x;
                    if solid[idx] == 1 {
                        continue;
                    }
                    let base = idx * 9;
                    for q in 0..9 {
                        let nx_i = x as i32 + CX[q];
                        let ny_i = y as i32 + CY[q];
                        if nx_i >= 0 && nx_i < nx as i32 && ny_i >= 0 && ny_i < ny as i32 {
                            let nidx = (ny_i as usize) * nx + (nx_i as usize);
                            if solid[nidx] == 1 {
                                // Katı kanat yüzeyinden geri sekme (bounce-back)
                                let fq = f[base + q];
                                f_next[base + OPP[q]] = fq;
                                // Akışkanın katıya uyguladığı net momentum aktarımı: 2 * c_q * f_q
                                fx_lb += 2.0 * (CX[q] as f64) * fq;
                                fy_lb += 2.0 * (CY[q] as f64) * fq;
                            } else {
                                f_next[nidx * 9 + q] = f[base + q];
                            }
                        } else {
                            // Sınır dışına çıkanlar bir sonraki sınır koşulu adımında güncellenecek
                            f_next[base + q] = f[base + q];
                        }
                    }
                }
            }
            std::mem::swap(&mut f, &mut f_next);

            // 7c. Üst (y = ny-1) ve Alt (y = 0) Serbest Kayma (Free-Slip) Sınır Koşulları
            for x in 0..nx {
                let bot = x * 9;
                f[bot + 2] = f[bot + 4];
                f[bot + 5] = f[bot + 8];
                f[bot + 6] = f[bot + 7];

                let top = ((ny - 1) * nx + x) * 9;
                f[top + 4] = f[top + 2];
                f[top + 7] = f[top + 6];
                f[top + 8] = f[top + 5];
            }

            // 7d. Çıkış (x = nx - 1): Sıfır Gradyanlı (Non-Reflecting Zero-Gradient) Serbest Çıkış
            for y in 0..ny {
                let dst = (y * nx + (nx - 1)) * 9;
                let src = (y * nx + (nx - 2)) * 9;
                for q in 0..9 {
                    f[dst + q] = f[src + q];
                }
            }

            // 7e. Giriş (x = 0): Zou-He Sabit Hız Girişi (u = u_in, v = 0)
            for y in 0..ny {
                let b = (y * nx) * 9;
                let rho_in = (f[b] + f[b + 2] + f[b + 4] + 2.0 * (f[b + 3] + f[b + 6] + f[b + 7]))
                    / (1.0 - u_in);
                f[b + 1] = f[b + 3] + (2.0 / 3.0) * rho_in * u_in;
                f[b + 5] = f[b + 7] - 0.5 * (f[b + 2] - f[b + 4]) + (1.0 / 6.0) * rho_in * u_in;
                f[b + 8] = f[b + 6] + 0.5 * (f[b + 2] - f[b + 4]) + (1.0 / 6.0) * rho_in * u_in;
            }

            // 7f. Aerodinamik Katsayılar ve Yakınsama Telemetrisi
            let denom = 0.5 * u_in * u_in * chord_cells;
            let cd_step = if denom > 1e-12 { fx_lb / denom } else { 0.0 };
            let cl_step = if denom > 1e-12 { fy_lb / denom } else { 0.0 };

            if step > avg_start {
                cl_sum += cl_step;
                cd_sum += cd_step;
                avg_count += 1;
            }

            if step % sample_every == 0 || step == cfg.steps {
                let (m_err, max_u) = Self::quick_diagnostics(&f, &solid, nx, ny);
                history.push(FlowHistorySample {
                    step,
                    cl: cl_step,
                    cd: cd_step,
                    max_u_lb: max_u,
                    mass_error_rel: m_err,
                });
            }
        }

        // 8. Makroskopik SI Alanlarını Çıkar (Hız, Girdaplılık, Basınç Katsayısı Cp, Diverjans)
        let vel_scale = cfg.velocity_ms / u_lb;
        let mut ux_ms = vec![0.0_f64; n_cells];
        let mut uy_ms = vec![0.0_f64; n_cells];
        let mut speed_ms = vec![0.0_f64; n_cells];
        let mut cp = vec![0.0_f64; n_cells];
        let mut ux_lb_field = vec![0.0_f64; n_cells];
        let mut uy_lb_field = vec![0.0_f64; n_cells];

        let q_lb = 0.5 * u_lb * u_lb;
        for idx in 0..n_cells {
            if solid[idx] == 1 {
                continue;
            }
            let b = idx * 9;
            let mut rho_l = 0.0;
            let mut ux = 0.0;
            let mut uy = 0.0;
            for q in 0..9 {
                let fq = f[b + q];
                rho_l += fq;
                ux += fq * (CX[q] as f64);
                uy += fq * (CY[q] as f64);
            }
            ux /= rho_l;
            uy /= rho_l;
            ux_lb_field[idx] = ux;
            uy_lb_field[idx] = uy;
            ux_ms[idx] = ux * vel_scale;
            uy_ms[idx] = uy * vel_scale;
            speed_ms[idx] = (ux_ms[idx] * ux_ms[idx] + uy_ms[idx] * uy_ms[idx]).sqrt();
            // LBM izotermal hal denklemi: p = c_s^2 * rho = (1/3) * rho
            cp[idx] = ((rho_l - 1.0) / 3.0) / q_lb;
        }

        let mut vorticity_1_s = vec![0.0_f64; n_cells];
        let mut max_div = 0.0_f64;
        for y in 1..(ny - 1) {
            for x in 1..(nx - 1) {
                let idx = y * nx + x;
                if solid[idx] == 1 {
                    continue;
                }
                let dv_dx = (uy_ms[y * nx + (x + 1)] - uy_ms[y * nx + (x - 1)]) / (2.0 * dx_m);
                let du_dy = (ux_ms[(y + 1) * nx + x] - ux_ms[(y - 1) * nx + x]) / (2.0 * dx_m);
                vorticity_1_s[idx] = dv_dx - du_dy;

                // Sıkıştırılamazlık sapması |du/dx + dv/dy| (kafes biriminde)
                if solid[y * nx + (x + 1)] == 0
                    && solid[y * nx + (x - 1)] == 0
                    && solid[(y + 1) * nx + x] == 0
                    && solid[(y - 1) * nx + x] == 0
                {
                    let div = ((ux_lb_field[y * nx + (x + 1)] - ux_lb_field[y * nx + (x - 1)])
                        + (uy_lb_field[(y + 1) * nx + x] - uy_lb_field[(y - 1) * nx + x]))
                        * 0.5;
                    if div.abs() > max_div {
                        max_div = div.abs();
                    }
                }
            }
        }

        let (mass_err_rel, _) = Self::quick_diagnostics(&f, &solid, nx, ny);
        let cl = if avg_count > 0 { cl_sum / (avg_count as f64) } else { 0.0 };
        let cd = if avg_count > 0 { cd_sum / (avg_count as f64) } else { 0.0 };
        let cl_cd_ratio = if cd.abs() > 1e-9 { cl / cd } else { 0.0 };
        let wing_area_m2 = cfg.chord_m * cfg.span_m;
        let lift_n = q_inf * wing_area_m2 * cl;
        let drag_n = q_inf * wing_area_m2 * cd;
        let cl_thin_ref = airfoil.thin_airfoil_cl(cfg.aoa_deg);

        let converged = cl.is_finite() && cd.is_finite() && mass_err_rel < 0.05;
        let mut caveats = vec![
            "2D kesit TRT-LBM yüksek çözünürlüklü airfoil akışı verir; 3D sonlu kanat uç girdapları ve downwash 48-panel Biot-Savart VLM + 15-mod Lifting-Line ile çözülür.".to_string(),
            format!(
                "Smagorinsky LES kapanımı ile ızgarada çözülen etkin Re ≈ {:.0} (gerçek uçuş Re ≈ {:.0}); sınır tabaka geçişi (laminar->türbülans) tam RANS/DNS yerine kaba ızgara tahminidir.",
                re_lbm_resolved, re_flight
            ),
        ];
        if cfg.aoa_deg.abs() > 12.0 {
            caveats.push("Yüksek hücum açısı (|AoA| > 12°): akış ayrılması (stall) ve kararsız girdap kopması beklenir.".to_string());
        }

        // 9. Sabit Kanatlı İHA 3D Performans (Prandtl-Glauert 15-Mod Kaldırma Çizgisi + Kararlılık + Kiriş)
        let mass_kg = cfg.mass_kg.max(0.2);
        let weight_n = mass_kg * PhysicalConstants::G0;
        let taper = cfg.taper_ratio.clamp(0.35, 1.0);
        let washout_deg = cfg.washout_deg.clamp(-8.0, 4.0);
        // Ortalama geometrik veter c_avg = c_root * (1 + lambda) / 2 -> cfg.chord_m = c_avg kabul edilir
        let c_root = (2.0 * cfg.chord_m) / (1.0 + taper);
        let aspect_ratio = (cfg.span_m * cfg.span_m) / wing_area_m2;

        // 15-Mod Simetrik Prandtl-Glauert Fourier Lifting-Line Çözümü (y in [0, b/2])
        let ll = Self::solve_glauert_lifting_line(
            cfg.span_m,
            c_root,
            taper,
            cfg.aoa_deg.to_radians(),
            airfoil.zero_lift_aoa_rad(),
            washout_deg.to_radians(),
            wing_area_m2,
            q_inf,
            cfg.load_factor_g.clamp(1.0, 12.0),
            weight_n,
        );
        let cl_3d = ll.cl_3d;
        let cd_induced = ll.cd_induced;
        let oswald_e = ll.oswald_e;
        let k_induced = 1.0 / (std::f64::consts::PI * oswald_e * aspect_ratio);
        // İHA tam gövde + kanat parazitik sürükleme (C_D0): türbülanslı sürtünme + form faktörü tahmini
        let cf_turb = 0.074 / re_flight.max(1e4).powf(0.2);
        let cd_parasitic_est = (2.0 * cf_turb * (1.0 + 2.0 * airfoil.thickness) + 0.018).clamp(0.022, 0.065);
        let cd_3d_total = cd_parasitic_est + cd_induced;
        let ld_3d = if cd_3d_total > 1e-9 { cl_3d / cd_3d_total } else { 0.0 };
        let lift_3d_n = q_inf * wing_area_m2 * cl_3d;
        let drag_3d_n = q_inf * wing_area_m2 * cd_3d_total;

        // Perdövites (stall) hızı (NACA 4-haneli tipik C_L,max ≈ 1.35 + 4*m)
        let cl_max = (1.30 + 4.5 * airfoil.max_camber).clamp(1.20, 1.65);
        let stall_speed_ms = ((2.0 * weight_n) / (rho * wing_area_m2 * cl_max)).sqrt();
        let stall_margin_ratio = cfg.velocity_ms / stall_speed_ms.max(1e-6);

        // Güç, İtki, Batarya Havada Kalış (80% kullanılabilir DoD) ve Menzil
        let eta_prop = cfg.prop_efficiency.clamp(0.25, 0.92);
        let thrust_required_n = drag_3d_n;
        let power_aero_w = thrust_required_n * cfg.velocity_ms;
        let power_elec_w = power_aero_w / eta_prop;
        let battery_wh = cfg.battery_wh.max(10.0);
        let usable_wh = battery_wh * 0.80;
        let endurance_hr = if power_elec_w > 1.0 { usable_wh / power_elec_w } else { 0.0 };
        let endurance_min = endurance_hr * 60.0;
        let range_km = (cfg.velocity_ms * endurance_hr * 3600.0) / 1000.0;

        // Statik Boylamsal Kararlılık & Kuyruk Hacim Katsayıları (Klasik İHA Oranları)
        let tail_arm_m = 2.6 * cfg.chord_m;
        let htail_area_m2 = 0.20 * wing_area_m2;
        let vtail_area_m2 = 0.09 * wing_area_m2;
        let htail_volume_vh = (htail_area_m2 * tail_arm_m) / (wing_area_m2 * cfg.chord_m);
        let vtail_volume_vv = (vtail_area_m2 * tail_arm_m) / (wing_area_m2 * cfg.span_m);
        // Nötr nokta: x_NP/c = 0.25 + V_H * eta_t * (a_t/a_w) * (1 - d(eps)/d(alpha))
        // Prandtl downwash türevi: d(eps)/d(alpha) = 2 * C_La / (pi * e * AR) ≈ 4 / (e * (AR + 2))
        let eta_t = 0.90;
        let ar_tail = 3.5_f64;
        let at_over_aw = (ar_tail / (ar_tail + 2.0)) / (aspect_ratio / (aspect_ratio + 2.0));
        let d_eps_da = (4.0 / (oswald_e * (aspect_ratio + 2.0))).clamp(0.15, 0.55);
        let downwash_factor = 1.0 - d_eps_da;
        let neutral_point_mac_frac = 0.25 + htail_volume_vh * eta_t * at_over_aw * downwash_factor;
        let cg_mac_frac = 0.28;
        let static_margin_pct = (neutral_point_mac_frac - cg_mac_frac) * 100.0;
        let stability_status = if (5.0..=18.0).contains(&static_margin_pct) {
            "KARARLI (İHA Optimal %5–%18)".to_string()
        } else if static_margin_pct > 18.0 {
            "AŞIRI KARARLI (Ağır Burun)".to_string()
        } else if static_margin_pct > 0.0 {
            "SINIRDA KARARLI (Hassas)".to_string()
        } else {
            "KARARSIZ (CG Nötr Nokta Gerisinde!)".to_string()
        };

        // Kanat Kök Kirişi (Wing Spar — SSOT MaterialsDatabase + 3D Lifting-Line Entegrasyonu + Uç Sehimi)
        let load_factor_g = cfg.load_factor_g.clamp(1.0, 12.0);
        let root_bending_moment_nm = ll.root_bending_moment_nm;
        let mdb = MaterialsDatabase::load_canonical();
        let spar_mat = mdb
            .get(&cfg.spar_material)
            .ok_or_else(|| format!("SSOT materials.json içinde kiriş malzemesi bulunamadı: '{}'", cfg.spar_material))?;
        let spar_od_m = (airfoil.thickness * c_root * 0.65).clamp(0.010, 0.080);
        let spar_id_m = (spar_od_m - 0.003).max(spar_od_m * 0.65);
        let a_spar = (std::f64::consts::PI / 4.0) * (spar_od_m.powi(2) - spar_id_m.powi(2));
        let i_spar = (std::f64::consts::PI / 64.0) * (spar_od_m.powi(4) - spar_id_m.powi(4));
        let spar_mass_g = spar_mat.density * a_spar * cfg.span_m * 1000.0;
        let spar_peak_stress_pa = (root_bending_moment_nm * (spar_od_m * 0.5)) / i_spar.max(1e-12);
        let spar_peak_stress_mpa = spar_peak_stress_pa / 1e6;
        // Kompozit / metal akma dayanımı (SSOT materials.json, 0.5x kompozit knockdown faktörü ile güvenli tasarım)
        let allow_mpa = (spar_mat.yield_strength / 1e6) * if spar_mat.failure_mode == "composite_laminate" { 0.55 } else { 1.0 };
        let spar_carbon_sf = allow_mpa / spar_peak_stress_mpa.max(1e-6);
        // Euler-Bernoulli konsol kiriş uç sehimi (n-G yükünde: delta ≈ M_root * (b/2)^2 / (3 * E * I))
        let half_b = cfg.span_m * 0.5;
        let spar_tip_deflection_mm = ((root_bending_moment_nm * half_b * half_b)
            / (3.0 * spar_mat.youngs_modulus.max(1e6) * i_spar.max(1e-12)))
            * 1000.0;

        // Yeni SSOT Drone & İHA Yasaları: Tırmanma (ROC), 30° Dönüş Yarıçapı, VTOL Askı (Hover), Friis 2.4 GHz RF Link
        // 1) Rate of Climb (law_uav_rate_of_climb): 2.5x seyir gücü motor boyutlandırması ile artı güç
        let p_avail_aero_w = (power_aero_w * 2.5).max(power_aero_w + 80.0);
        let rate_of_climb_ms = (p_avail_aero_w - power_aero_w) / weight_n;
        // 2) Koordineli 30° Yatışlı Dönüş Yarıçapı (law_uav_banked_turn_radius): n = 1/cos(30°)
        let n_30 = 1.0 / (30.0_f64.to_radians().cos());
        let turn_radius_30deg_m = (cfg.velocity_ms * cfg.velocity_ms)
            / (PhysicalConstants::G0 * (n_30 * n_30 - 1.0).sqrt());
        // 3) Hibrit VTOL 4-Rotor Askı Gücü & Disk Yüklemesi (law_uav_ideal_hover_power + FM=0.60, 4×13 inç pervane)
        let r_vtol = 0.1651_f64; // 13 inç çap -> R = 0.1651 m
        let a_disk_total = 4.0 * std::f64::consts::PI * r_vtol * r_vtol;
        let vtol_disk_loading_pa = weight_n / a_disk_total;
        let p_hover_ideal = (weight_n.powi(3) / (2.0 * rho * a_disk_total)).sqrt();
        let vtol_hover_power_w = p_hover_ideal / 0.60; // UAV Figure of Merit FM = 0.60
        // 4) Friis 2.4 GHz (lambda=0.125 m) 1 W TX, G_tx=2, G_rx=4, 10 km LOS RF Link Alınan Gücü [dBm]
        let lambda_rf = 0.125_f64; // 2.4 GHz
        let d_link_m = 10_000.0_f64;
        let p_rx_w = 1.0 * 2.0 * 4.0 * (lambda_rf / (4.0 * std::f64::consts::PI * d_link_m)).powi(2);
        let rf_rx_power_10km_dbm = 10.0 * (p_rx_w * 1000.0).log10();

        // 5) 6-Katmanlı Eksiksiz İHA Donanım & Risk Denetimi (eCalc / Raymer / Nelson / KU Leuven / IEEE)
        // Katman A: Düşük-Re Laminer Ayrılma Kabarcığı (LSB) Rejim Uyarısı (Uni Stuttgart / UIUC)
        let lsb_regime_warning = if re_flight < 500_000.0 {
            format!(
                "DÜŞÜK-Re LSB REJİMİ (Re={:.2e} < 5e5): Laminer ayrılma kabarcığı riski — kesit C_D için XFOIL / γ-Reθ RANS ile çapraz doğrulayın.",
                re_flight
            )
        } else {
            format!("TÜRBÜLANSLI REJİM (Re={:.2e} >= 5e5): LSB riski düşük.", re_flight)
        };

        // Katman B: Motor–Pervane–ESC–Batarya Eşleştirme (6S LiPo 22.2V nom / 20.4V sag, 25C, 600 Kv, 13 inç)
        let v_nom = 22.2_f64;
        let v_sag = 20.4_f64;
        let bat_ah = battery_wh / v_nom;
        let battery_max_cont_a = bat_ah * 25.0; // 25C sürekli deşarj
        let cruise_current_a = power_elec_w / v_nom;
        let peak_current_a = (power_elec_w * 2.5).max(vtol_hover_power_w) / v_sag;
        let esc_min_rating_a = (peak_current_a * 1.30).ceil(); // +%30 ESC güvenlik marjı
        let motor_rpm_loaded = 600.0 * v_sag * 0.78; // 600 Kv yük altında ~%78 verim devri
        let motor_1p_hz = motor_rpm_loaded / 60.0;
        let prop_bpf_hz = motor_1p_hz * 2.0; // 2-kanatlı pervane Blade-Pass Frequency
        let prop_tip_speed = std::f64::consts::PI * motor_1p_hz * (2.0 * r_vtol);
        let prop_tip_mach = prop_tip_speed / a_sound;

        // Katman C: Kontrol Yüzeyleri & Servo Torku (V_max = 1.4*U, C_h = 0.35, SF = 2.0, Raymer/Nelson)
        let q_max = 0.5 * rho * (1.4 * cfg.velocity_ms).powi(2);
        let ch_cons = 0.35_f64;
        let servo_sf = 2.0_f64;
        let nm_to_kgcm = 100.0 / PhysicalConstants::G0;
        let s_ail = (0.35 * half_b) * (0.20 * cfg.chord_m);
        let c_ail = 0.20 * cfg.chord_m;
        let aileron_servo_kg_cm = (ch_cons * q_max * s_ail * c_ail * servo_sf) * nm_to_kgcm;
        let c_elev = 0.35 * (0.44 * cfg.chord_m);
        let s_elev = 0.35 * htail_area_m2;
        let elevator_servo_kg_cm = (ch_cons * q_max * s_elev * c_elev * servo_sf) * nm_to_kgcm;
        let c_rud = 0.40 * (0.44 * cfg.chord_m);
        let s_rud = 0.40 * vtail_area_m2;
        let rudder_servo_kg_cm = (ch_cons * q_max * s_rud * c_rud * servo_sf) * nm_to_kgcm;

        // Katman D: Yanal-Yön Kararlılığı (C_n_beta) & 3D Atalet Tensörü (Raymer)
        let ar_vtail = 1.8_f64;
        let cl_alpha_v = (2.0 * std::f64::consts::PI) * (ar_vtail / (ar_vtail + 2.0));
        let cn_beta_per_rad = 0.90 * vtail_volume_vv * cl_alpha_v;
        let l_fus = tail_arm_m + 1.3 * cfg.chord_m;
        let inertia_ixx_kgm2 = (cfg.span_m * cfg.span_m * mass_kg * 0.25 * 0.25) * 0.25;
        let inertia_iyy_kgm2 = (l_fus * l_fus * mass_kg * 0.35 * 0.35) * 0.25;
        let avg_dim = 0.5 * (cfg.span_m + l_fus);
        let inertia_izz_kgm2 = (avg_dim * avg_dim * mass_kg * 0.38 * 0.38) * 0.25;

        // Katman E: Modal Titreşim & Motor RPM Rezonans Kontrolü (Euler-Bernoulli 1. Eğilme Modu)
        // Etkin kanat doğrusal kütlesi: kiriş + kanat kabuk payı (~%28 MTOW)
        let mu_wing_lin = ((spar_mass_g / 1000.0) + 0.28 * mass_kg) / cfg.span_m;
        let spar_first_mode_hz = (1.875_f64.powi(2) / (2.0 * std::f64::consts::PI * half_b * half_b))
            * ((spar_mat.youngs_modulus * i_spar) / mu_wing_lin.max(0.05)).sqrt();
        let near_1p = ((spar_first_mode_hz - motor_1p_hz).abs() / motor_1p_hz.max(1.0)) < 0.15;
        let near_bpf = ((spar_first_mode_hz - prop_bpf_hz).abs() / prop_bpf_hz.max(1.0)) < 0.15;
        let vibration_status = if near_1p || near_bpf {
            format!(
                "REZONANS RİSKİ (f1={:.1} Hz ≈ 1P/BPF)! Dinamik Notch {:.0} Hz ayarla",
                spar_first_mode_hz, motor_1p_hz
            )
        } else {
            format!(
                "TEMİZ (f1={:.1} Hz · 1P={:.0} Hz · Notch={:.0} Hz)",
                spar_first_mode_hz, motor_1p_hz, motor_1p_hz
            )
        };

        // Katman F: Gerçekçi RF Link Bütçesi (1. Fresnel Bölgesi + Fade Margin @ -105 dBm RX)
        let fresnel_r1_10km_m = (lambda_rf * d_link_m * 0.25).sqrt();
        let fresnel_clearance_60pct_m = 0.60 * fresnel_r1_10km_m;
        let rf_fade_margin_db = rf_rx_power_10km_dbm - (-105.0) - 3.0; // 3 dB kablo/konnektör kaybı
        let rf_link_status = if rf_fade_margin_db >= 20.0 {
            format!("GÜÇLÜ ({:.1} dB marj >= 20 dB · RHCP önerilir)", rf_fade_margin_db)
        } else {
            format!("SINIRDA ({:.1} dB < 20 dB · anten kazancı artırın)", rf_fade_margin_db)
        };

        // Katman G: Zamana Bağlı Uçuş Görevi Entegrasyonu (Kalkış/Tırmanma -> Seyir -> Alçalma)
        // Gerçek 6S LiPo OCV(SoC) - I*R_int voltaj düşüşü + USSA-1976 T_amb(h) + 1. derece motor ısıl modeli
        let r_int_ohm = 0.035_f64; // 6S 10Ah paket iç direnci [Ohm]
        let r_th_k_w = 0.95_f64;   // Motor ısıl direnci [K/W] (hava soğutmalı)
        let tau_th_s = 180.0_f64;  // Motor ısıl zaman sabiti [s]
        let dt_m = 30.0_f64;       // 30 saniyelik görev adımı
        let max_steps_m = 240usize; // maks 120 dk
        let h_target = cfg.altitude_m.max(50.0);
        let climb_roc = rate_of_climb_ms.clamp(1.0, 8.0);
        let mut h_cur = 0.0_f64;
        let mut dist_m = 0.0_f64;
        let mut energy_used_wh = 0.0_f64;
        let mut motor_temp_c = (AtmosphereModel::state_at(0.0).2 - 273.15).max(15.0);
        let mut peak_motor_temp_c = motor_temp_c;
        let mut min_loaded_voltage_v = 25.2_f64;
        let mut mission_timeline = Vec::with_capacity(80);
        let mut descending = false;

        for k in 0..=max_steps_m {
            let t_s = (k as f64) * dt_m;
            let soc = (1.0 - energy_used_wh / battery_wh).clamp(0.0, 1.0);
            if soc <= 0.22 && h_cur > 0.0 {
                descending = true;
            }
            let (phase, p_elec_step, v_step) = if !descending && h_cur < h_target - 1.0 {
                let p_c = (power_aero_w + weight_n * climb_roc) / eta_prop;
                ("TIRMANMA", p_c, cfg.velocity_ms * 0.88)
            } else if descending {
                let p_d = (power_elec_w * 0.45).max(25.0);
                ("ALÇALMA", p_d, cfg.velocity_ms * 0.90)
            } else {
                // USSA-1976 irtifa yoğunluğuna göre anlık seyir gücü
                let (rho_h, _, _, _) = AtmosphereModel::state_at(h_cur);
                let v_tas = cfg.velocity_ms * (rho / rho_h.max(0.1)).sqrt();
                ("SEYİR", power_elec_w * (v_tas / cfg.velocity_ms), v_tas)
            };

            // 6S LiPo açık devre gerilimi OCV(SoC): 25.2V (%100) -> 22.2V (%50) -> 21.0V (%20) -> 19.8V (%0)
            let ocv = 19.8 + 5.4 * soc.powf(0.75);
            // P = I * (ocv - I * R_int) -> I = (ocv - sqrt(ocv^2 - 4*R*P)) / (2*R)
            let disc = (ocv * ocv - 4.0 * r_int_ohm * p_elec_step).max(1.0);
            let i_cur = (ocv - disc.sqrt()) / (2.0 * r_int_ohm);
            let v_loaded = (ocv - i_cur * r_int_ohm).max(18.0);
            if v_loaded < min_loaded_voltage_v {
                min_loaded_voltage_v = v_loaded;
            }

            // Motor ısıl denklemi (elektrik kaybı ≈ %16 * P_elec)
            let t_amb_c = AtmosphereModel::state_at(h_cur).2 - 273.15;
            let p_loss = p_elec_step * 0.16;
            let t_ss = t_amb_c + p_loss * r_th_k_w;
            if k > 0 {
                motor_temp_c += (t_ss - motor_temp_c) * (1.0 - (-dt_m / tau_th_s).exp());
            }
            if motor_temp_c > peak_motor_temp_c {
                peak_motor_temp_c = motor_temp_c;
            }

            if k % 2 == 0 || descending && h_cur <= 0.1 {
                mission_timeline.push(MissionTimePoint {
                    t_min: t_s / 60.0,
                    phase: phase.to_string(),
                    altitude_m: h_cur,
                    speed_ms: v_step,
                    soc_pct: soc * 100.0,
                    voltage_v: v_loaded,
                    current_a: i_cur,
                    power_w: p_elec_step,
                    motor_temp_c,
                    distance_km: dist_m / 1000.0,
                });
            }

            if descending && h_cur <= 0.1 && k > 2 {
                break;
            }
            if soc <= 0.15 {
                break;
            }

            // Durum güncelleme
            energy_used_wh += (p_elec_step * dt_m) / 3600.0;
            dist_m += v_step * dt_m;
            if phase == "TIRMANMA" {
                h_cur = (h_cur + climb_roc * dt_m).min(h_target);
            } else if phase == "ALÇALMA" {
                h_cur = (h_cur - 2.5 * dt_m).max(0.0);
            }
        }

        // -4° .. +14° Analitik 3D Polar Eğrisi
        let mut polar_curve = Vec::with_capacity(19);
        for deg_i in -4..=14 {
            let a_deg = deg_i as f64;
            let cl_lin = airfoil.thin_airfoil_cl(a_deg) * (aspect_ratio / (aspect_ratio + 2.0));
            // Yumuşak stall kırılımı (|cl| > cl_max üstünde)
            let cl_p = if cl_lin > cl_max {
                cl_max - 0.08 * (a_deg - 11.0).max(0.0)
            } else {
                cl_lin
            };
            let cd_p = cd_parasitic_est + k_induced * cl_p * cl_p + if a_deg > 11.0 { 0.025 * (a_deg - 11.0) } else { 0.0 };
            let ld_p = cl_p / cd_p.max(1e-6);
            polar_curve.push([a_deg, cl_p, cd_p, ld_p]);
        }

        let uav = UavEngineeringReport {
            mass_kg,
            weight_n,
            wing_area_m2,
            wing_loading_n_m2: weight_n / wing_area_m2,
            aspect_ratio,
            oswald_e,
            cl_3d,
            cd_induced,
            cd_parasitic_est,
            cd_3d_total,
            ld_3d,
            lift_3d_n,
            drag_3d_n,
            stall_speed_ms,
            stall_margin_ratio,
            thrust_required_n,
            power_aero_w,
            power_elec_w,
            battery_wh,
            endurance_min,
            range_km,
            tail_arm_m,
            htail_area_m2,
            vtail_area_m2,
            htail_volume_vh,
            vtail_volume_vv,
            cg_mac_frac,
            neutral_point_mac_frac,
            static_margin_pct,
            stability_status,
            load_factor_g,
            root_bending_moment_nm,
            spar_od_mm: spar_od_m * 1000.0,
            spar_id_mm: spar_id_m * 1000.0,
            spar_peak_stress_mpa,
            spar_carbon_sf,
            spar_material_id: spar_mat.id.clone(),
            spar_material_name: spar_mat.name.clone(),
            spar_mass_g,
            spar_tip_deflection_mm,
            rate_of_climb_ms,
            turn_radius_30deg_m,
            vtol_hover_power_w,
            vtol_disk_loading_pa,
            rf_rx_power_10km_dbm,
            polar_curve,
            taper_ratio: taper,
            washout_deg,
            peak_cl_span_frac: ll.peak_cl_span_frac,
            tip_stall_status: ll.tip_stall_status,
            spanwise_stations: ll.stations,
            lsb_regime_warning,
            cruise_current_a,
            peak_current_a,
            esc_min_rating_a,
            battery_max_cont_a,
            motor_rpm_loaded,
            prop_tip_mach,
            aileron_servo_kg_cm,
            elevator_servo_kg_cm,
            rudder_servo_kg_cm,
            cn_beta_per_rad,
            inertia_ixx_kgm2,
            inertia_iyy_kgm2,
            inertia_izz_kgm2,
            spar_first_mode_hz,
            motor_1p_hz,
            prop_bpf_hz,
            vibration_status,
            fresnel_r1_10km_m,
            fresnel_clearance_60pct_m,
            rf_fade_margin_db,
            rf_link_status,
            mission_timeline,
            peak_motor_temp_c,
            min_loaded_voltage_v,
            panel_bl: PanelBlSolver::solve(&cfg.airfoil, cfg.aoa_deg, re_flight, 36)?,
            propulsion: PropulsionSolver::analyze_uav_propulsion(
                &PropulsionConfig {
                    battery_mah: (battery_wh / 22.2) * 1000.0,
                    ..PropulsionConfig::default()
                },
                weight_n,
                drag_3d_n,
                cfg.velocity_ms,
                rho,
                a_sound,
            ),
            vlm3d: Vlm3DSolver::solve(&Vlm3DConfig {
                wing_span_m: cfg.span_m,
                wing_chord_mean_m: cfg.chord_m,
                taper_ratio: taper,
                sweep_deg: 4.0,
                dihedral_deg: 3.0,
                washout_deg,
                alpha_l0_deg: airfoil.zero_lift_aoa_rad().to_degrees(),
                tail_arm_m,
                htail_span_m: cfg.span_m * 0.36,
                htail_chord_m: htail_area_m2 / (cfg.span_m * 0.36),
                cg_mac_frac,
                aoa_deg: cfg.aoa_deg,
            })?,
        };

        // İsteğe bağlı tam 3B hacimsel D3Q19 TRT-LBM + Smagorinsky LES CFD çözümü
        let cfd3d = if cfg.enable_cfd3d {
            let c3 = Cfd3DSolver::run(&Cfd3DConfig {
                airfoil: cfg.airfoil.clone(),
                aoa_deg: cfg.aoa_deg,
                velocity_ms: cfg.velocity_ms,
                chord_m: cfg.chord_m,
                span_m: cfg.span_m,
                altitude_m: cfg.altitude_m,
                taper_ratio: taper,
                sweep_deg: 4.0,
                dihedral_deg: 3.0,
                washout_deg,
                tail_arm_m,
                nx: cfg.cfd3d_nx,
                ny: cfg.cfd3d_ny,
                nz: cfg.cfd3d_nz,
                steps: cfg.cfd3d_steps,
            })?;
            caveats.push(format!(
                "3D D3Q19 TRT-LBM hacimsel CFD ({}x{}x{} = {} voksel, Re_3D≈{:.0}) tam İHA (gövde+kanat+kuyruk+winglet) etrafında Q-kriteri girdap çekirdeklerini çözer; ince sınır tabaka sürtünmesi için XFOIL Panel+BL verisi esastır.",
                c3.nx, c3.ny, c3.nz, c3.total_voxels, c3.reynolds_resolved
            ));
            Some(c3)
        } else {
            caveats.push(
                "Tam 3B voksel CFD (--cfd3d) devre dışı; 3B akış kanat ucu girdapları ve Trefftz enine iz düzlemi 3D VLM Biot-Savart ile hesaplanmıştır.".to_string()
            );
            None
        };

        Ok(FlowSimulationResult {
            airfoil_code: airfoil.code,
            aoa_deg: cfg.aoa_deg,
            velocity_ms: cfg.velocity_ms,
            chord_m: cfg.chord_m,
            span_m: cfg.span_m,
            altitude_m: cfg.altitude_m,
            nx,
            ny,
            steps: cfg.steps,
            chord_cells,
            dx_m,
            dt_s,
            rho_kg_m3: rho,
            pressure_pa: press_pa,
            temperature_k: temp_k,
            speed_of_sound_ms: a_sound,
            dynamic_viscosity_pa_s: mu,
            dynamic_pressure_pa: q_inf,
            mach_number: mach,
            reynolds_flight: re_flight,
            reynolds_lbm_resolved: re_lbm_resolved,
            tau_base,
            u_lattice: u_lb,
            cl,
            cd,
            cl_cd_ratio,
            cl_thin_airfoil_ref: cl_thin_ref,
            lift_n,
            drag_n,
            z7_dimensional_audit_passed: true,
            incompressible_regime_ok: mach < 0.30,
            mass_conservation_rel_error: mass_err_rel,
            max_divergence: max_div,
            solid_cell_count: solid_count,
            converged,
            model_caveats: caveats,
            history,
            solid_mask: solid,
            ux_ms,
            uy_ms,
            speed_ms,
            vorticity_1_s,
            cp,
            airfoil_contour_cells,
            uav,
            cfd3d,
        })
    }

    fn quick_diagnostics(f: &[f64], solid: &[u8], nx: usize, ny: usize) -> (f64, f64) {
        let mut m_in = 0.0;
        let mut m_out = 0.0;
        let mut max_u = 0.0_f64;
        for y in 1..(ny - 1) {
            let b_in = (y * nx + 1) * 9;
            let mut ux_in = 0.0;
            for q in 0..9 {
                ux_in += f[b_in + q] * (CX[q] as f64);
            }
            m_in += ux_in;

            let b_out = (y * nx + (nx - 2)) * 9;
            let mut ux_out = 0.0;
            for q in 0..9 {
                ux_out += f[b_out + q] * (CX[q] as f64);
            }
            m_out += ux_out;
        }
        for (idx, &is_solid) in solid.iter().enumerate() {
            if is_solid == 1 {
                continue;
            }
            let b = idx * 9;
            let mut rho = 0.0;
            let mut ux = 0.0;
            let mut uy = 0.0;
            for q in 0..9 {
                let fq = f[b + q];
                rho += fq;
                ux += fq * (CX[q] as f64);
                uy += fq * (CY[q] as f64);
            }
            if rho > 1e-6 {
                let u = ((ux * ux + uy * uy) / (rho * rho)).sqrt();
                if u > max_u {
                    max_u = u;
                }
            }
        }
        let rel = if m_in.abs() > 1e-9 {
            ((m_out - m_in) / m_in).abs()
        } else {
            0.0
        };
        (rel, max_u)
    }
}

impl FlowSimulationResult {
    /// ParaView / VisIt ile doğrudan açılabilen Legacy VTK (STRUCTURED_POINTS) çıktısı üretir
    pub fn to_vtk_legacy(&self) -> String {
        let n = self.nx * self.ny;
        let mut out = String::with_capacity(n * 48);
        out.push_str("# vtk DataFile Version 3.0\n");
        out.push_str(&format!(
            "Citadel-Math 2D LBM Flow: {} AoA={}deg U={}m/s\n",
            self.airfoil_code, self.aoa_deg, self.velocity_ms
        ));
        out.push_str("ASCII\n");
        out.push_str("DATASET STRUCTURED_POINTS\n");
        out.push_str(&format!("DIMENSIONS {} {} 1\n", self.nx, self.ny));
        out.push_str("ORIGIN 0.0 0.0 0.0\n");
        out.push_str(&format!("SPACING {:.6} {:.6} 1.0\n", self.dx_m, self.dx_m));
        out.push_str(&format!("POINT_DATA {}\n", n));

        out.push_str("VECTORS velocity_m_s float\n");
        for i in 0..n {
            out.push_str(&format!("{:.5} {:.5} 0.0\n", self.ux_ms[i], self.uy_ms[i]));
        }

        out.push_str("SCALARS speed_m_s float 1\nLOOKUP_TABLE default\n");
        for &v in &self.speed_ms {
            out.push_str(&format!("{:.5}\n", v));
        }

        out.push_str("SCALARS vorticity_1_s float 1\nLOOKUP_TABLE default\n");
        for &w in &self.vorticity_1_s {
            out.push_str(&format!("{:.4}\n", w));
        }

        out.push_str("SCALARS pressure_cp float 1\nLOOKUP_TABLE default\n");
        for &c in &self.cp {
            out.push_str(&format!("{:.5}\n", c));
        }

        out.push_str("SCALARS solid_mask int 1\nLOOKUP_TABLE default\n");
        for &s in &self.solid_mask {
            out.push_str(&format!("{}\n", s));
        }

        out
    }

    /// SolidWorks / Fusion 360 / 3D yazıcı uyumlu su-geçirmez (watertight) ASCII STL 3D kanat ihracı [mm]
    pub fn to_wing_stl(&self) -> String {
        let airfoil = Naca4Airfoil::parse(&self.airfoil_code)
            .unwrap_or_else(|_| Naca4Airfoil::parse("2412").unwrap());
        let contour = airfoil.contour_points(40); // kapalı kontur (80 nokta)
        let m = contour.len();
        let n_span = 16usize; // açıklık boyunca 16 dilim (taper + washout için)
        let taper = self.uav.taper_ratio.clamp(0.35, 1.0);
        let c_root_mm = ((2.0 * self.chord_m) / (1.0 + taper)) * 1000.0;
        let half_span_mm = self.span_m * 500.0;
        let aoa_root = self.aoa_deg.to_radians();
        let washout_rad = self.uav.washout_deg.to_radians();

        let section_pts = |z_frac: f64| -> Vec<[f64; 3]> {
            let abs_z = z_frac.abs();
            let c = c_root_mm * (1.0 - (1.0 - taper) * abs_z);
            let alpha = aoa_root + washout_rad * abs_z;
            let ca = alpha.cos();
            let sa = alpha.sin();
            let z = z_frac * half_span_mm;
            contour
                .iter()
                .map(|&[xl, yl]| {
                    let xr = (xl - 0.25) * c;
                    let yr = yl * c;
                    [xr * ca + yr * sa, -xr * sa + yr * ca, z]
                })
                .collect()
        };

        let mut out = String::with_capacity(m * n_span * 240);
        let solid_name = self.airfoil_code.replace(' ', "_");
        out.push_str(&format!("solid CitadelMath_Wing_{}\n", solid_name));

        let push_tri = |buf: &mut String, a: [f64; 3], b: [f64; 3], c: [f64; 3]| {
            let ux = b[0] - a[0];
            let uy = b[1] - a[1];
            let uz = b[2] - a[2];
            let vx = c[0] - a[0];
            let vy = c[1] - a[1];
            let vz = c[2] - a[2];
            let mut nx = uy * vz - uz * vy;
            let mut ny = uz * vx - ux * vz;
            let mut nz = ux * vy - uy * vx;
            let len = (nx * nx + ny * ny + nz * nz).sqrt();
            if len > 1e-12 {
                nx /= len;
                ny /= len;
                nz /= len;
            }
            buf.push_str(&format!(
                "  facet normal {:.6e} {:.6e} {:.6e}\n    outer loop\n      vertex {:.4} {:.4} {:.4}\n      vertex {:.4} {:.4} {:.4}\n      vertex {:.4} {:.4} {:.4}\n    endloop\n  endfacet\n",
                nx, ny, nz, a[0], a[1], a[2], b[0], b[1], b[2], c[0], c[1], c[2]
            ));
        };

        let mut rings = Vec::with_capacity(n_span + 1);
        for s in 0..=n_span {
            let zf = -1.0 + 2.0 * (s as f64) / (n_span as f64);
            rings.push(section_pts(zf));
        }

        for s in 0..n_span {
            let r0 = &rings[s];
            let r1 = &rings[s + 1];
            for i in 0..m {
                let j = (i + 1) % m;
                push_tri(&mut out, r0[i], r0[j], r1[j]);
                push_tri(&mut out, r0[i], r1[j], r1[i]);
            }
        }

        // Kanat ucu kapakları (su-geçirmez / watertight)
        for &(ring_idx, flip) in &[(0usize, true), (n_span, false)] {
            let r = &rings[ring_idx];
            let mut cx = 0.0;
            let mut cy = 0.0;
            let cz = r[0][2];
            for p in r {
                cx += p[0];
                cy += p[1];
            }
            let center = [cx / (m as f64), cy / (m as f64), cz];
            for i in 0..m {
                let j = (i + 1) % m;
                if flip {
                    push_tri(&mut out, center, r[j], r[i]);
                } else {
                    push_tri(&mut out, center, r[i], r[j]);
                }
            }
        }

        out.push_str(&format!("endsolid CitadelMath_Wing_{}\n", solid_name));
        out
    }
}

struct LiftingLineSolution {
    cl_3d: f64,
    cd_induced: f64,
    oswald_e: f64,
    root_bending_moment_nm: f64,
    peak_cl_span_frac: f64,
    tip_stall_status: String,
    stations: Vec<SpanwiseStation>,
}

impl LbmFlowSolver {
    /// 15-Mod Simetrik Prandtl-Glauert 3D Kaldırma Çizgisi (Lifting-Line) Çözücüsü
    #[allow(clippy::too_many_arguments)]
    fn solve_glauert_lifting_line(
        span_m: f64,
        c_root: f64,
        taper: f64,
        aoa_root_rad: f64,
        alpha_l0_rad: f64,
        washout_rad: f64,
        wing_area_m2: f64,
        q_inf: f64,
        load_factor_g: f64,
        weight_n: f64,
    ) -> LiftingLineSolution {
        const N: usize = 15; // tek harmonikler: 1, 3, 5, ..., 29
        let a0 = 2.0 * std::f64::consts::PI;
        let ar = (span_m * span_m) / wing_area_m2;

        let mut mat = [[0.0_f64; N]; N];
        let mut rhs = [0.0_f64; N];

        for i in 0..N {
            // theta in (0, pi/2] (simetrik yarım kanat: 0=uç, pi/2=kök)
            let theta = ((i + 1) as f64) * (std::f64::consts::PI * 0.5) / (N as f64);
            let y_norm = theta.cos(); // 0=kök (pi/2), 1=uç (0)
            let c_local = c_root * (1.0 - (1.0 - taper) * y_norm);
            let mu = (a0 * c_local) / (4.0 * span_m);
            let sin_t = theta.sin();
            let alpha_eff = (aoa_root_rad + washout_rad * y_norm) - alpha_l0_rad;
            rhs[i] = mu * alpha_eff * sin_t;
            for (j, cell) in mat[i].iter_mut().enumerate() {
                let n = (2 * j + 1) as f64;
                *cell = (n * theta).sin() * (mu * n + sin_t);
            }
        }

        // Kısmi eksen seçmeli (partial pivoting) Gauss eliminasyonu
        let mut a_coeff = [0.0_f64; N];
        for col in 0..N {
            let mut piv = col;
            let mut max_v = mat[col][col].abs();
            for (row, rdata) in mat.iter().enumerate().skip(col + 1) {
                if rdata[col].abs() > max_v {
                    max_v = rdata[col].abs();
                    piv = row;
                }
            }
            if piv != col {
                mat.swap(col, piv);
                rhs.swap(col, piv);
            }
            let diag = mat[col][col];
            if diag.abs() < 1e-14 {
                continue;
            }
            let piv_row = mat[col];
            for row in (col + 1)..N {
                let factor = mat[row][col] / diag;
                rhs[row] -= factor * rhs[col];
                for (dst, &src) in mat[row][col..].iter_mut().zip(&piv_row[col..]) {
                    *dst -= factor * src;
                }
            }
        }
        for i in (0..N).rev() {
            let mut sum = rhs[i];
            for k in (i + 1)..N {
                sum -= mat[i][k] * a_coeff[k];
            }
            let diag = mat[i][i];
            a_coeff[i] = if diag.abs() > 1e-14 { sum / diag } else { 0.0 };
        }

        let a1 = a_coeff[0];
        let cl_3d = std::f64::consts::PI * ar * a1;
        let mut sum_n_a2 = 0.0_f64;
        for (j, &aj) in a_coeff.iter().enumerate() {
            let n = (2 * j + 1) as f64;
            sum_n_a2 += n * aj * aj;
        }
        let cd_induced = std::f64::consts::PI * ar * sum_n_a2;
        let oswald_e = if sum_n_a2 > 1e-14 && a1.abs() > 1e-12 {
            ((a1 * a1) / sum_n_a2).clamp(0.55, 1.0)
        } else {
            0.85
        };

        // 21 istasyonda (kök y=0 -> uç y=b/2) açıklık boyunca c_l(y), L'(y), V(y), M(y)
        let m_pts = 21usize;
        let half_b = span_m * 0.5;
        let dy = half_b / ((m_pts - 1) as f64);
        let mut stations = Vec::with_capacity(m_pts);
        let mut peak_cl = f64::NEG_INFINITY;
        let mut peak_y_norm = 0.0_f64;

        let lift_1g = (q_inf * wing_area_m2 * cl_3d).abs().max(1e-6);
        let design_scale = (load_factor_g * weight_n.max(lift_1g)) / lift_1g;

        for k in 0..m_pts {
            let y_norm = (k as f64) / ((m_pts - 1) as f64);
            let theta = y_norm.clamp(0.0, 1.0).acos();
            let c_local = c_root * (1.0 - (1.0 - taper) * y_norm);
            let mut gamma_dimless = 0.0_f64;
            for (j, &aj) in a_coeff.iter().enumerate() {
                let n = (2 * j + 1) as f64;
                gamma_dimless += aj * (n * theta).sin();
            }
            // Yerel c_l(y) = (4 * b / c(y)) * sum(A_n sin(n*theta))
            let cl_local = if y_norm >= 0.9999 {
                0.0
            } else {
                (4.0 * span_m / c_local) * gamma_dimless
            };
            if cl_local > peak_cl {
                peak_cl = cl_local;
                peak_y_norm = y_norm;
            }
            let lift_n_m = q_inf * c_local * cl_local;
            stations.push(SpanwiseStation {
                y_norm,
                chord_m: c_local,
                cl_local,
                lift_n_m,
                shear_n: 0.0,
                bending_nm: 0.0,
            });
        }

        // Uçtan köke doğru kesme kuvveti V(y) ve eğilme momenti M(y) trapez integrasyonu (n-G yükünde)
        for k in (0..(m_pts - 1)).rev() {
            let l0 = stations[k].lift_n_m.abs() * design_scale;
            let l1 = stations[k + 1].lift_n_m.abs() * design_scale;
            stations[k].shear_n = stations[k + 1].shear_n + 0.5 * (l0 + l1) * dy;
            stations[k].bending_nm =
                stations[k + 1].bending_nm + 0.5 * (stations[k].shear_n + stations[k + 1].shear_n) * dy;
        }

        let root_bending_moment_nm = stations[0].bending_nm;
        let tip_stall_status = if peak_y_norm <= 0.55 {
            format!("KÖKTEN STALL (GÜVENLİ · zirve %{:.0} açıklıkta)", peak_y_norm * 100.0)
        } else if peak_y_norm <= 0.72 {
            format!("ORTA KANAT (DİKKAT · zirve %{:.0} açıklıkta)", peak_y_norm * 100.0)
        } else {
            format!("UÇTAN STALL RİSKİ! (zirve %{:.0} — washout artırın)", peak_y_norm * 100.0)
        };

        LiftingLineSolution {
            cl_3d,
            cd_induced,
            oswald_e,
            root_bending_moment_nm,
            peak_cl_span_frac: peak_y_norm,
            tip_stall_status,
            stations,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_naca4_parse_and_thin_airfoil_reference() {
        let sym = Naca4Airfoil::parse("0012").unwrap();
        assert_eq!(sym.max_camber, 0.0);
        assert!((sym.thickness - 0.12).abs() < 1e-12);
        assert!(sym.thin_airfoil_cl(0.0).abs() < 1e-12);

        let cambered = Naca4Airfoil::parse("NACA 2412").unwrap();
        assert!((cambered.max_camber - 0.02).abs() < 1e-12);
        assert!((cambered.camber_pos - 0.4).abs() < 1e-12);
        // NACA 2412 zero-lift AoA is ~ -2.07 deg -> C_L(0 deg) ≈ 0.227
        let cl0 = cambered.thin_airfoil_cl(0.0);
        assert!(cl0 > 0.18 && cl0 < 0.28, "NACA 2412 thin-airfoil C_L(0) unexpected: {}", cl0);
    }

    #[test]
    fn test_flow_rejects_compressible_mach_regime() {
        let cfg = FlowConfig {
            velocity_ms: 150.0, // Ma ~ 0.44 >= 0.30
            nx: 100,
            ny: 44,
            steps: 150,
            ..FlowConfig::default()
        };
        let err = LbmFlowSolver::run(&cfg).unwrap_err();
        assert!(err.contains("REJİM İHLALİ"), "Expected regime rejection, got: {}", err);
    }

    #[test]
    fn test_naca0012_zero_aoa_symmetry_and_mass_conservation() {
        let cfg = FlowConfig {
            airfoil: "0012".to_string(),
            aoa_deg: 0.0,
            velocity_ms: 15.0,
            chord_m: 0.25,
            span_m: 1.0,
            altitude_m: 0.0,
            nx: 110,
            ny: 46,
            steps: 300,
            ..FlowConfig::default()
        };
        let res = LbmFlowSolver::run(&cfg).unwrap();
        assert!(res.z7_dimensional_audit_passed);
        assert!(res.incompressible_regime_ok);
        assert!(res.cl.abs() < 0.08, "Symmetric NACA 0012 at 0° AoA should have ~0 lift, got C_L={}", res.cl);
        assert!(res.cd > 0.0, "Drag must be positive (2nd law), got C_D={}", res.cd);
        assert!(res.mass_conservation_rel_error < 0.05, "Mass conservation error too high: {}", res.mass_conservation_rel_error);
    }

    #[test]
    fn test_naca2412_positive_lift_and_vtk_export() {
        let cfg = FlowConfig {
            airfoil: "2412".to_string(),
            aoa_deg: 6.0,
            velocity_ms: 20.0,
            chord_m: 0.25,
            span_m: 1.8,
            altitude_m: 500.0,
            nx: 120,
            ny: 48,
            steps: 350,
            ..FlowConfig::default()
        };
        let res = LbmFlowSolver::run(&cfg).unwrap();
        assert!(res.cl > 0.15, "NACA 2412 at 6° AoA must produce positive lift, got C_L={}", res.cl);
        assert!(res.lift_n > 0.0 && res.drag_n > 0.0);
        assert!(res.uav.static_margin_pct > 5.0 && res.uav.static_margin_pct < 20.0);
        assert!(res.uav.stall_speed_ms > 5.0 && res.uav.stall_speed_ms < res.velocity_ms);
        assert!(res.uav.spar_carbon_sf > 1.5, "Carbon spar SF too low: {}", res.uav.spar_carbon_sf);
        assert_eq!(res.uav.spanwise_stations.len(), 21);
        assert!(res.uav.peak_cl_span_frac <= 0.65, "Washout -2° should keep peak c_l inboard, got {}", res.uav.peak_cl_span_frac);
        assert!(res.uav.esc_min_rating_a > res.uav.peak_current_a);
        assert!(res.uav.aileron_servo_kg_cm > 0.0 && res.uav.elevator_servo_kg_cm > 0.0);
        assert!(res.uav.cn_beta_per_rad > 0.05, "Positive directional stability C_n_beta required");
        assert!(res.uav.spar_first_mode_hz > 5.0 && res.uav.fresnel_r1_10km_m > 10.0);
        assert!(res.uav.mission_timeline.len() >= 10, "Mission timeline must have >= 10 time points");
        assert!(res.uav.min_loaded_voltage_v < 24.5 && res.uav.peak_motor_temp_c > 20.0);
        let stl = res.to_wing_stl();
        assert!(stl.starts_with("solid CitadelMath_Wing_"));
        assert!(stl.contains("facet normal"));
        assert!(stl.trim_end().ends_with("endsolid CitadelMath_Wing_NACA_2412"));
        let vtk = res.to_vtk_legacy();
        assert!(vtk.contains("DATASET STRUCTURED_POINTS"));
        assert!(vtk.contains("VECTORS velocity_m_s float"));
        assert!(vtk.contains("SCALARS vorticity_1_s float 1"));
    }
}
