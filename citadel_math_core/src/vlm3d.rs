// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
// Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
// Matematik Çekirdeği — XFLR5 / MIT AVL-Sınıfı 3D Vortex Lattice Method (VLM) Çözücüsü
//
// Fiziksel Yöntem (Katz & Plotkin Ch. 12 — At Nalı Girdap Kafesi / Biot-Savart):
//   - Ana Kanat (Taper, Sweep, Dihedral, Washout) + Yatay Kuyruk (Gerçek 3D Downwash Etkileşimi)
//   - Bağlı 1/4-veter girdap + yarı-sonsuz firar girdapları, 3/4-veter kontrol noktası
//   - Gerçek 3D kararlılık türevleri: C_L_alpha, C_m_alpha, x_NP (VLM), Statik Marj, C_l_beta (Dihedral)

use serde::{Deserialize, Serialize};

/// 3D VLM Geometri Yapılandırması (Ana Kanat + Yatay Kuyruk)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Vlm3DConfig {
    pub wing_span_m: f64,
    pub wing_chord_mean_m: f64,
    pub taper_ratio: f64,
    pub sweep_deg: f64,
    pub dihedral_deg: f64,
    pub washout_deg: f64,
    pub alpha_l0_deg: f64,
    pub tail_arm_m: f64,
    pub htail_span_m: f64,
    pub htail_chord_m: f64,
    pub cg_mac_frac: f64,
    pub aoa_deg: f64,
}

/// 3D Biot-Savart hacimsel akış çizgisi / kanat ucu girdap şeridi (rüzgar ekseninde, metre)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VortexStreamline3D {
    /// "tip_vortex_left" | "tip_vortex_right" | "downwash"
    pub kind: String,
    /// Her nokta: [x_m, y_span_m, z_up_m, speed_ratio, omega_x_norm]
    pub points: Vec<[f64; 5]>,
}

/// 3D Trefftz enine iz düzlemi (X = sabit): iki ters dönen kanat ucu girdabı & downwash alanı
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TrefftzWakeSlice {
    /// Kesit düzleminin akış yönündeki konumu [m] (kök 1/4-veter referanslı rüzgar ekseninde)
    pub x_m: f64,
    pub y_min_m: f64,
    pub y_max_m: f64,
    pub z_min_m: f64,
    pub z_max_m: f64,
    pub ny: usize,
    pub nz: usize,
    /// Normalize enine hızlar (v_y / U_inf, v_z / U_inf), satır öncelikli idx = iz * ny + iy
    pub vy_norm: Vec<f64>,
    pub vz_norm: Vec<f64>,
    /// Akış yönlü girdaplık (streamwise vorticity) omega_x = dv_z/dy - dv_y/dz [1/m, U_inf=1]
    pub vorticity_x: Vec<f64>,
    pub max_abs_vorticity_x: f64,
    /// Kanat ucu toplam sirkülasyonu Gamma_root / (U_inf * c)
    pub root_circulation_norm: f64,
}

/// 3D VLM Çözüm ve Kararlılık Türevleri Raporu (XFLR5 / AVL Eşdeğeri)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Vlm3DReport {
    pub total_panels: usize,
    pub cl: f64,
    pub cd_induced: f64,
    pub cm_cg: f64,
    /// Boylamsal taşıma eğimi dC_L/d(alpha) [1/rad]
    pub cl_alpha_per_rad: f64,
    /// Boylamsal kararlılık türevi dC_m/d(alpha) [1/rad] (negatif = kararlı)
    pub cm_alpha_per_rad: f64,
    /// Dihedral yanal yuvarlanma türevi dC_l/d(beta) [1/rad] (negatif = yanal kararlı)
    pub cl_beta_per_rad: f64,
    /// 3D Biot-Savart kanat-kuyruk etkileşimli gerçek Nötr Nokta x_NP / c
    pub neutral_point_mac_frac: f64,
    /// 3D VLM Statik Marj (% MAC)
    pub static_margin_pct: f64,
    pub sweep_deg: f64,
    pub dihedral_deg: f64,
    /// Gerçek 3D Biot-Savart kanat ucu girdap & downwash akım çizgileri
    pub streamlines_3d: Vec<VortexStreamline3D>,
    /// Kanat arkasındaki Trefftz X-düzlemi enine girdap kesiti
    pub trefftz_wake: TrefftzWakeSlice,
}

