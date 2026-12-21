// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
// Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
// Matematik Çekirdeği — XFOIL-Sınıfı 2D Hess-Smith Panel + İntegral Viskoz Sınır Tabaka Çözücüsü
//
// Fiziksel Yöntemler:
//   1. Hess-Smith Sabit Kaynak + Sabit Sirkülasyon Panel Yöntemi (Katz & Plotkin, Ch. 11) + Kutta Koşulu
//   2. Thwaites Laminer Sınır Tabaka İntegrali (White, Viscous Fluid Flow)
//   3. Michel Geçiş Kriteri + Laminer Ayrılma Kabarcığı (LSB, lambda <= -0.09) Tespiti
//   4. Head Türbülanslı Sınır Tabaka (Entrainment) + Ludwieg-Tillmann C_f
//   5. Squire-Young İz (Wake) Sürükleme Formülü (C_D) + Çeyrek-Veter Yunuslama Momenti (C_m,c/4)

use crate::flow::Naca4Airfoil;
use serde::{Deserialize, Serialize};

/// 2D Panel + Viskoz Sınır Tabaka Çözüm Sonucu (XFOIL-sınıfı)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PanelBlResult {
    pub airfoil_code: String,
    pub aoa_deg: f64,
    pub reynolds: f64,
    pub n_panels: usize,
    /// İnviskoz + viskoz düzeltmeli 2D taşıma katsayısı C_L
    pub cl: f64,
    /// Squire-Young viskoz profil sürükleme katsayısı C_D (sürtünme + basınç/iz)
    pub cd: f64,
    /// Çeyrek-veter yunuslama momenti katsayısı C_m,c/4 (negatif = burun aşağı)
    pub cm_quarter: f64,
    /// 2D aerodinamik verimlilik L/D
    pub cl_cd: f64,
    /// Üst yüzey laminer->türbülans geçiş noktası x_tr/c ∈ [0, 1]
    pub x_tr_upper: f64,
    /// Alt yüzey laminer->türbülans geçiş noktası x_tr/c ∈ [0, 1]
    pub x_tr_lower: f64,
    /// Laminer ayrılma kabarcığı (LSB) tespit edildi mi?
    pub lsb_detected_upper: bool,
    pub lsb_detected_lower: bool,
    /// Firar kenarı momentum kalınlığı theta_TE / c (üst + alt)
    pub theta_te_upper: f64,
    pub theta_te_lower: f64,
    /// Firar kenarı şekil faktörü H_TE (üst)
    pub h_te_upper: f64,
    /// Yüzey basınç katsayısı dağılımı [x/c, Cp] (alt TE -> LE -> üst TE)
    pub cp_surface: Vec<[f64; 2]>,
}

pub struct PanelBlSolver;

