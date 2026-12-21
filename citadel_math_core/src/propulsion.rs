// SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
// Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License (see LICENSE and COMMERCIAL_LICENSE.md).
// Matematik Çekirdeği — eCalc / Drela QPROP-Sınıfı BLDC Motor + BEMT Pervane + LiPo Tork Dengesi Çözücüsü
//
// Fiziksel Yöntemler:
//   1. Glauert Blade Element Momentum Theory (BEMT) + Prandtl Uç Kayıp Faktörü (F)
//   2. Mark Drela QPROP BLDC Motor Elektromekanik Modeli (Kv, Rm, I0, R_esc, R_bat)
//   3. Tam Tork Dengesi Kök Bulucu: Q_motor(Omega, throttle) == Q_prop(Omega, V_inf)

use serde::{Deserialize, Serialize};

/// BLDC Motor + Pervane + Pil Yapılandırması (eCalc / QPROP)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PropulsionConfig {
    /// Pervane çapı [inç] (örn. 13.0)
    pub prop_diameter_in: f64,
    /// Pervane hatvesi (pitch) [inç] (örn. 6.5)
    pub prop_pitch_in: f64,
    /// Kanat sayısı (genelde 2 veya 3)
    pub prop_blades: usize,
    /// Motor Kv [RPM/V]
    pub motor_kv: f64,
    /// Motor faz-faz iç direnci Rm [Ohm]
    pub motor_rm_ohm: f64,
    /// Motor yüksüz akımı I0 [A]
    pub motor_i0_a: f64,
    /// ESC iç direnci [Ohm]
    pub esc_r_ohm: f64,
    /// Batarya seri hücre sayısı (örn. 6S)
    pub battery_cells_s: u32,
    /// Batarya kapasitesi [mAh]
    pub battery_mah: f64,
    /// Batarya sürekli C-değeri
    pub battery_c_rating: f64,
    /// Batarya iç direnci [Ohm]
    pub battery_r_ohm: f64,
}

impl Default for PropulsionConfig {
    fn default() -> Self {
        Self {
            prop_diameter_in: 13.0,
            prop_pitch_in: 6.5,
            prop_blades: 2,
            motor_kv: 580.0,
            motor_rm_ohm: 0.065,
            motor_i0_a: 1.1,
            esc_r_ohm: 0.012,
            battery_cells_s: 6,
            battery_mah: 10_000.0,
            battery_c_rating: 25.0,
            battery_r_ohm: 0.035,
        }
    }
}

/// Tek bir gaz/hız noktasında çözülmüş Motor-Pervane Denge Noktası
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PropOperatingPoint {
    pub throttle: f64,
    pub airspeed_ms: f64,
    pub rpm: f64,
    pub thrust_n: f64,
    pub torque_nm: f64,
    pub shaft_power_w: f64,
    pub elec_power_w: f64,
    pub current_a: f64,
    pub voltage_loaded_v: f64,
    pub motor_efficiency: f64,
    pub prop_efficiency: f64,
    pub total_efficiency: f64,
    pub ct: f64,
    pub cp: f64,
    pub advance_ratio_j: f64,
    pub tip_mach: f64,
}

/// Tam eCalc / QPROP İtki Sistemi Raporu (Statik Tam Gaz + Seyir Denge Noktası)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PropulsionReport {
    pub prop_label: String,
    pub motor_kv: f64,
    pub battery_label: String,
    pub battery_max_cont_a: f64,
    pub static_full_throttle: PropOperatingPoint,
    pub cruise_point: PropOperatingPoint,
    pub max_static_twr: f64,
    pub cruise_throttle_pct: f64,
    pub recommended_esc_a: f64,
    pub propulsion_status: String,
}

pub struct PropulsionSolver;