#[derive(Clone)]
struct HorseshoePanel {
    /// 1/4-veter bağlı girdap başlangıç (A) ve bitiş (B) [x, y, z] (x: geri, y: sağ kanat, z: yukarı)
    va: [f64; 3],
    vb: [f64; 3],
    /// 3/4-veter kontrol noktası (collocation point)
    col: [f64; 3],
    /// Birim yüzey normali (burulma/kambur + dihedral dahil)
    normal: [f64; 3],
    /// Panel genişliği dy ve alanı dS
    area: f64,
    chord: f64,
    /// Bağlı girdap orta noktası (moment hesabı için)
    vortex_mid: [f64; 3],
}

pub struct Vlm3DSolver;

impl Vlm3DSolver {
    pub fn solve(cfg: &Vlm3DConfig) -> Result<Vlm3DReport, String> {
        let panels = Self::build_mesh(cfg);
        let n = panels.len();
        let s_ref = cfg.wing_span_m * cfg.wing_chord_mean_m;
        let c_ref = cfg.wing_chord_mean_m;
        let b_ref = cfg.wing_span_m;
        let x_cg = cfg.cg_mac_frac * c_ref;

        // Biot-Savart etki matrisi (geometri sabit -> 3 açı için tek seferde hesaplanır!)
        let mut aic = vec![vec![0.0_f64; n]; n];
        for i in 0..n {
            let p_i = &panels[i];
            for j in 0..n {
                let v = Self::horseshoe_velocity(p_i.col, &panels[j]);
                aic[i][j] = v[0] * p_i.normal[0] + v[1] * p_i.normal[1] + v[2] * p_i.normal[2];
            }
        }

        let eval_state = |aoa_deg: f64, beta_deg: f64| -> Result<(f64, f64, f64, f64, Vec<f64>), String> {
            let a = aoa_deg.to_radians();
            let b = beta_deg.to_radians();
            // Serbest akım birim vektörü: V_inf = [cos(a)*cos(b), -sin(b), sin(a)*cos(b)]
            let v_inf = [a.cos() * b.cos(), -b.sin(), a.sin() * b.cos()];
            let mut rhs = vec![0.0_f64; n];
            for i in 0..n {
                let nrm = panels[i].normal;
                rhs[i] = -(v_inf[0] * nrm[0] + v_inf[1] * nrm[1] + v_inf[2] * nrm[2]);
            }
            let gamma = Self::solve_linear(aic.clone(), rhs)?;

            let mut lift_sum = 0.0_f64;
            let mut drag_i_sum = 0.0_f64;
            let mut pitch_m_sum = 0.0_f64;
            let mut roll_m_sum = 0.0_f64;

            for i in 0..n {
                let p = &panels[i];
                // Bağlı girdap vektörü l = vb - va
                let lx = p.vb[0] - p.va[0];
                let ly = p.vb[1] - p.va[1];
                let lz = p.vb[2] - p.va[2];
                // Kutta-Joukowski: F_i = rho * Gamma_i * (V_eff x l), rho=1, |V|=1
                // Sadece firar girdaplarından kaynaklanan Trefftz / indüklenmiş hız:
                let mut v_ind = [0.0_f64; 3];
                for j in 0..n {
                    let vj = Self::trailing_velocity(p.vortex_mid, &panels[j]);
                    v_ind[0] += gamma[j] * vj[0];
                    v_ind[1] += gamma[j] * vj[1];
                    v_ind[2] += gamma[j] * vj[2];
                }
                let vx = v_inf[0] + v_ind[0];
                let vy = v_inf[1] + v_ind[1];
                let vz = v_inf[2] + v_ind[2];

                // F = gamma * (V x l)
                let fx = gamma[i] * (vy * lz - vz * ly);
                let fy = gamma[i] * (vz * lx - vx * lz);
                let fz = gamma[i] * (vx * ly - vy * lx);

                let lift_i = fz * a.cos() - fx * a.sin();
                let drag_i = fx * a.cos() + fz * a.sin();
                lift_sum += lift_i;
                drag_i_sum += drag_i;

                // Burun-yukarı pozitif yunuslama momenti: M_y = -(x - x_cg) * Fz + z * Fx
                pitch_m_sum += -(p.vortex_mid[0] - x_cg) * fz + p.vortex_mid[2] * fx;
                // Sağ-kanat-aşağı pozitif yuvarlanma momenti: M_x = -y * Fz + z * Fy
                roll_m_sum += -p.vortex_mid[1] * fz + p.vortex_mid[2] * fy;
            }

            let q_s = 0.5 * s_ref;
            let cl = lift_sum / q_s;
            let cdi = (drag_i_sum / q_s).max(0.0);
            let cm = pitch_m_sum / (q_s * c_ref);
            let c_roll = roll_m_sum / (q_s * b_ref);
            Ok((cl, cdi, cm, c_roll, gamma))
        };

        let (cl, cdi, cm_cg, _, gamma_nom) = eval_state(cfg.aoa_deg, 0.0)?;
        let d_deg = 1.0_f64;
        let d_rad = d_deg.to_radians();
        let (cl_p, _, cm_p, _, _) = eval_state(cfg.aoa_deg + d_deg, 0.0)?;
        let (_, _, _, croll_b, _) = eval_state(cfg.aoa_deg, d_deg)?;

        let cl_alpha = (cl_p - cl) / d_rad;
        let cm_alpha = (cm_p - cm_cg) / d_rad;
        let cl_beta = croll_b / d_rad;
        let neutral_point_mac_frac = if cl_alpha.abs() > 1e-6 {
            cfg.cg_mac_frac - (cm_alpha / cl_alpha)
        } else {
            cfg.cg_mac_frac + 0.12
        };
        let static_margin_pct = (neutral_point_mac_frac - cfg.cg_mac_frac) * 100.0;

        // Gerçek 3D Biot-Savart kanat ucu girdap şeritleri & Trefftz X-kesiti
        let (streamlines_3d, trefftz_wake) =
            Self::compute_3d_vortex_field(cfg, &panels, &gamma_nom);

        Ok(Vlm3DReport {
            total_panels: n,
            cl,
            cd_induced: cdi,
            cm_cg,
            cl_alpha_per_rad: cl_alpha,
            cm_alpha_per_rad: cm_alpha,
            cl_beta_per_rad: cl_beta,
            neutral_point_mac_frac,
            static_margin_pct,
            sweep_deg: cfg.sweep_deg,
            dihedral_deg: cfg.dihedral_deg,
            streamlines_3d,
            trefftz_wake,
        })
    }

