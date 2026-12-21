// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
// Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
// Matematik Çekirdeği — Saf Rust 3D D3Q19 TRT-LBM + Smagorinsky LES Hacimsel İHA CFD Çözücüsü
//
// AGENTS.md Değişmez 1 (Z^7), Değişmez 2 (Korunum & Ma < 0.30), Değişmez 4 (Sayısal Gerçeklik)
// ve Değişmez 5 (Dürüstlük) uyarınca #![forbid(unsafe_code)] ile yazılmıştır.
//
// Özellikler:
//   - 19 yönlü 3B D3Q19 kafesi (c_s^2 = 1/3), sihirli TRT çarpışma (Lambda = 1/4) + Smagorinsky LES
//   - Gerçek 3B İHA voksel geometrisi: NACA profil (taper + sweep + dihedral + washout + AoA),
//     aerodinamik gövde, kuyruk bomu, yatay/dikey kuyruk ve winglet'ler
//   - 3B Q-Kriteri girdap çekirdeği tespiti (Q = 0.5*(||Omega||^2 - ||S||^2) > 0)
//   - 3 dik eksenli (XY, XZ, YZ) 3B CFD kesitleri + tam 3B ParaView STRUCTURED_POINTS .vtk ihracı

use crate::flow::{Naca4Airfoil, sutherland_air_viscosity};
use crate::simulator::AtmosphereModel;
use serde::{Deserialize, Serialize};

/// D3Q19 ayrık hız vektörleri (cx, cy, cz): x=akış, y=düşey(+yukarı), z=açıklık(+sağ kanat)
const CX: [i32; 19] = [
    0, 1, -1, 0, 0, 0, 0, 1, -1, 1, -1, 1, -1, 1, -1, 0, 0, 0, 0,
];
const CY: [i32; 19] = [
    0, 0, 0, 1, -1, 0, 0, 1, -1, -1, 1, 0, 0, 0, 0, 1, -1, 1, -1,
];
const CZ: [i32; 19] = [
    0, 0, 0, 0, 0, 1, -1, 0, 0, 0, 0, 1, -1, -1, 1, 1, -1, -1, 1,
];

/// D3Q19 kafes ağırlıkları (toplam = 1.0, izotropik dördüncü derece tensör)
const W: [f64; 19] = [
    1.0 / 3.0,
    1.0 / 18.0, 1.0 / 18.0, 1.0 / 18.0, 1.0 / 18.0, 1.0 / 18.0, 1.0 / 18.0,
    1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0,
    1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0, 1.0 / 36.0,
];

/// Yarım-yol geri sekme (half-way bounce-back) karşıt yön indeksleri
const OPP: [usize; 19] = [
    0, 2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11, 14, 13, 16, 15, 18, 17,
];

/// 3D D3Q19 Hacimsel CFD Yapılandırması
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Cfd3DConfig {
    pub airfoil: String,
    pub aoa_deg: f64,
    pub velocity_ms: f64,
    pub chord_m: f64,
    pub span_m: f64,
    pub altitude_m: f64,
    pub taper_ratio: f64,
    pub sweep_deg: f64,
    pub dihedral_deg: f64,
    pub washout_deg: f64,
    pub tail_arm_m: f64,
    pub nx: usize,
    pub ny: usize,
    pub nz: usize,
    pub steps: usize,
}

impl Default for Cfd3DConfig {
    fn default() -> Self {
        Self {
            airfoil: "2412".to_string(),
            aoa_deg: 6.0,
            velocity_ms: 20.0,
            chord_m: 0.25,
            span_m: 1.8,
            altitude_m: 500.0,
            taper_ratio: 0.75,
            sweep_deg: 4.0,
            dihedral_deg: 3.0,
            washout_deg: -2.0,
            tail_arm_m: 0.65,
            nx: 72,
            ny: 32,
            nz: 56,
            steps: 160,
        }
    }
}

/// 3B Hacimden Çıkarılmış Ortogonal 2B Kesit Düzlemi (XY, XZ veya YZ)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Cfd3DSlice {
    /// "xy_span" | "xz_planform" | "yz_wake"
    pub plane: String,
    pub n_u: usize,
    pub n_v: usize,
    /// Sabit eksenin fiziksel konumu [m] (kök 1/4-veter referanslı)
    pub plane_coord_m: f64,
    pub u_min_m: f64,
    pub u_max_m: f64,
    pub v_min_m: f64,
    pub v_max_m: f64,
    pub solid_mask: Vec<u8>,
    pub speed_ms: Vec<f64>,
    /// Düzleme dik girdaplık bileşeni [1/s]
    pub vorticity_1_s: Vec<f64>,
    pub max_abs_vorticity: f64,
}