impl PropulsionSolver {
    /// BEMT (Blade Element Momentum Theory) ile belirli (RPM, V_inf) için itki ve tork hesabı
    pub fn evaluate_prop_bemt(
        cfg: &PropulsionConfig,
        rpm: f64,
        airspeed_ms: f64,
        rho: f64,
        a_sound: f64,
    ) -> (f64, f64, f64, f64, f64, f64) {
        let d_m = cfg.prop_diameter_in * 0.0254;
        let p_m = cfg.prop_pitch_in * 0.0254;
        let r_tip = 0.5 * d_m;
        let b = (cfg.prop_blades.max(2)) as f64;
        let n_rps = (rpm / 60.0).max(1e-3);
        let omega = 2.0 * std::f64::consts::PI * n_rps;

        let n_stations = 12usize;
        let r_hub = 0.20 * r_tip;
        let dr = (r_tip - r_hub) / (n_stations as f64);

        let mut total_t = 0.0_f64;
        let mut total_q = 0.0_f64;

        for k in 0..n_stations {
            let r = r_hub + ((k as f64) + 0.5) * dr;
            let xi = r / r_tip;
            // Tipik APC/T-Motor İHA pervane veter dağılımı
            let chord = d_m * 0.105 * (std::f64::consts::PI * xi).sin().max(0.15).powf(0.7);
            let beta = (p_m / (2.0 * std::f64::consts::PI * r)).atan();
            let sigma = (b * chord) / (2.0 * std::f64::consts::PI * r);

            // Eksenel (vi) ve teğetsel (vt) indüksiyon sabit-nokta iterasyonu
            let mut v_ax = airspeed_ms + 0.08 * omega * r_tip;
            let mut v_tan = omega * r;

            for _ in 0..12 {
                let phi = v_ax.atan2(v_tan.max(1e-3));
                let sin_phi = phi.sin().max(0.03);
                let cos_phi = phi.cos().max(0.03);
                // Prandtl uç kayıp faktörü
                let f_arg = ((b * (r_tip - r)) / (2.0 * r * sin_phi)).min(20.0);
                let f_tip = ((2.0 / std::f64::consts::PI) * (-f_arg).exp().clamp(0.0, 0.9999).acos()).max(0.15);

                // Clark-Y benzeri pervane profili: alpha_L0 ≈ -2°, yumuşak stall kırılımı
                let alpha = beta - phi + 0.035;
                let cl = if alpha.abs() < 0.22 {
                    (5.7 * alpha).clamp(-0.6, 1.25)
                } else {
                    1.25 * alpha.signum() * (1.0 - 0.5 * (alpha.abs() - 0.22)).max(0.3)
                };
                let cd = 0.016 + 0.045 * cl * cl + if alpha.abs() > 0.22 { 0.4 * (alpha.abs() - 0.22) } else { 0.0 };

                let cn = cl * cos_phi - cd * sin_phi;
                let ct_loc = cl * sin_phi + cd * cos_phi;

                // Momentum eşleşmesi (gevşetmeli güncelleme)
                let k_ax = (sigma * cn) / (4.0 * f_tip * sin_phi * sin_phi);
                let k_tan = (sigma * ct_loc) / (4.0 * f_tip * sin_phi * cos_phi);
                let v_ax_new = if airspeed_ms > 0.5 {
                    airspeed_ms * (1.0 + k_ax.clamp(-0.3, 2.5))
                } else {
                    // Statik (V_inf = 0) momentum çözümü: v_i = sqrt(dT / (4*pi*r*dr*rho*F))
                    let w_sq = v_ax * v_ax + v_tan * v_tan;
                    let dt_dr = 0.5 * rho * w_sq * b * chord * cn.max(0.0);
                    (dt_dr / (4.0 * std::f64::consts::PI * r * rho * f_tip)).max(0.0).sqrt()
                };
                let a_prime = (k_tan / (1.0 + k_tan.max(-0.4))).clamp(-0.2, 0.35);
                let v_tan_new = omega * r * (1.0 - a_prime);

                v_ax = 0.55 * v_ax + 0.45 * v_ax_new;
                v_tan = 0.55 * v_tan + 0.45 * v_tan_new;
            }

            let phi = v_ax.atan2(v_tan.max(1e-3));
            let sin_phi = phi.sin();
            let cos_phi = phi.cos();
            let alpha = beta - phi + 0.035;
            let cl = if alpha.abs() < 0.22 {
                (5.7 * alpha).clamp(-0.6, 1.25)
            } else {
                1.25 * alpha.signum() * (1.0 - 0.5 * (alpha.abs() - 0.22)).max(0.3)
            };
            let cd = 0.016 + 0.045 * cl * cl + if alpha.abs() > 0.22 { 0.4 * (alpha.abs() - 0.22) } else { 0.0 };
            let w_sq = v_ax * v_ax + v_tan * v_tan;
            let cn = cl * cos_phi - cd * sin_phi;
            let ct_loc = cl * sin_phi + cd * cos_phi;

            total_t += 0.5 * rho * w_sq * b * chord * cn * dr;
            total_q += 0.5 * rho * w_sq * b * chord * ct_loc * r * dr;
        }

        let p_shaft = omega * total_q.max(0.0);
        let ct = total_t / (rho * n_rps * n_rps * d_m.powi(4)).max(1e-12);
        let cp = p_shaft / (rho * n_rps.powi(3) * d_m.powi(5)).max(1e-12);
        let j = airspeed_ms / (n_rps * d_m).max(1e-6);
        let tip_mach = (omega * r_tip) / a_sound.max(100.0);
        (total_t.max(0.0), total_q.max(0.0), ct, cp, j, tip_mach)
    }