    fn build_mesh(cfg: &Vlm3DConfig) -> Vec<HorseshoePanel> {
        let mut panels = Vec::new();
        let taper = cfg.taper_ratio.clamp(0.35, 1.0);
        let c_root = (2.0 * cfg.wing_chord_mean_m) / (1.0 + taper);
        let half_b = 0.5 * cfg.wing_span_m;
        let sweep_rad = cfg.sweep_deg.to_radians();
        let dih_rad = cfg.dihedral_deg.to_radians();
        let wash_rad = cfg.washout_deg.to_radians();
        let a_l0 = cfg.alpha_l0_deg.to_radians();

        // Ana Kanat: 12 açıklık (6 sol + 6 sağ) × 3 veter = 36 panel
        let ny_half = 6usize;
        let nx_c = 3usize;
        let wing_pt = |y: f64, xc: f64| -> [f64; 3] {
            let ay = y.abs();
            let yf = ay / half_b;
            let c = c_root * (1.0 - (1.0 - taper) * yf);
            let x_le = ay * sweep_rad.tan() + 0.25 * (c_root - c);
            let z = ay * dih_rad.tan();
            [x_le + xc * c, y, z]
        };

        for iy in 0..(2 * ny_half) {
            let y0 = -half_b + (iy as f64) * (cfg.wing_span_m / ((2 * ny_half) as f64));
            let y1 = -half_b + ((iy + 1) as f64) * (cfg.wing_span_m / ((2 * ny_half) as f64));
            let ym = 0.5 * (y0 + y1);
            let yf = ym.abs() / half_b;
            let c_loc = c_root * (1.0 - (1.0 - taper) * yf);
            let twist = wash_rad * yf - a_l0; // etkin kambur+burulma eğimi
            let dih_sgn = if ym >= 0.0 { dih_rad } else { -dih_rad };

            for ix in 0..nx_c {
                let xc0 = (ix as f64) / (nx_c as f64);
                let xc1 = ((ix + 1) as f64) / (nx_c as f64);
                let xc_v = xc0 + 0.25 * (xc1 - xc0);
                let xc_c = xc0 + 0.75 * (xc1 - xc0);

                let va = wing_pt(y0, xc_v);
                let vb = wing_pt(y1, xc_v);
                let col = wing_pt(ym, xc_c);
                let vortex_mid = [0.5 * (va[0] + vb[0]), 0.5 * (va[1] + vb[1]), 0.5 * (va[2] + vb[2])];

                // Birim normal: twist (x-z) + dihedral (y-z)
                let nxv = twist.sin();
                let nyv = -dih_sgn.sin() * twist.cos();
                let nzv = dih_sgn.cos() * twist.cos();
                let l = (nxv * nxv + nyv * nyv + nzv * nzv).sqrt().max(1e-12);
                panels.push(HorseshoePanel {
                    va,
                    vb,
                    col,
                    normal: [nxv / l, nyv / l, nzv / l],
                    area: (y1 - y0).abs() * c_loc / (nx_c as f64),
                    chord: c_loc / (nx_c as f64),
                    vortex_mid,
                });
            }
        }

        // Yatay Kuyruk: 6 açıklık × 2 veter = 12 panel (x = tail_arm_m, simetrik profil)
        let ht_ny = 6usize;
        let ht_nx = 2usize;
        let ht_half_b = 0.5 * cfg.htail_span_m;
        let ht_x0 = 0.25 * cfg.wing_chord_mean_m + cfg.tail_arm_m - 0.25 * cfg.htail_chord_m;
        let ht_z = 0.04 * cfg.wing_chord_mean_m;

        for iy in 0..ht_ny {
            let y0 = -ht_half_b + (iy as f64) * (cfg.htail_span_m / (ht_ny as f64));
            let y1 = -ht_half_b + ((iy + 1) as f64) * (cfg.htail_span_m / (ht_ny as f64));
            let ym = 0.5 * (y0 + y1);
            for ix in 0..ht_nx {
                let xc0 = (ix as f64) / (ht_nx as f64);
                let xc1 = ((ix + 1) as f64) / (ht_nx as f64);
                let xv = ht_x0 + (xc0 + 0.25 * (xc1 - xc0)) * cfg.htail_chord_m;
                let xc = ht_x0 + (xc0 + 0.75 * (xc1 - xc0)) * cfg.htail_chord_m;
                panels.push(HorseshoePanel {
                    va: [xv, y0, ht_z],
                    vb: [xv, y1, ht_z],
                    col: [xc, ym, ht_z],
                    normal: [0.0, 0.0, 1.0],
                    area: (y1 - y0).abs() * cfg.htail_chord_m / (ht_nx as f64),
                    chord: cfg.htail_chord_m / (ht_nx as f64),
                    vortex_mid: [xv, ym, ht_z],
                });
            }
        }

        let _ = panels.first().map(|p| (p.area, p.chord));
        panels
    }