impl PanelBlSolver {
    /// NACA 4-haneli profil için 2D Hess-Smith Panel + Thwaites/Michel/Head/Squire-Young çözümü
    pub fn solve(airfoil_code: &str, aoa_deg: f64, reynolds: f64, n_per_side: usize) -> Result<PanelBlResult, String> {
        let airfoil = Naca4Airfoil::parse(airfoil_code)?;
        if !aoa_deg.is_finite() || aoa_deg.abs() > 20.0 {
            return Err(format!("Panel+BL için AoA [-20°, +20°] aralığında olmalıdır: {}", aoa_deg));
        }
        if !reynolds.is_finite() || reynolds < 1e4 {
            return Err(format!("Panel+BL için Reynolds >= 1e4 olmalıdır: {}", reynolds));
        }
        let n_side = n_per_side.clamp(24, 80);

        // 1. Kosinüs kümelenmiş kapalı profil düğümleri: alt TE (x=1) -> LE (x=0) -> üst TE (x=1)
        let mut nodes: Vec<[f64; 2]> = Vec::with_capacity(2 * n_side + 1);
        for i in 0..=n_side {
            let beta = std::f64::consts::PI * (i as f64) / (n_side as f64);
            let x = 0.5 * (1.0 + beta.cos()); // 1.0 -> 0.0
            let (yc, dyc) = airfoil.camber_and_slope(x);
            let yt = airfoil.half_thickness(x);
            let th = dyc.atan();
            if i == 0 {
                nodes.push([1.0, 0.0]);
            } else if i == n_side {
                nodes.push([0.0, 0.0]);
            } else {
                nodes.push([x + yt * th.sin(), yc - yt * th.cos()]);
            }
        }
        for i in 1..=n_side {
            let beta = std::f64::consts::PI * (i as f64) / (n_side as f64);
            let x = 0.5 * (1.0 - beta.cos()); // 0.0 -> 1.0
            let (yc, dyc) = airfoil.camber_and_slope(x);
            let yt = airfoil.half_thickness(x);
            let th = dyc.atan();
            if i == n_side {
                nodes.push([1.0, 0.0]);
            } else {
                nodes.push([x - yt * th.sin(), yc + yt * th.cos()]);
            }
        }

        let n = nodes.len() - 1; // toplam panel sayısı = 2 * n_side
        let mut xm = vec![0.0_f64; n];
        let mut ym = vec![0.0_f64; n];
        let mut len = vec![0.0_f64; n];
        let mut sin_t = vec![0.0_f64; n];
        let mut cos_t = vec![0.0_f64; n];
        let mut theta = vec![0.0_f64; n];

        for i in 0..n {
            let dx = nodes[i + 1][0] - nodes[i][0];
            let dy = nodes[i + 1][1] - nodes[i][1];
            let l = (dx * dx + dy * dy).sqrt().max(1e-12);
            xm[i] = 0.5 * (nodes[i][0] + nodes[i + 1][0]);
            ym[i] = 0.5 * (nodes[i][1] + nodes[i + 1][1]);
            len[i] = l;
            cos_t[i] = dx / l;
            sin_t[i] = dy / l;
            theta[i] = dy.atan2(dx);
        }

        // 2. Hess-Smith Etki Katsayıları (A_ij kaynak + B_ij girdap)
        let alpha = aoa_deg.to_radians();
        let cos_a = alpha.cos();
        let sin_a = alpha.sin();
        let two_pi = 2.0 * std::f64::consts::PI;

        let mut mat = vec![vec![0.0_f64; n + 1]; n + 1];
        let mut rhs = vec![0.0_f64; n + 1];
        let mut vt_src = vec![vec![0.0_f64; n]; n];
        let mut vt_vor = vec![0.0_f64; n];

        for i in 0..n {
            let mut sum_vor_n = 0.0;
            let mut sum_vor_t = 0.0;
            for j in 0..n {
                let (ln_r, beta_ij) = if i == j {
                    (0.0, std::f64::consts::PI)
                } else {
                    let dx1 = xm[i] - nodes[j][0];
                    let dy1 = ym[i] - nodes[j][1];
                    let dx2 = xm[i] - nodes[j + 1][0];
                    let dy2 = ym[i] - nodes[j + 1][1];
                    let r1 = (dx1 * dx1 + dy1 * dy1).sqrt().max(1e-14);
                    let r2 = (dx2 * dx2 + dy2 * dy2).sqrt().max(1e-14);
                    let ln_ratio = (r2 / r1).ln();
                    let dot = dx1 * dx2 + dy1 * dy2;
                    let cross = dx1 * dy2 - dy1 * dx2;
                    let b = cross.atan2(dot);
                    (ln_ratio, b)
                };
                let dth = theta[i] - theta[j];
                let sd = dth.sin();
                let cd = dth.cos();

                // Panel j'nin panel i'deki normal ve teğetsel hız etkisi (dış normal = (-sin_t, cos_t))
                let vn_q = (sd * ln_r + cd * beta_ij) / two_pi;
                let vt_q = (sd * beta_ij - cd * ln_r) / two_pi;
                let vn_g = (cd * ln_r - sd * beta_ij) / two_pi;
                let vt_g = (cd * beta_ij + sd * ln_r) / two_pi;

                mat[i][j] = vn_q;
                vt_src[i][j] = vt_q;
                sum_vor_n += vn_g;
                sum_vor_t += vt_g;
            }
            mat[i][n] = sum_vor_n;
            vt_vor[i] = sum_vor_t;
            // Akış teğetlik koşulu: V_inf · n_i = -cos_a * sin_t + sin_a * cos_t = sin(alpha - theta_i)
            rhs[i] = -(sin_a * cos_t[i] - cos_a * sin_t[i]);
        }

        // Kutta koşulu: V_t[0] + V_t[n-1] = 0
        for j in 0..n {
            mat[n][j] = vt_src[0][j] + vt_src[n - 1][j];
        }
        mat[n][n] = vt_vor[0] + vt_vor[n - 1];
        rhs[n] = -((cos_a * cos_t[0] + sin_a * sin_t[0]) + (cos_a * cos_t[n - 1] + sin_a * sin_t[n - 1]));

        let sol = Self::solve_linear_system(mat, rhs)?;
        let gamma = sol[n];

        // 3. Yüzey Teğetsel Hızı u_e/U_inf, Basınç Katsayısı Cp, İnviskoz C_L ve C_m,c/4
        let mut vt = vec![0.0_f64; n];
        let mut cp = vec![0.0_f64; n];
        let mut cp_surface = Vec::with_capacity(n);
        let mut cx_force = 0.0_f64;
        let mut cy_force = 0.0_f64;
        let mut cm_quarter = 0.0_f64;

        for i in 0..n {
            let mut vti = cos_a * cos_t[i] + sin_a * sin_t[i] + gamma * vt_vor[i];
            for j in 0..n {
                vti += sol[j] * vt_src[i][j];
            }
            vt[i] = vti;
            let cpi = 1.0 - vti * vti;
            cp[i] = cpi;
            cp_surface.push([xm[i], cpi]);

            // Dış normal n = (-sin_t, cos_t); akışkanın yüzeye uyguladığı basınç kuvveti = -Cp * n * ds
            let dfx = cpi * sin_t[i] * len[i];
            let dfy = -cpi * cos_t[i] * len[i];
            cx_force += dfx;
            cy_force += dfy;
            // Çeyrek-veter (0.25, 0) etrafında burun-yukarı pozitif moment: dM = -(x - 0.25)*dfy + y*dfx
            cm_quarter += -(xm[i] - 0.25) * dfy + ym[i] * dfx;
        }

        let cl_inv = cy_force * cos_a - cx_force * sin_a;

        // 4. Durma Noktasını (Stagnation Point) Bul ve Üst/Alt Viskoz Sınır Tabakaları Yürüt
        // Panel 0..n_side: alt yüzey (TE -> LE, akış -s yönünde yani vt < 0 beklenir)
        // Panel n_side..n: üst yüzey (LE -> TE, akış +s yönünde yani vt > 0 beklenir)
        let mut stag_idx = n_side;
        let mut min_abs_v = f64::INFINITY;
        let lo_st = n_side.saturating_sub(12);
        let hi_st = (n_side + 12).min(n - 1);
        for (i, &v_i) in vt.iter().enumerate().take(hi_st + 1).skip(lo_st) {
            if v_i.abs() < min_abs_v {
                min_abs_v = v_i.abs();
                stag_idx = i;
            }
        }

        // Üst yüzey akış yolu: stag_idx -> n-1 (TE)
        let mut s_up = Vec::new();
        let mut u_up = Vec::new();
        let mut x_up = Vec::new();
        let mut acc_s = 0.0;
        for i in stag_idx..n {
            if i > stag_idx {
                let dx = xm[i] - xm[i - 1];
                let dy = ym[i] - ym[i - 1];
                acc_s += (dx * dx + dy * dy).sqrt();
            }
            s_up.push(acc_s);
            u_up.push(vt[i].abs().max(0.05));
            x_up.push(xm[i]);
        }

        // Alt yüzey akış yolu: stag_idx -> 0 (TE)
        let mut s_lo = Vec::new();
        let mut u_lo = Vec::new();
        let mut x_lo = Vec::new();
        acc_s = 0.0;
        for k in 0..=stag_idx {
            let i = stag_idx - k;
            if k > 0 {
                let prev = stag_idx - k + 1;
                let dx = xm[i] - xm[prev];
                let dy = ym[i] - ym[prev];
                acc_s += (dx * dx + dy * dy).sqrt();
            }
            s_lo.push(acc_s);
            u_lo.push(vt[i].abs().max(0.05));
            x_lo.push(xm[i]);
        }

        let bl_up = Self::march_boundary_layer(&s_up, &u_up, &x_up, reynolds);
        let bl_lo = Self::march_boundary_layer(&s_lo, &u_lo, &x_lo, reynolds);

        // 5. Squire-Young İz Sürükleme Formülü: C_D = 2 * sum(theta_TE * (u_e_TE)^((H_TE + 5)/2))
        let cd_up = 2.0 * bl_up.theta_te * bl_up.ue_te.powf(0.5 * (bl_up.h_te + 5.0));
        let cd_lo = 2.0 * bl_lo.theta_te * bl_lo.ue_te.powf(0.5 * (bl_lo.h_te + 5.0));
        let cd = (cd_up + cd_lo).max(0.0025);

        // Hafif viskoz decambering (sınır tabaka yer değiştirme kalınlığı etkisi: ~%4-8 C_L azalımı)
        let visc_factor = (1.0 - 1.8 * (bl_up.theta_te + bl_lo.theta_te)).clamp(0.82, 0.99);
        let cl = cl_inv * visc_factor;
        let cl_cd = if cd > 1e-9 { cl / cd } else { 0.0 };

        Ok(PanelBlResult {
            airfoil_code: airfoil.code,
            aoa_deg,
            reynolds,
            n_panels: n,
            cl,
            cd,
            cm_quarter,
            cl_cd,
            x_tr_upper: bl_up.x_tr,
            x_tr_lower: bl_lo.x_tr,
            lsb_detected_upper: bl_up.lsb_detected,
            lsb_detected_lower: bl_lo.lsb_detected,
            theta_te_upper: bl_up.theta_te,
            theta_te_lower: bl_lo.theta_te,
            h_te_upper: bl_up.h_te,
            cp_surface,
        })
    }