/// 3D D3Q19 Hacimsel CFD Çözüm Sonucu (JSON + WebGL + Tam 3B ParaView VTK)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Cfd3DResult {
    pub nx: usize,
    pub ny: usize,
    pub nz: usize,
    pub steps: usize,
    pub total_voxels: usize,
    pub solid_voxels: usize,
    pub dx_m: f64,
    pub dt_s: f64,
    pub reynolds_resolved: f64,
    pub cl_3d_cfd: f64,
    pub cd_3d_cfd: f64,
    pub mass_conservation_rel_error: f64,
    pub max_divergence: f64,
    pub converged: bool,
    /// Fiziksel domain sınırları (kök 1/4-veter referanslı, rüzgar ekseninde)
    pub x_min_m: f64,
    pub x_max_m: f64,
    pub y_min_m: f64,
    pub y_max_m: f64,
    pub z_min_m: f64,
    pub z_max_m: f64,
    /// 3B Q-Kriteri girdap çekirdeği noktaları: [x_m, y_span_m, z_up_m, q_norm, omega_x_sign]
    pub q_iso_voxels: Vec<[f64; 5]>,
    /// 3 Dik Eksenli 3B CFD Kesitleri
    pub slice_xy: Cfd3DSlice,
    pub slice_xz: Cfd3DSlice,
    pub slice_yz: Cfd3DSlice,
    /// Tam 3B hacim alanları sadece VTK yazımı için bellekte tutulur (JSON şişmesin diye skip)
    #[serde(skip)]
    pub vol_solid: Vec<u8>,
    #[serde(skip)]
    pub vol_ux_ms: Vec<f32>,
    #[serde(skip)]
    pub vol_uy_ms: Vec<f32>,
    #[serde(skip)]
    pub vol_uz_ms: Vec<f32>,
    #[serde(skip)]
    pub vol_q_crit: Vec<f32>,
    #[serde(skip)]
    pub vol_vort_x: Vec<f32>,
}

pub struct Cfd3DSolver;

impl Cfd3DSolver {
    #[inline]
    fn idx3(x: usize, y: usize, z: usize, nx: usize, ny: usize) -> usize {
        (z * ny + y) * nx + x
    }

    #[inline]
    fn feq(q: usize, rho: f64, ux: f64, uy: f64, uz: f64) -> f64 {
        let cu = (CX[q] as f64) * ux + (CY[q] as f64) * uy + (CZ[q] as f64) * uz;
        let u2 = ux * ux + uy * uy + uz * uz;
        W[q] * rho * (1.0 + 3.0 * cu + 4.5 * cu * cu - 1.5 * u2)
    }