    fn biot_savart_segment(p: [f64; 3], a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
        let r1 = [p[0] - a[0], p[1] - a[1], p[2] - a[2]];
        let r2 = [p[0] - b[0], p[1] - b[1], p[2] - b[2]];
        let r1_m = (r1[0] * r1[0] + r1[1] * r1[1] + r1[2] * r1[2]).sqrt();
        let r2_m = (r2[0] * r2[0] + r2[1] * r2[1] + r2[2] * r2[2]).sqrt();
        let cx = r1[1] * r2[2] - r1[2] * r2[1];
        let cy = r1[2] * r2[0] - r1[0] * r2[2];
        let cz = r1[0] * r2[1] - r1[1] * r2[0];
        let c_sq = cx * cx + cy * cy + cz * cz;
        if r1_m < 1e-7 || r2_m < 1e-7 || c_sq < 1e-12 {
            return [0.0, 0.0, 0.0];
        }
        let r0 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        let dot1 = (r0[0] * r1[0] + r0[1] * r1[1] + r0[2] * r1[2]) / r1_m;
        let dot2 = (r0[0] * r2[0] + r0[1] * r2[1] + r0[2] * r2[2]) / r2_m;
        let k = (dot1 - dot2) / (4.0 * std::f64::consts::PI * (c_sq + 1e-10));
        [k * cx, k * cy, k * cz]
    }