    /// Belirli gaz (throttle ∈ [0.1, 1.0]) ve hava hızında Q_motor == Q_prop tork dengesini çözer
    pub fn solve_operating_point(
        cfg: &PropulsionConfig,
        throttle: f64,
        airspeed_ms: f64,
        rho: f64,
        a_sound: f64,
        soc_voltage_per_cell: f64,
    ) -> PropOperatingPoint {
        let u = throttle.clamp(0.10, 1.0);
        let v_ocv = (cfg.battery_cells_s as f64) * soc_voltage_per_cell;
        let kv_rad = cfg.motor_kv * (2.0 * std::f64::consts::PI / 60.0);
        let kt = 1.0 / kv_rad;
        let r_tot = cfg.motor_rm_ohm + cfg.esc_r_ohm + u * cfg.battery_r_ohm;

        let rpm_max_noload = (u * v_ocv) * cfg.motor_kv;
        let mut lo = 300.0_f64;
        let mut hi = rpm_max_noload.max(600.0);

        // Bisection: f(rpm) = Q_motor(rpm) - Q_prop(rpm) = 0
        for _ in 0..34 {
            let mid = 0.5 * (lo + hi);
            let omega = mid * (2.0 * std::f64::consts::PI / 60.0);
            let i_m = ((u * v_ocv - omega / kv_rad) / r_tot).max(0.0);
            let q_m = kt * (i_m - cfg.motor_i0_a).max(0.0);
            let (_, q_p, _, _, _, _) = Self::evaluate_prop_bemt(cfg, mid, airspeed_ms, rho, a_sound);
            if q_m > q_p {
                lo = mid;
            } else {
                hi = mid;
            }
        }

        let rpm = 0.5 * (lo + hi);
        let omega = rpm * (2.0 * std::f64::consts::PI / 60.0);
        let i_m = ((u * v_ocv - omega / kv_rad) / r_tot).max(0.0);
        let v_loaded = (v_ocv - i_m * u * cfg.battery_r_ohm).max(1.0);
        let (t_n, q_nm, ct, cp, j, tip_mach) = Self::evaluate_prop_bemt(cfg, rpm, airspeed_ms, rho, a_sound);
        let p_shaft = omega * q_nm;
        let p_elec = (v_loaded * i_m * u).max(p_shaft + 1e-3);
        let eta_m = (p_shaft / p_elec).clamp(0.0, 0.96);
        let eta_p = if airspeed_ms > 0.5 && p_shaft > 1e-3 {
            ((t_n * airspeed_ms) / p_shaft).clamp(0.0, 0.92)
        } else {
            0.0
        };
        let eta_tot = eta_m * eta_p;

        PropOperatingPoint {
            throttle: u,
            airspeed_ms,
            rpm,
            thrust_n: t_n,
            torque_nm: q_nm,
            shaft_power_w: p_shaft,
            elec_power_w: p_elec,
            current_a: i_m,
            voltage_loaded_v: v_loaded,
            motor_efficiency: eta_m,
            prop_efficiency: eta_p,
            total_efficiency: eta_tot,
            ct,
            cp,
            advance_ratio_j: j,
            tip_mach,
        }
    }