    /// 3B D3Q19 TRT-LBM + Smagorinsky LES tam hacimsel İHA akış çözücüsü
    pub fn run(cfg: &Cfd3DConfig) -> Result<Cfd3DResult, String> {
        let airfoil = Naca4Airfoil::parse(&cfg.airfoil)?;
        let nx = cfg.nx.clamp(48, 120);
        let ny = cfg.ny.clamp(24, 64);
        let nz = cfg.nz.clamp(36, 96);
        let steps = cfg.steps.clamp(60, 500);
        let n_cells = nx * ny * nz;

        let (rho_air, _p_air, temp_k, a_sound) = AtmosphereModel::state_at(cfg.altitude_m);
        let mach = cfg.velocity_ms / a_sound;
        if mach >= 0.30 {
            return Err(format!(
                "3D D3Q19 LBM sıkıştırılamazlık sınırı aşıldı: Ma={:.3} >= 0.30.",
                mach
            ));
        }

        // Fiziksel domain: açıklık tam oturacak ve uçlarda boşluk bırakacak şekilde izotropik dx_m
        // Domain boyutları: Z = 1.48 * span, X = (nx/nz) * Z, Y = (ny/nz) * Z
        let dom_z = 1.48 * cfg.span_m;
        let dx_m = dom_z / ((nz - 1) as f64);
        let dom_x = dx_m * ((nx - 1) as f64);
        let dom_y = dx_m * ((ny - 1) as f64);

        // Kök 1/4-veterin domain içindeki konumu (rüzgar ekseninde x=0.25*c referanslı)
        let x_qc_cell = (nx as f64) * 0.30;
        let y_mid_cell = ((ny - 1) as f64) * 0.50;
        let z_mid_cell = ((nz - 1) as f64) * 0.50;

        let x_qc_m = 0.25 * cfg.chord_m;
        let x_min_m = x_qc_m - x_qc_cell * dx_m;
        let x_max_m = x_min_m + dom_x;
        let y_min_m = -y_mid_cell * dx_m;
        let y_max_m = y_min_m + dom_y;
        let z_min_m = -z_mid_cell * dx_m;
        let z_max_m = z_min_m + dom_z;

        // 1. Tam 3B İHA Voksel Geometrisi (Ana Kanat + Gövde + Kuyruk Bomu + Yatay/Dikey Kuyruk + Winglet)
        let mut solid = vec![0u8; n_cells];
        let mut solid_voxels = 0usize;
        let taper = cfg.taper_ratio.clamp(0.35, 1.0);
        let c_root = (2.0 * cfg.chord_m) / (1.0 + taper);
        let half_b = 0.5 * cfg.span_m;
        let sweep_tan = cfg.sweep_deg.to_radians().tan();
        let dih_tan = cfg.dihedral_deg.to_radians().tan();
        let aoa_rad = cfg.aoa_deg.to_radians();
        let wash_rad = cfg.washout_deg.to_radians();
        let tail_arm = cfg.tail_arm_m.min(dom_x * 0.52);

        for iz in 2..(nz - 2) {
            let z_span = ((iz as f64) - z_mid_cell) * dx_m;
            let abs_z = z_span.abs();
            let z_frac = abs_z / half_b;

            for iy in 2..(ny - 2) {
                let y_up = ((iy as f64) - y_mid_cell) * dx_m;
                for ix in 4..(nx - 6) {
                    let x_rel = ((ix as f64) - x_qc_cell) * dx_m; // 0 = root quarter-chord
                    let mut is_solid = false;

                    // A) Ana Kanat (taper, sweep, dihedral, washout, AoA, gerçek NACA kalınlık+kambur)
                    if abs_z <= half_b {
                        let c_loc = c_root * (1.0 - (1.0 - taper) * z_frac);
                        let x_sw = abs_z * sweep_tan;
                        let y_dih = abs_z * dih_tan;
                        let alpha_loc = aoa_rad + wash_rad * z_frac;
                        let ca = alpha_loc.cos();
                        let sa = alpha_loc.sin();
                        let dx_w = x_rel - x_sw;
                        let dy_w = y_up - y_dih;
                        // Rüzgar ekseninden yerel profil eksenine dön (+alpha_loc)
                        let xr = (dx_w * ca - dy_w * sa) / c_loc + 0.25;
                        let yr = (dx_w * sa + dy_w * ca) / c_loc;
                        // Kaba 3B ızgarada kanadın en az ~1.6 voksel kalınlıkta çözünmesi için ince alt sınır
                        if (0.0..=1.0).contains(&xr) {
                            let (yc, _) = airfoil.camber_and_slope(xr);
                            let yt_eff = airfoil.half_thickness(xr).max(0.75 * dx_m / c_loc);
                            if (yr - yc).abs() <= yt_eff {
                                is_solid = true;
                            }
                        }
                    }

                    // B) Winglet'ler (kanat uçlarında yukarı doğru)
                    if !is_solid && (abs_z - half_b).abs() <= 0.85 * dx_m {
                        let x_tip = half_b * sweep_tan;
                        let y_tip = half_b * dih_tan;
                        let h_w = 0.42 * cfg.chord_m;
                        if y_up >= y_tip && y_up <= y_tip + h_w {
                            let hf = (y_up - y_tip) / h_w;
                            let x_le_w = x_tip - 0.15 * cfg.chord_m + 0.22 * cfg.chord_m * hf;
                            let c_w = cfg.chord_m * (0.55 - 0.28 * hf);
                            if x_rel >= x_le_w && x_rel <= x_le_w + c_w {
                                is_solid = true;
                            }
                        }
                    }

                    // C) Aerodinamik Gövde Podu + Karbon Kuyruk Bomu
                    if !is_solid && x_rel >= -1.05 * cfg.chord_m && x_rel <= tail_arm + 0.25 * cfg.chord_m {
                        let r_fuse = if x_rel < 0.72 * cfg.chord_m {
                            let s = (x_rel + 1.05 * cfg.chord_m) / (1.77 * cfg.chord_m);
                            let profile = (std::f64::consts::PI * s.clamp(0.0, 1.0)).sin().powf(0.65);
                            (0.21 * cfg.chord_m * profile).max(0.65 * dx_m)
                        } else {
                            (0.055 * cfg.chord_m).max(0.60 * dx_m)
                        };
                        let y_c = if x_rel < 0.72 * cfg.chord_m { -0.04 * cfg.chord_m } else { 0.0 };
                        if (y_up - y_c).hypot(z_span) <= r_fuse {
                            is_solid = true;
                        }
                    }

                    // D) Yatay & Dikey Kuyruk
                    if !is_solid {
                        let ht_half = 0.19 * cfg.span_m;
                        let ht_c = 0.42 * cfg.chord_m;
                        if abs_z <= ht_half
                            && x_rel >= tail_arm - 0.25 * ht_c
                            && x_rel <= tail_arm + 0.75 * ht_c
                            && (y_up - 0.02 * cfg.chord_m).abs() <= 0.65 * dx_m
                        {
                            is_solid = true;
                        }
                        if abs_z <= 0.65 * dx_m
                            && y_up >= 0.0
                            && y_up <= 0.56 * cfg.chord_m
                        {
                            let hf = y_up / (0.56 * cfg.chord_m);
                            let x_v0 = tail_arm - 0.15 * cfg.chord_m + 0.20 * cfg.chord_m * hf;
                            let c_v = cfg.chord_m * (0.48 - 0.22 * hf);
                            if x_rel >= x_v0 && x_rel <= x_v0 + c_v {
                                is_solid = true;
                            }
                        }
                    }

                    if is_solid {
                        solid[Self::idx3(ix, iy, iz, nx, ny)] = 1;
                        solid_voxels += 1;
                    }
                }
            }
        }

        // 2. Kafes Birimleri & TRT + Smagorinsky LES Parametreleri
        let u_lb = 0.06_f64;
        let dt_s = dx_m * (u_lb / cfg.velocity_ms.max(1e-6));
        let chord_cells = (cfg.chord_m / dx_m).max(3.0);
        let mu_air = sutherland_air_viscosity(temp_k);
        let nu_air = mu_air / rho_air;
        let re_flight = cfg.velocity_ms * cfg.chord_m / nu_air;
        let nu_target = (u_lb * chord_cells) / re_flight.clamp(80.0, 800.0);
        let nu_lb = nu_target.clamp(0.010, 0.055);
        let tau_plus = 0.5 + 3.0 * nu_lb;
        let re_resolved = u_lb * chord_cells / nu_lb;
        let cs_smag = 0.14_f64;

        // 3. Başlatma: Tüm alan düzgün serbest akış dengesinde (şok dalgası yok!)
        let mut f = vec![0.0_f64; n_cells * 19];
        let mut f_next = vec![0.0_f64; n_cells * 19];
        let mut feq_inf = [0.0_f64; 19];
        for (q, dst) in feq_inf.iter_mut().enumerate() {
            *dst = Self::feq(q, 1.0, u_lb, 0.0, 0.0);
        }
        for idx in 0..n_cells {
            let b = idx * 19;
            f[b..(b + 19)].copy_from_slice(&feq_inf);
        }

        // 4. Ana 3B D3Q19 TRT-LBM + LES Zaman Döngüsü
        let mut fx_acc = 0.0_f64;
        let mut fy_acc = 0.0_f64;
        let mut sample_cnt = 0usize;
        let avg_start = (steps * 3) / 4;

        for step in 0..steps {
            let mut step_fx = 0.0_f64;
            let mut step_fy = 0.0_f64;

            // A) TRT + Smagorinsky LES Çarpışma + Akış (Push-Streaming)
            for iz in 0..nz {
                for iy in 0..ny {
                    for ix in 0..nx {
                        let idx = Self::idx3(ix, iy, iz, nx, ny);
                        let b = idx * 19;
                        if solid[idx] == 1 {
                            continue;
                        }
                        let mut rho = 0.0_f64;
                        let mut ux = 0.0_f64;
                        let mut uy = 0.0_f64;
                        let mut uz = 0.0_f64;
                        for q in 0..19 {
                            let fq = f[b + q];
                            rho += fq;
                            ux += fq * (CX[q] as f64);
                            uy += fq * (CY[q] as f64);
                            uz += fq * (CZ[q] as f64);
                        }
                        let inv_rho = 1.0 / rho.max(0.2);
                        ux = (ux * inv_rho).clamp(-0.22, 0.22);
                        uy = (uy * inv_rho).clamp(-0.22, 0.22);
                        uz = (uz * inv_rho).clamp(-0.22, 0.22);

                        // Denge dağılımları ve dengesiz gerilim tensörü (Smagorinsky LES)
                        let mut feq_loc = [0.0_f64; 19];
                        let mut pi_xx = 0.0_f64;
                        let mut pi_yy = 0.0_f64;
                        let mut pi_zz = 0.0_f64;
                        let mut pi_xy = 0.0_f64;
                        let mut pi_xz = 0.0_f64;
                        let mut pi_yz = 0.0_f64;
                        for q in 0..19 {
                            let eq = Self::feq(q, rho, ux, uy, uz);
                            feq_loc[q] = eq;
                            let neq = f[b + q] - eq;
                            let cx = CX[q] as f64;
                            let cy = CY[q] as f64;
                            let cz = CZ[q] as f64;
                            pi_xx += neq * cx * cx;
                            pi_yy += neq * cy * cy;
                            pi_zz += neq * cz * cz;
                            pi_xy += neq * cx * cy;
                            pi_xz += neq * cx * cz;
                            pi_yz += neq * cy * cz;
                        }
                        let q_mag = (pi_xx * pi_xx + pi_yy * pi_yy + pi_zz * pi_zz
                            + 2.0 * (pi_xy * pi_xy + pi_xz * pi_xz + pi_yz * pi_yz))
                            .sqrt();
                        let disc = tau_plus * tau_plus + 18.0 * std::f64::consts::SQRT_2 * cs_smag * cs_smag * q_mag / rho.max(0.5);
                        let tau_eff = 0.5 * (tau_plus + disc.sqrt());
                        let omega_p = 1.0 / tau_eff;
                        // TRT sihirli parametre Lambda = 1/4
                        let omega_m = 1.0 / (0.5 + 0.25 / (tau_eff - 0.5).max(1e-4));

                        // Çarpışma + Komşu hücreye akış (katı komşuda yarım-yol bounce-back + kuvvet)
                        for q in 0..19 {
                            let opp = OPP[q];
                            let f_sym = 0.5 * (f[b + q] + f[b + opp]);
                            let f_anti = 0.5 * (f[b + q] - f[b + opp]);
                            let eq_sym = 0.5 * (feq_loc[q] + feq_loc[opp]);
                            let eq_anti = 0.5 * (feq_loc[q] - feq_loc[opp]);
                            let f_post = f[b + q] - omega_p * (f_sym - eq_sym) - omega_m * (f_anti - eq_anti);

                            let nx_i = ix as i32 + CX[q];
                            let ny_i = iy as i32 + CY[q];
                            let nz_i = iz as i32 + CZ[q];
                            if nx_i >= 0 && nx_i < nx as i32
                                && ny_i >= 0 && ny_i < ny as i32
                                && nz_i >= 0 && nz_i < nz as i32
                            {
                                let n_idx = Self::idx3(nx_i as usize, ny_i as usize, nz_i as usize, nx, ny);
                                if solid[n_idx] == 1 {
                                    f_next[b + opp] = f_post;
                                    if step >= avg_start {
                                        step_fx += 2.0 * f_post * (CX[q] as f64);
                                        step_fy += 2.0 * f_post * (CY[q] as f64);
                                    }
                                } else {
                                    f_next[n_idx * 19 + q] = f_post;
                                }
                            }
                        }
                    }
                }
            }

            // B) Dış Sınır Koşulları: Giriş (x=0), Yansımasız Çıkış (x=nx-1), Uzak Alan Duvarları (y, z)
            for iz in 0..nz {
                for iy in 0..ny {
                    // Giriş x=0: sabit serbest akış dengesi
                    let b_in = Self::idx3(0, iy, iz, nx, ny) * 19;
                    f_next[b_in..(b_in + 19)].copy_from_slice(&feq_inf);
                    // Çıkış x=nx-1: sıfır gradyan yansımasız çıkış
                    let b_out = Self::idx3(nx - 1, iy, iz, nx, ny) * 19;
                    let b_prev = Self::idx3(nx - 2, iy, iz, nx, ny) * 19;
                    let tmp = f_next[b_prev..(b_prev + 19)].to_vec();
                    f_next[b_out..(b_out + 19)].copy_from_slice(&tmp);
                }
            }
            // Üst/alt (y=0, ny-1) ve sol/sağ uzak alanlar (z=0, nz-1): serbest akış tamponu
            for iz in 0..nz {
                for ix in 0..nx {
                    let b0 = Self::idx3(ix, 0, iz, nx, ny) * 19;
                    let b1 = Self::idx3(ix, ny - 1, iz, nx, ny) * 19;
                    f_next[b0..(b0 + 19)].copy_from_slice(&feq_inf);
                    f_next[b1..(b1 + 19)].copy_from_slice(&feq_inf);
                }
            }
            for iy in 0..ny {
                for ix in 0..nx {
                    let b0 = Self::idx3(ix, iy, 0, nx, ny) * 19;
                    let b1 = Self::idx3(ix, iy, nz - 1, nx, ny) * 19;
                    f_next[b0..(b0 + 19)].copy_from_slice(&feq_inf);
                    f_next[b1..(b1 + 19)].copy_from_slice(&feq_inf);
                }
            }

            std::mem::swap(&mut f, &mut f_next);
            if step >= avg_start {
                fx_acc += step_fx;
                fy_acc += step_fy;
                sample_cnt += 1;
            }
        }

        // 5. Makroskopik 3B Hız Alanı, Kütle Korunumu, ∇·u, Girdaplık ve Q-Kriteri
        let u_scale = cfg.velocity_ms / u_lb;
        let mut vol_ux = vec![0.0_f32; n_cells];
        let mut vol_uy = vec![0.0_f32; n_cells];
        let mut vol_uz = vec![0.0_f32; n_cells];
        let mut m_in = 0.0_f64;
        let mut m_out = 0.0_f64;

        for iz in 0..nz {
            for iy in 0..ny {
                for ix in 0..nx {
                    let idx = Self::idx3(ix, iy, iz, nx, ny);
                    if solid[idx] == 1 {
                        continue;
                    }
                    let b = idx * 19;
                    let mut rho = 0.0_f64;
                    let mut ux = 0.0_f64;
                    let mut uy = 0.0_f64;
                    let mut uz = 0.0_f64;
                    for q in 0..19 {
                        let fq = f[b + q];
                        rho += fq;
                        ux += fq * (CX[q] as f64);
                        uy += fq * (CY[q] as f64);
                        uz += fq * (CZ[q] as f64);
                    }
                    let inv_rho = 1.0 / rho.max(0.2);
                    let vx = ux * inv_rho;
                    let vy = uy * inv_rho;
                    let vz = uz * inv_rho;
                    vol_ux[idx] = (vx * u_scale) as f32;
                    vol_uy[idx] = (vy * u_scale) as f32;
                    vol_uz[idx] = (vz * u_scale) as f32;
                    if ix == 2 && iy > 1 && iy < ny - 2 && iz > 1 && iz < nz - 2 {
                        m_in += rho * vx;
                    } else if ix == nx - 3 && iy > 1 && iy < ny - 2 && iz > 1 && iz < nz - 2 {
                        m_out += rho * vx;
                    }
                }
            }
        }

        let mass_err = ((m_out - m_in).abs() / m_in.abs().max(1e-9)).min(1.0);

        // 3B Hız Gradyan Tensörü -> ∇·u, omega_x ve Q-Kriteri = 0.5*(||Omega||^2 - ||S||^2)
        let mut vol_q = vec![0.0_f32; n_cells];
        let mut vol_wx = vec![0.0_f32; n_cells];
        let mut max_div = 0.0_f64;
        let mut max_q = 1e-6_f64;
        let inv2dx = 0.5 / dx_m;
        let mut q_candidates: Vec<(f64, usize, usize, usize, f64)> = Vec::new();

        for iz in 2..(nz - 2) {
            for iy in 2..(ny - 2) {
                for ix in 2..(nx - 2) {
                    let idx = Self::idx3(ix, iy, iz, nx, ny);
                    if solid[idx] == 1 {
                        continue;
                    }
                    let xp = Self::idx3(ix + 1, iy, iz, nx, ny);
                    let xm = Self::idx3(ix - 1, iy, iz, nx, ny);
                    let yp = Self::idx3(ix, iy + 1, iz, nx, ny);
                    let ym = Self::idx3(ix, iy - 1, iz, nx, ny);
                    let zp = Self::idx3(ix, iy, iz + 1, nx, ny);
                    let zm = Self::idx3(ix, iy, iz - 1, nx, ny);

                    let dudx = (vol_ux[xp] - vol_ux[xm]) as f64 * inv2dx;
                    let dudy = (vol_ux[yp] - vol_ux[ym]) as f64 * inv2dx;
                    let dudz = (vol_ux[zp] - vol_ux[zm]) as f64 * inv2dx;
                    let dvdx = (vol_uy[xp] - vol_uy[xm]) as f64 * inv2dx;
                    let dvdy = (vol_uy[yp] - vol_uy[ym]) as f64 * inv2dx;
                    let dvdz = (vol_uy[zp] - vol_uy[zm]) as f64 * inv2dx;
                    let dwdx = (vol_uz[xp] - vol_uz[xm]) as f64 * inv2dx;
                    let dwdy = (vol_uz[yp] - vol_uz[ym]) as f64 * inv2dx;
                    let dwdz = (vol_uz[zp] - vol_uz[zm]) as f64 * inv2dx;

                    // Boyutsuz diverjans |div(u)| * dx / U
                    let div_nd = (dudx + dvdy + dwdz).abs() * dx_m / cfg.velocity_ms.max(1e-6);
                    if div_nd > max_div
                        && solid[xp] == 0 && solid[xm] == 0
                        && solid[yp] == 0 && solid[ym] == 0
                        && solid[zp] == 0 && solid[zm] == 0
                    {
                        max_div = div_nd;
                    }

                    // Hunt Q-kriteri: Q = -0.5 * tr(grad(u)^2) = -0.5*(du_i/dx_j * du_j/dx_i)
                    let q_val = -0.5 * (
                        dudx * dudx + dvdy * dvdy + dwdz * dwdz
                            + 2.0 * (dudy * dvdx + dudz * dwdx + dvdz * dwdy)
                    );
                    let wx = dvdz - dwdy; // akış yönü (X) etrafında dönüş
                    vol_q[idx] = q_val as f32;
                    vol_wx[idx] = wx as f32;
                    if q_val > max_q {
                        max_q = q_val;
                    }
                    if q_val > 0.0 && ix > (x_qc_cell as usize).saturating_sub(2) {
                        q_candidates.push((q_val, ix, iy, iz, wx));
                    }
                }
            }
        }

        // En güçlü 360 adet 3B Q-Kriteri girdap çekirdeği vokselini seç (WebGL + JSON hafifliği için)
        q_candidates.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal));
        let q_thresh = max_q * 0.10;
        let mut q_iso_voxels = Vec::with_capacity(360);
        for &(qv, ix, iy, iz, wx) in q_candidates.iter().take(360) {
            if qv < q_thresh {
                break;
            }
            let xm = x_min_m + (ix as f64) * dx_m;
            let ym_up = y_min_m + (iy as f64) * dx_m;
            let zm_span = z_min_m + (iz as f64) * dx_m;
            // vlm3d.rs ile aynı konvansiyon: [x_m, y_span_m, z_up_m, q_norm, omega_x_sign]
            q_iso_voxels.push([
                xm,
                zm_span,
                ym_up,
                (qv / max_q).clamp(0.0, 1.0),
                if wx >= 0.0 { 1.0 } else { -1.0 },
            ]);
        }

        // 6. 3B Kuvvet Katsayıları (Momentum Exchange)
        let n_avg = sample_cnt.max(1) as f64;
        let fx_avg = fx_acc / n_avg;
        let fy_avg = fy_acc / n_avg;
        let s_cells = (cfg.span_m * cfg.chord_m) / (dx_m * dx_m);
        let q_lb_s = 0.5 * u_lb * u_lb * s_cells.max(1.0);
        let cl_3d_cfd = fy_avg / q_lb_s;
        let cd_3d_cfd = (fx_avg / q_lb_s).abs();

        // 7. 3 Dik Eksenli Ortogonal 3B CFD Kesitleri (XY, XZ, YZ)
        // A) XY Kesiti (Z ≈ -0.32 * b/2 uzak kanat istasyonu)
        let iz_cut = ((z_mid_cell - 0.32 * half_b / dx_m).round() as usize).clamp(2, nz - 3);
        let mut xy_solid = Vec::with_capacity(nx * ny);
        let mut xy_speed = Vec::with_capacity(nx * ny);
        let mut xy_vort = Vec::with_capacity(nx * ny);
        let mut xy_max_w = 1e-6_f64;
        for iy in 0..ny {
            for ix in 0..nx {
                let idx = Self::idx3(ix, iy, iz_cut, nx, ny);
                xy_solid.push(solid[idx]);
                let spd = ((vol_ux[idx] as f64).powi(2) + (vol_uy[idx] as f64).powi(2) + (vol_uz[idx] as f64).powi(2)).sqrt();
                xy_speed.push(spd);
                let wz = if ix > 0 && ix + 1 < nx && iy > 0 && iy + 1 < ny && solid[idx] == 0 {
                    let dvdx = (vol_uy[Self::idx3(ix + 1, iy, iz_cut, nx, ny)] - vol_uy[Self::idx3(ix - 1, iy, iz_cut, nx, ny)]) as f64 * inv2dx;
                    let dudy = (vol_ux[Self::idx3(ix, iy + 1, iz_cut, nx, ny)] - vol_ux[Self::idx3(ix, iy - 1, iz_cut, nx, ny)]) as f64 * inv2dx;
                    dvdx - dudy
                } else {
                    0.0
                };
                xy_max_w = xy_max_w.max(wz.abs());
                xy_vort.push(wz);
            }
        }
        let slice_xy = Cfd3DSlice {
            plane: "xy_span".to_string(),
            n_u: nx,
            n_v: ny,
            plane_coord_m: z_min_m + (iz_cut as f64) * dx_m,
            u_min_m: x_min_m,
            u_max_m: x_max_m,
            v_min_m: y_min_m,
            v_max_m: y_max_m,
            solid_mask: xy_solid,
            speed_ms: xy_speed,
            vorticity_1_s: xy_vort,
            max_abs_vorticity: xy_max_w,
        };

        // B) XZ Planform Kesiti (Y = kanat düzlemi, üstten görünüş)
        let iy_cut = (y_mid_cell.round() as usize).clamp(2, ny - 3);
        let mut xz_solid = Vec::with_capacity(nx * nz);
        let mut xz_speed = Vec::with_capacity(nx * nz);
        let mut xz_vort = Vec::with_capacity(nx * nz);
        let mut xz_max_w = 1e-6_f64;
        for iz in 0..nz {
            for ix in 0..nx {
                let idx = Self::idx3(ix, iy_cut, iz, nx, ny);
                xz_solid.push(solid[idx]);
                let spd = ((vol_ux[idx] as f64).powi(2) + (vol_uy[idx] as f64).powi(2) + (vol_uz[idx] as f64).powi(2)).sqrt();
                xz_speed.push(spd);
                let wy = if ix > 0 && ix + 1 < nx && iz > 0 && iz + 1 < nz && solid[idx] == 0 {
                    let dudz = (vol_ux[Self::idx3(ix, iy_cut, iz + 1, nx, ny)] - vol_ux[Self::idx3(ix, iy_cut, iz - 1, nx, ny)]) as f64 * inv2dx;
                    let dwdx = (vol_uz[Self::idx3(ix + 1, iy_cut, iz, nx, ny)] - vol_uz[Self::idx3(ix - 1, iy_cut, iz, nx, ny)]) as f64 * inv2dx;
                    dudz - dwdx
                } else {
                    0.0
                };
                xz_max_w = xz_max_w.max(wy.abs());
                xz_vort.push(wy);
            }
        }
        let slice_xz = Cfd3DSlice {
            plane: "xz_planform".to_string(),
            n_u: nx,
            n_v: nz,
            plane_coord_m: y_min_m + (iy_cut as f64) * dx_m,
            u_min_m: x_min_m,
            u_max_m: x_max_m,
            v_min_m: z_min_m,
            v_max_m: z_max_m,
            solid_mask: xz_solid,
            speed_ms: xz_speed,
            vorticity_1_s: xz_vort,
            max_abs_vorticity: xz_max_w,
        };

        // C) YZ Enine İz Kesiti (X = kanat arkasında, 3B kanat ucu girdap gözleri!)
        let ix_cut = ((x_qc_cell + (tail_arm * 0.72).max(1.35 * cfg.chord_m) / dx_m).round() as usize)
            .clamp(4, nx - 4);
        let mut yz_solid = Vec::with_capacity(nz * ny);
        let mut yz_speed = Vec::with_capacity(nz * ny);
        let mut yz_vort = Vec::with_capacity(nz * ny);
        let mut yz_max_w = 1e-6_f64;
        for iy in 0..ny {
            for iz in 0..nz {
                let idx = Self::idx3(ix_cut, iy, iz, nx, ny);
                yz_solid.push(solid[idx]);
                let spd = ((vol_ux[idx] as f64).powi(2) + (vol_uy[idx] as f64).powi(2) + (vol_uz[idx] as f64).powi(2)).sqrt();
                yz_speed.push(spd);
                let wx = vol_wx[idx] as f64;
                yz_max_w = yz_max_w.max(wx.abs());
                yz_vort.push(wx);
            }
        }
        let slice_yz = Cfd3DSlice {
            plane: "yz_wake".to_string(),
            n_u: nz,
            n_v: ny,
            plane_coord_m: x_min_m + (ix_cut as f64) * dx_m,
            u_min_m: z_min_m,
            u_max_m: z_max_m,
            v_min_m: y_min_m,
            v_max_m: y_max_m,
            solid_mask: yz_solid,
            speed_ms: yz_speed,
            vorticity_1_s: yz_vort,
            max_abs_vorticity: yz_max_w,
        };

        Ok(Cfd3DResult {
            nx,
            ny,
            nz,
            steps,
            total_voxels: n_cells,
            solid_voxels,
            dx_m,
            dt_s,
            reynolds_resolved: re_resolved,
            cl_3d_cfd,
            cd_3d_cfd,
            mass_conservation_rel_error: mass_err,
            max_divergence: max_div,
            converged: mass_err < 0.05 && max_div < 0.05,
            x_min_m,
            x_max_m,
            y_min_m,
            y_max_m,
            z_min_m,
            z_max_m,
            q_iso_voxels,
            slice_xy,
            slice_xz,
            slice_yz,
            vol_solid: solid,
            vol_ux_ms: vol_ux,
            vol_uy_ms: vol_uy,
            vol_uz_ms: vol_uz,
            vol_q_crit: vol_q,
            vol_vort_x: vol_wx,
        })
    }
}