    fn semi_infinite_x(p: [f64; 3], start: [f64; 3], sign: f64) -> [f64; 3] {
        // Yarı-sonsuz +x yönünde girdap çizgisi (start -> +inf)
        let r = [p[0] - start[0], p[1] - start[1], p[2] - start[2]];
        let r_m = (r[0] * r[0] + r[1] * r[1] + r[2] * r[2]).sqrt();
        if r_m < 1e-7 {
            return [0.0, 0.0, 0.0];
        }
        // e_x x r = [0, -r_z, r_y]
        let perp_sq = r[1] * r[1] + r[2] * r[2];
        if perp_sq < 1e-10 {
            return [0.0, 0.0, 0.0];
        }
        let k = sign * (1.0 + r[0] / r_m) / (4.0 * std::f64::consts::PI * (perp_sq + 1e-8));
        [0.0, -k * r[2], k * r[1]]
    }

    fn horseshoe_velocity(p: [f64; 3], panel: &HorseshoePanel) -> [f64; 3] {
        let v_bound = Self::biot_savart_segment(p, panel.va, panel.vb);
        let v_t1 = Self::semi_infinite_x(p, panel.va, -1.0);
        let v_t2 = Self::semi_infinite_x(p, panel.vb, 1.0);
        [
            v_bound[0] + v_t1[0] + v_t2[0],
            v_bound[1] + v_t1[1] + v_t2[1],
            v_bound[2] + v_t1[2] + v_t2[2],
        ]
    }

    fn trailing_velocity(p: [f64; 3], panel: &HorseshoePanel) -> [f64; 3] {
        let v_t1 = Self::semi_infinite_x(p, panel.va, -1.0);
        let v_t2 = Self::semi_infinite_x(p, panel.vb, 1.0);
        [v_t1[0] + v_t2[0], v_t1[1] + v_t2[1], v_t1[2] + v_t2[2]]
    }

    /// Vatistas / Lamb-Oseen çekirdekli düzenli (tekilliksiz) 3D Biot-Savart alan değerlendirmesi
    fn velocity_field_at(
        p: [f64; 3],
        v_inf: [f64; 3],
        panels: &[HorseshoePanel],
        gamma: &[f64],
        r_core: f64,
    ) -> [f64; 3] {
        let rc2 = r_core * r_core;
        let mut vx = v_inf[0];
        let mut vy = v_inf[1];
        let mut vz = v_inf[2];

        for (j, panel) in panels.iter().enumerate() {
            let g = gamma[j];
            if g.abs() < 1e-12 {
                continue;
            }
            // 1) Bağlı 1/4-veter girdap segmenti (Vatistas çekirdek)
            let a = panel.va;
            let b = panel.vb;
            let r1 = [p[0] - a[0], p[1] - a[1], p[2] - a[2]];
            let r2 = [p[0] - b[0], p[1] - b[1], p[2] - b[2]];
            let r1_m = (r1[0] * r1[0] + r1[1] * r1[1] + r1[2] * r1[2]).sqrt();
            let r2_m = (r2[0] * r2[0] + r2[1] * r2[1] + r2[2] * r2[2]).sqrt();
            if r1_m > 1e-6 && r2_m > 1e-6 {
                let r0 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
                let r0_sq = r0[0] * r0[0] + r0[1] * r0[1] + r0[2] * r0[2];
                let cx = r1[1] * r2[2] - r1[2] * r2[1];
                let cy = r1[2] * r2[0] - r1[0] * r2[2];
                let cz = r1[0] * r2[1] - r1[1] * r2[0];
                let c_sq = cx * cx + cy * cy + cz * cz;
                let dot1 = (r0[0] * r1[0] + r0[1] * r1[1] + r0[2] * r1[2]) / r1_m;
                let dot2 = (r0[0] * r2[0] + r0[1] * r2[1] + r0[2] * r2[2]) / r2_m;
                let k = g * (dot1 - dot2) / (4.0 * std::f64::consts::PI * (c_sq + rc2 * r0_sq.max(1e-6)));
                vx += k * cx;
                vy += k * cy;
                vz += k * cz;
            }
            // 2) İki yarı-sonsuz firar girdabı (Vatistas çekirdekli)
            for (start, sgn) in [(a, -1.0_f64), (b, 1.0_f64)] {
                let r = [p[0] - start[0], p[1] - start[1], p[2] - start[2]];
                let r_m = (r[0] * r[0] + r[1] * r[1] + r[2] * r[2]).sqrt().max(1e-6);
                let perp_sq = r[1] * r[1] + r[2] * r[2];
                let k = g * sgn * (1.0 + r[0] / r_m)
                    / (4.0 * std::f64::consts::PI * (perp_sq + rc2));
                vy += -k * r[2];
                vz += k * r[1];
            }
        }
        [vx, vy, vz]
    }