    /// Tam İHA itki analizi: Statik Tam Gaz (TWR, ESC, Pil-C) + Seyir İtkisi için gerekli gaz (%)
    pub fn analyze_uav_propulsion(
        cfg: &PropulsionConfig,
        weight_n: f64,
        cruise_drag_n: f64,
        cruise_speed_ms: f64,
        rho: f64,
        a_sound: f64,
    ) -> PropulsionReport {
        let static_full = Self::solve_operating_point(cfg, 1.0, 0.0, rho, a_sound, 3.7);
        let max_static_twr = static_full.thrust_n / weight_n.max(0.1);

        // Seyir sürüklemesini (cruise_drag_n) karşılayan gaz yüzdesini bisection ile bul
        let mut t_lo = 0.12_f64;
        let mut t_hi = 1.00_f64;
        for _ in 0..20 {
            let mid = 0.5 * (t_lo + t_hi);
            let pt = Self::solve_operating_point(cfg, mid, cruise_speed_ms, rho, a_sound, 3.7);
            if pt.thrust_n < cruise_drag_n {
                t_lo = mid;
            } else {
                t_hi = mid;
            }
        }
        let cruise_u = 0.5 * (t_lo + t_hi);
        let cruise_point = Self::solve_operating_point(cfg, cruise_u, cruise_speed_ms, rho, a_sound, 3.7);

        let battery_max_cont_a = (cfg.battery_mah / 1000.0) * cfg.battery_c_rating;
        let recommended_esc_a = (static_full.current_a * 1.30).ceil();
        let propulsion_status = if static_full.current_a > battery_max_cont_a {
            "UYARI: Tam gaz akımı pil C-sınırını aşıyor!".to_string()
        } else if static_full.tip_mach > 0.72 {
            "UYARI: Pervane uç hızı yüksek (Ma_uç > 0.72 — gürültü/kayıp)!".to_string()
        } else if cruise_u > 0.78 {
            "UYARI: Seyir gazı > %78 — motor/pervane yetersiz!".to_string()
        } else {
            format!(
                "DENGELİ (Seyir %{:.0} gaz · η_top={:.0}% · TWR={:.2})",
                cruise_u * 100.0,
                cruise_point.total_efficiency * 100.0,
                max_static_twr
            )
        };

        PropulsionReport {
            prop_label: format!("{}x{} ({}B)", cfg.prop_diameter_in, cfg.prop_pitch_in, cfg.prop_blades),
            motor_kv: cfg.motor_kv,
            battery_label: format!("{}S {:.0}mAh {}C", cfg.battery_cells_s, cfg.battery_mah, cfg.battery_c_rating),
            battery_max_cont_a,
            static_full_throttle: static_full,
            cruise_point,
            max_static_twr,
            cruise_throttle_pct: cruise_u * 100.0,
            recommended_esc_a,
            propulsion_status,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_qprop_bemt_equilibrium_13x65_uav() {
        let cfg = PropulsionConfig::default();
        let rep = PropulsionSolver::analyze_uav_propulsion(&cfg, 44.13, 5.5, 20.0, 1.167, 338.4);
        assert!(rep.static_full_throttle.thrust_n > 20.0 && rep.static_full_throttle.thrust_n < 80.0,
            "13x6.5 6S 580Kv static thrust unexpected: {} N", rep.static_full_throttle.thrust_n);
        assert!(rep.static_full_throttle.rpm > 6000.0 && rep.static_full_throttle.rpm < 13000.0);
        assert!(rep.cruise_point.total_efficiency > 0.35 && rep.cruise_point.total_efficiency < 0.85);
        assert!(rep.cruise_throttle_pct > 20.0 && rep.cruise_throttle_pct < 85.0);
    }
}