impl Cfd3DResult {
    /// Tam 3B ParaView Legacy STRUCTURED_POINTS .vtk ihracı (3B hacim + Q-Kriteri + Girdaplık)
    pub fn to_vtk_3d_legacy(&self) -> String {
        use std::fmt::Write;
        let n = self.total_voxels;
        let mut s = String::with_capacity(n * 42);
        let _ = writeln!(s, "# vtk DataFile Version 3.0");
        let _ = writeln!(
            s,
            "Citadel-Math 3D D3Q19 TRT-LBM UAV Volume ({}x{}x{}, Q-Criterion)",
            self.nx, self.ny, self.nz
        );
        let _ = writeln!(s, "ASCII");
        let _ = writeln!(s, "DATASET STRUCTURED_POINTS");
        let _ = writeln!(s, "DIMENSIONS {} {} {}", self.nx, self.ny, self.nz);
        let _ = writeln!(s, "ORIGIN {:.6} {:.6} {:.6}", self.x_min_m, self.y_min_m, self.z_min_m);
        let _ = writeln!(s, "SPACING {:.6} {:.6} {:.6}", self.dx_m, self.dx_m, self.dx_m);
        let _ = writeln!(s, "POINT_DATA {}", n);

        let _ = writeln!(s, "VECTORS velocity_ms float");
        for i in 0..n {
            let _ = writeln!(s, "{:.4} {:.4} {:.4}", self.vol_ux_ms[i], self.vol_uy_ms[i], self.vol_uz_ms[i]);
        }

        let _ = writeln!(s, "SCALARS q_criterion float 1");
        let _ = writeln!(s, "LOOKUP_TABLE default");
        for &q in &self.vol_q_crit {
            let _ = writeln!(s, "{:.4}", q);
        }

        let _ = writeln!(s, "SCALARS vorticity_x_1_s float 1");
        let _ = writeln!(s, "LOOKUP_TABLE default");
        for &w in &self.vol_vort_x {
            let _ = writeln!(s, "{:.4}", w);
        }

        let _ = writeln!(s, "SCALARS solid_mask int 1");
        let _ = writeln!(s, "LOOKUP_TABLE default");
        for &m in &self.vol_solid {
            let _ = writeln!(s, "{}", m);
        }
        s
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_cfd3d_d3q19_mass_conservation_and_vortices() {
        let cfg = Cfd3DConfig {
            nx: 52,
            ny: 24,
            nz: 40,
            steps: 70,
            ..Cfd3DConfig::default()
        };
        let res = Cfd3DSolver::run(&cfg).unwrap();
        assert!(res.solid_voxels > 100, "3D UAV geometry must rasterize into voxels: {}", res.solid_voxels);
        assert!(
            res.mass_conservation_rel_error < 0.05,
            "3D D3Q19 mass conservation failed: {:.4}",
            res.mass_conservation_rel_error
        );
        assert!(
            !res.q_iso_voxels.is_empty(),
            "3D D3Q19 must detect Q-criterion vortex core voxels"
        );
        assert!(res.slice_yz.max_abs_vorticity > 0.1, "YZ wake plane must have non-zero vorticity");
        let vtk = res.to_vtk_3d_legacy();
        assert!(vtk.contains("DIMENSIONS 52 24 40"));
        assert!(vtk.contains("SCALARS q_criterion"));
    }
}