    /// Gerçek 3D kanat ucu girdap şeritleri (RK2 entegrasyonu) + Trefftz X-kesiti hesaplar
    fn compute_3d_vortex_field(
        cfg: &Vlm3DConfig,
        panels: &[HorseshoePanel],
        gamma: &[f64],
    ) -> (Vec<VortexStreamline3D>, TrefftzWakeSlice) {
        let c = cfg.wing_chord_mean_m;
        let half_b = 0.5 * cfg.wing_span_m;
        let a = cfg.aoa_deg.to_radians();
        let v_inf = [a.cos(), 0.0, a.sin()];
        let r_core = (0.055 * c).max(0.012);
        let x_qc = 0.25 * c;
        let ca = a.cos();
        let sa = a.sin();
        let dih_tan = cfg.dihedral_deg.to_radians().tan();
        let sweep_tan = cfg.sweep_deg.to_radians().tan();

        // Gövde ekseninden rüzgar eksenine (-AoA) dönüşüm (flow_viz.py ile birebir hizalı!)
        let to_wind = |p: [f64; 3]| -> [f64; 3] {
            let dx = p[0] - x_qc;
            let dz = p[2];
            [x_qc + dx * ca + dz * sa, p[1], -dx * sa + dz * ca]
        };

        // Kök sirkülasyonu (ana kanat orta panellerinin toplamı)
        let mut root_gamma = 0.0_f64;
        for (j, p) in panels.iter().enumerate() {
            if p.vortex_mid[0] < x_qc + c && p.vortex_mid[1].abs() < 0.16 * half_b {
                root_gamma += gamma[j];
            }
        }
        let root_circ_norm = (0.5 * root_gamma) / c.max(1e-6);

        // 1) 3D Biot-Savart Akım Çizgileri:
        //    - Sol ve sağ kanat uçlarında 4'er adet helisel sarmal şerit (kanat ucu girdabı)
        //    - Orta açıklıkta 6 adet 3D aşağı yönlü akım (downwash) şeridi
        let mut seeds: Vec<(&str, [f64; 3], usize)> = Vec::new();
        let tip_x = x_qc + half_b * sweep_tan - 0.10 * c;
        let tip_z = half_b * dih_tan;
        for (kind, sgn) in [("tip_vortex_left", -1.0_f64), ("tip_vortex_right", 1.0_f64)] {
            let ring_offsets = [
                (0.955, 0.035),
                (0.990, -0.045),
                (1.020, 0.025),
                (0.975, -0.015),
            ];
            for (y_frac, z_off_c) in ring_offsets {
                seeds.push((kind, [tip_x, sgn * y_frac * half_b, tip_z + z_off_c * c], 38));
            }
        }
        for y_frac in [-0.70_f64, -0.45, -0.22, 0.22, 0.45, 0.70] {
            let ay = y_frac.abs() * half_b;
            let z0 = ay * dih_tan + 0.07 * c - 0.65 * c * sa;
            seeds.push(("downwash", [x_qc - 0.65 * c, y_frac * half_b, z0], 34));
        }

        let ds = 0.11 * c;
        let eps = 0.02 * c;
        let mut streamlines = Vec::with_capacity(seeds.len());
        for (kind, start_p, n_steps) in seeds {
            let mut p = start_p;
            let mut pts = Vec::with_capacity(n_steps);
            for _ in 0..n_steps {
                let v1 = Self::velocity_field_at(p, v_inf, panels, gamma, r_core);
                let spd = (v1[0] * v1[0] + v1[1] * v1[1] + v1[2] * v1[2]).sqrt().max(1e-6);
                // Yerel akış yönlü girdaplık (swirl) kestirimi: dvz/dy - dvy/dz
                let vp_y = Self::velocity_field_at([p[0], p[1] + eps, p[2]], v_inf, panels, gamma, r_core);
                let vm_y = Self::velocity_field_at([p[0], p[1] - eps, p[2]], v_inf, panels, gamma, r_core);
                let vp_z = Self::velocity_field_at([p[0], p[1], p[2] + eps], v_inf, panels, gamma, r_core);
                let vm_z = Self::velocity_field_at([p[0], p[1], p[2] - eps], v_inf, panels, gamma, r_core);
                let omega_x = ((vp_y[2] - vm_y[2]) - (vp_z[1] - vm_z[1])) / (2.0 * eps);

                let pw = to_wind(p);
                pts.push([pw[0], pw[1], pw[2], spd, omega_x * c]);

                // 2. Derece Runge-Kutta (Midpoint) 3D akım çizgisi adımı
                let p_mid = [
                    p[0] + 0.5 * ds * v1[0] / spd,
                    p[1] + 0.5 * ds * v1[1] / spd,
                    p[2] + 0.5 * ds * v1[2] / spd,
                ];
                let v2 = Self::velocity_field_at(p_mid, v_inf, panels, gamma, r_core);
                let spd2 = (v2[0] * v2[0] + v2[1] * v2[1] + v2[2] * v2[2]).sqrt().max(1e-6);
                p = [
                    p[0] + ds * v2[0] / spd2,
                    p[1] + ds * v2[1] / spd2,
                    p[2] + ds * v2[2] / spd2,
                ];
            }
            streamlines.push(VortexStreamline3D {
                kind: kind.to_string(),
                points: pts,
            });
        }

        // 2) Trefftz X-Düzlemi Enine Girdap Kesiti (kanat firar kenarının arkasında, kuyruk önü)
        let x_plane_wind = x_qc + (cfg.tail_arm_m * 0.72).max(1.35 * c);
        let ny = 48usize;
        let nz = 28usize;
        let y_min = -1.24 * half_b;
        let y_max = 1.24 * half_b;
        let z_min = -0.30 * cfg.wing_span_m;
        let z_max = 0.34 * cfg.wing_span_m;
        let dy = (y_max - y_min) / ((ny - 1) as f64);
        let dz = (z_max - z_min) / ((nz - 1) as f64);

        let mut vy_norm = vec![0.0_f64; ny * nz];
        let mut vz_norm = vec![0.0_f64; ny * nz];
        // Rüzgar ekseninden gövde eksenine ters dönüş (+AoA) ile tam Biot-Savart örneklemesi
        let from_wind = |xw: f64, yw: f64, zw: f64| -> [f64; 3] {
            let dx = xw - x_qc;
            [x_qc + dx * ca - zw * sa, yw, dx * sa + zw * ca]
        };
        for iz in 0..nz {
            let zw = z_min + (iz as f64) * dz;
            for iy in 0..ny {
                let yw = y_min + (iy as f64) * dy;
                let pb = from_wind(x_plane_wind, yw, zw);
                let vb = Self::velocity_field_at(pb, v_inf, panels, gamma, r_core * 1.15);
                // Hızı rüzgar eksenine döndür (serbest akım v_z_w = 0, saf indüklenmiş enine hız!)
                let vy_w = vb[1];
                let vz_w = -vb[0] * sa + vb[2] * ca;
                let idx = iz * ny + iy;
                vy_norm[idx] = vy_w;
                vz_norm[idx] = vz_w;
            }
        }
        let mut vorticity_x = vec![0.0_f64; ny * nz];
        let mut max_abs_wx = 1e-6_f64;
        for iz in 1..(nz - 1) {
            for iy in 1..(ny - 1) {
                let dvz_dy = (vz_norm[iz * ny + (iy + 1)] - vz_norm[iz * ny + (iy - 1)]) / (2.0 * dy);
                let dvy_dz = (vy_norm[(iz + 1) * ny + iy] - vy_norm[(iz - 1) * ny + iy]) / (2.0 * dz);
                let wx = dvz_dy - dvy_dz;
                vorticity_x[iz * ny + iy] = wx;
                if wx.abs() > max_abs_wx {
                    max_abs_wx = wx.abs();
                }
            }
        }

        let trefftz = TrefftzWakeSlice {
            x_m: x_plane_wind,
            y_min_m: y_min,
            y_max_m: y_max,
            z_min_m: z_min,
            z_max_m: z_max,
            ny,
            nz,
            vy_norm,
            vz_norm,
            vorticity_x,
            max_abs_vorticity_x: max_abs_wx,
            root_circulation_norm: root_circ_norm,
        };
        (streamlines, trefftz)
    }