    fn march_boundary_layer(s: &[f64], ue: &[f64], x: &[f64], re: f64) -> BlSideResult {
        let m = s.len();
        if m < 3 {
            return BlSideResult {
                theta_te: 0.002,
                h_te: 1.4,
                ue_te: 0.95,
                x_tr: 1.0,
                lsb_detected: false,
            };
        }

        let nu = 1.0 / re;
        let mut int_u5 = 0.0_f64;
        let mut theta = (0.075 * nu / ue[0].max(0.1)).sqrt().min(1e-3);
        let mut h = 2.59_f64;
        let mut turbulent = false;
        let mut x_tr = 1.0_f64;
        let mut lsb_detected = false;
        let mut h1 = 3.3 + 0.8234 * (1.4_f64 - 1.1).powf(-1.287);

        for i in 1..m {
            let ds = (s[i] - s[i - 1]).max(1e-7);
            let u0 = ue[i - 1].max(0.05);
            let u1 = ue[i].max(0.05);
            let um = 0.5 * (u0 + u1);
            let du_ds = (u1 - u0) / ds;

            if !turbulent {
                // Thwaites laminer integrali
                int_u5 += 0.5 * (u0.powi(5) + u1.powi(5)) * ds;
                theta = (0.45 * nu * int_u5 / u1.powi(6)).max(1e-12).sqrt();
                let lam = (theta * theta / nu) * du_ds;
                let lam_c = lam.clamp(-0.09, 0.25);
                // Cebeci-Bradshaw H(lambda) korelasyonu
                h = if lam_c >= 0.0 {
                    2.61 - 3.75 * lam_c + 5.24 * lam_c * lam_c
                } else {
                    2.088 + 0.0731 / (lam_c + 0.14)
                };

                let re_theta = u1 * theta / nu;
                let re_s = u1 * s[i].max(1e-6) / nu;
                let re_theta_michel = 1.174 * (1.0 + 22400.0 / re_s.max(1.0)) * re_s.powf(0.46);

                if lam <= -0.09 || re_theta >= re_theta_michel {
                    turbulent = true;
                    x_tr = x[i].clamp(0.0, 1.0);
                    if lam <= -0.09 {
                        lsb_detected = true;
                    }
                    // Geçiş sonrası türbülanslı başlangıç H ≈ 1.45 (LSB varsa hafifçe daha kalın)
                    h = if lsb_detected { 1.65 } else { 1.40 };
                    h1 = Self::head_h1_from_h(h);
                }
            } else {
                // Head türbülanslı sınır tabaka (entrainment) + Ludwieg-Tillmann C_f
                let re_theta = (um * theta / nu).max(50.0);
                let cf = (0.246 * 10.0_f64.powf(-0.678 * h) * re_theta.powf(-0.268)).clamp(1e-5, 0.02);
                let dtheta_ds = 0.5 * cf - (h + 2.0) * (theta / um) * du_ds;
                let th_next = (theta + dtheta_ds * ds).max(1e-7);

                let ce = 0.0306 * (h1 - 3.0).max(0.35).powf(-0.6169);
                let th_h1_prev = theta * h1;
                let d_th_h1_ds = ce - (th_h1_prev / um) * du_ds;
                let th_h1_next = (th_h1_prev + d_th_h1_ds * ds).max(th_next * 3.35);

                theta = th_next;
                h1 = (th_h1_next / theta).clamp(3.35, 16.0);
                h = Self::head_h_from_h1(h1);
            }
        }

        BlSideResult {
            theta_te: theta,
            h_te: h.clamp(1.2, 3.2),
            ue_te: ue[m - 1].clamp(0.70, 1.15),
            x_tr,
            lsb_detected,
        }
    }