    fn solve_linear(mut a: Vec<Vec<f64>>, mut b: Vec<f64>) -> Result<Vec<f64>, String> {
        let n = b.len();
        for col in 0..n {
            let mut piv = col;
            let mut max_v = a[col][col].abs();
            for (row, rdata) in a.iter().enumerate().skip(col + 1) {
                if rdata[col].abs() > max_v {
                    max_v = rdata[col].abs();
                    piv = row;
                }
            }
            if max_v < 1e-13 {
                return Err("3D VLM matrisi tekil.".to_string());
            }
            if piv != col {
                a.swap(col, piv);
                b.swap(col, piv);
            }
            let diag = a[col][col];
            let piv_row = a[col].clone();
            for row in (col + 1)..n {
                let f = a[row][col] / diag;
                b[row] -= f * b[col];
                for (dst, &src) in a[row][col..].iter_mut().zip(&piv_row[col..]) {
                    *dst -= f * src;
                }
            }
        }
        let mut x = vec![0.0_f64; n];
        for i in (0..n).rev() {
            let mut sum = b[i];
            for k in (i + 1)..n {
                sum -= a[i][k] * x[k];
            }
            x[i] = sum / a[i][i];
        }
        Ok(x)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_vlm3d_wing_tail_stability_and_dihedral_effect() {
        let cfg = Vlm3DConfig {
            wing_span_m: 1.8,
            wing_chord_mean_m: 0.25,
            taper_ratio: 0.75,
            sweep_deg: 4.0,
            dihedral_deg: 3.0,
            washout_deg: -2.0,
            alpha_l0_deg: -2.07,
            tail_arm_m: 0.65,
            htail_span_m: 0.65,
            htail_chord_m: 0.14,
            cg_mac_frac: 0.28,
            aoa_deg: 6.0,
        };
        let rep = Vlm3DSolver::solve(&cfg).unwrap();
        assert_eq!(rep.total_panels, 48);
        assert!(rep.cl_alpha_per_rad > 3.8 && rep.cl_alpha_per_rad < 6.0, "VLM C_La={}", rep.cl_alpha_per_rad);
        assert!(rep.cm_alpha_per_rad < -0.2, "Statically stable wing+tail must have C_ma < 0, got {}", rep.cm_alpha_per_rad);
        assert!(rep.static_margin_pct > 5.0 && rep.static_margin_pct < 45.0, "VLM SM={}%", rep.static_margin_pct);
        assert!(rep.cl_beta_per_rad < 0.0, "Positive 3° dihedral must give negative C_l_beta, got {}", rep.cl_beta_per_rad);
        assert_eq!(rep.streamlines_3d.len(), 14, "Expected 8 tip vortex + 6 downwash 3D streamlines");
        assert!(rep.trefftz_wake.max_abs_vorticity_x > 0.1, "Trefftz wake must resolve counter-rotating wingtip vortices");
        // Sol ve sağ kanat uçlarında zıt işaretli girdaplık (Helmholtz korunumu) kontrolü
        let ny = rep.trefftz_wake.ny;
        let nz = rep.trefftz_wake.nz;
        let mut left_min = 0.0_f64;
        let mut right_max = 0.0_f64;
        for iz in 0..nz {
            for iy in 0..(ny / 2) {
                left_min = left_min.min(rep.trefftz_wake.vorticity_x[iz * ny + iy]);
            }
            for iy in (ny / 2)..ny {
                right_max = right_max.max(rep.trefftz_wake.vorticity_x[iz * ny + iy]);
            }
        }
        assert!(left_min < -0.1 && right_max > 0.1, "Counter-rotating tip vortices failed: left={} right={}", left_min, right_max);
    }
}