    fn head_h1_from_h(h: f64) -> f64 {
        let hc = h.clamp(1.15, 3.0);
        if hc <= 1.6 {
            3.3 + 0.8234 * (hc - 1.1).powf(-1.287)
        } else {
            3.3 + 1.5501 * (hc - 0.6778).powf(-3.064)
        }
    }

    fn head_h_from_h1(h1: f64) -> f64 {
        let h1c = h1.clamp(3.35, 16.0);
        if h1c >= 5.3 {
            1.1 + ((h1c - 3.3) / 0.8234).powf(-1.0 / 1.287)
        } else {
            0.6778 + ((h1c - 3.3) / 1.5501).powf(-1.0 / 3.064)
        }
    }

    fn solve_linear_system(mut a: Vec<Vec<f64>>, mut b: Vec<f64>) -> Result<Vec<f64>, String> {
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
            if max_v < 1e-14 {
                return Err("Panel doğrusal sistemi tekil (singular matrix).".to_string());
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

struct BlSideResult {
    theta_te: f64,
    h_te: f64,
    ue_te: f64,
    x_tr: f64,
    lsb_detected: bool,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_naca0012_wind_tunnel_benchmark_zero_aoa() {
        // Abbott & von Doenhoff NACA 0012, Re = 3e6, AoA = 0°: C_L = 0, C_D ≈ 0.0055..0.0085, C_m = 0
        let res = PanelBlSolver::solve("0012", 0.0, 3_000_000.0, 40).unwrap();
        assert!(res.cl.abs() < 0.01, "NACA 0012 0° C_L={}", res.cl);
        assert!(res.cm_quarter.abs() < 0.01, "NACA 0012 0° C_m={}", res.cm_quarter);
        assert!(res.cd > 0.0045 && res.cd < 0.0105, "NACA 0012 Re=3e6 C_D unexpected: {}", res.cd);
    }

    #[test]
    fn test_naca2412_uav_reynolds_lift_drag_and_camber_moment() {
        // NACA 2412, Re = 3.3e5, AoA = 6°: C_L ≈ 0.80..1.00, C_D ≈ 0.008..0.025, C_m,c/4 < -0.02 (nose-down)
        let res = PanelBlSolver::solve("2412", 6.0, 330_000.0, 40).unwrap();
        assert!(res.cl > 0.72 && res.cl < 1.05, "NACA 2412 6° C_L={}", res.cl);
        assert!(res.cd > 0.006 && res.cd < 0.030, "NACA 2412 6° C_D={}", res.cd);
        assert!(res.cm_quarter < -0.02 && res.cm_quarter > -0.10, "NACA 2412 C_m,c/4={}", res.cm_quarter);
        assert!(res.cl_cd > 30.0, "2D airfoil L/D should be high, got {}", res.cl_cd);
    }
}
