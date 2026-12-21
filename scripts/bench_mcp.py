#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only OR LicenseRef-Citadel-Commercial
# Copyright (c) 2026 Mekserina Karaosmanoğlu. Dual-licensed under GNU AGPL-3.0-only OR Commercial License.
"""Reproducible latency, binary-size, and MCP tool-schema context benchmark for Citadel-Math."""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import asyncio
import json
import math
import platform
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import kmath_mcp  # noqa: E402


def _percentile(sorted_vals: List[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = math.ceil((pct / 100.0) * len(sorted_vals)) - 1
    idx = max(0, min(len(sorted_vals) - 1, idx))
    return sorted_vals[idx]


def _bench(fn: Callable[[], Any], iterations: int = 30, warmup: int = 2) -> Dict[str, Any]:
    for _ in range(warmup):
        fn()
    samples_ms: List[float] = []
    for _ in range(iterations):
        t0 = time.perf_counter()
        fn()
        samples_ms.append((time.perf_counter() - t0) * 1000.0)
    samples_ms.sort()
    return {
        "n": iterations,
        "p50_ms": round(_percentile(samples_ms, 50), 2),
        "p95_ms": round(_percentile(samples_ms, 95), 2),
        "p99_ms": round(_percentile(samples_ms, 99), 2),
    }


def _schema_stats(profile_name: str) -> Dict[str, Any]:
    server = kmath_mcp.build_mcp_server(profile_name)
    tools = asyncio.run(server.list_tools())
    serialized = json.dumps([t.model_dump(mode="json") for t in tools], ensure_ascii=False)
    n_chars = len(serialized)
    n_bytes = len(serialized.encode("utf-8"))
    return {
        "profile": profile_name,
        "tools": len(tools),
        "chars": n_chars,
        "bytes": n_bytes,
        "est_tokens": round(n_chars / 4.0),
    }


def main() -> None:
    rust_bin, searched = kmath_mcp.resolve_rust_bin()
    if not rust_bin:
        print(json.dumps({"error": "Rust binary not found", "searched": searched}, indent=2))
        sys.exit(1)

    bin_size_mb = round(os.path.getsize(rust_bin) / (1024.0 * 1024.0), 2)

    benchmarks = [
        ("kmath_constant", lambda: kmath_mcp.kmath_constant("c"), 30),
        ("kmath_dimension_check", lambda: kmath_mcp.kmath_dimension_check("kN", "kg * m / s^2"), 30),
        (
            "kmath_prove_identity",
            lambda: kmath_mcp.kmath_prove_identity("(x^2 - 1) / (x - 1)", "x + 1"),
            30,
        ),
        (
            "kmath_interval_eval",
            lambda: kmath_mcp.kmath_interval_eval(
                "(P * r) / t",
                '{"P":[390000,410000],"r":[1.795,1.805],"t":[0.0049,0.0051]}',
                "t",
            ),
            30,
        ),
        (
            "kmath_physical_bounds_check",
            lambda: kmath_mcp.kmath_physical_bounds_check(
                mass_kg=45000,
                velocity_ms=2400,
                exhaust_velocity_ms=3400,
                mass_flow_kg_s=280,
                thrust_n=952000,
                temp_hot_k=3200,
                temp_cold_k=300,
                efficiency=0.68,
            ),
            30,
        ),
        (
            "kmath_stress_check",
            lambda: kmath_mcp.kmath_stress_check(
                "mat_alli_2195",
                mass_kg=45000,
                g_load=4.5,
                max_q_pa=35000,
                radius_m=1.8,
                length_m=14.0,
                wall_thickness_mm=5.0,
                speed_ms=2400,
                tank_pressure_bar=4.0,
            ),
            30,
        ),
        (
            "kmath_buckingham_pi",
            lambda: kmath_mcp.kmath_buckingham_pi("r,E,rho,t", "r"),
            30,
        ),
        ("kmath_audit", lambda: kmath_mcp.kmath_audit(), 5),
    ]

    latencies = {}
    for name, fn, n in benchmarks:
        latencies[name] = _bench(fn, iterations=n, warmup=2)

    profiles = [_schema_stats(p) for p in ("core", "physics", "aerospace", "all")]
    all_bytes = next(p["bytes"] for p in profiles if p["profile"] == "all")
    for p in profiles:
        p["reduction_pct"] = round((1.0 - p["bytes"] / all_bytes) * 100.0, 1)

    sample_outputs = {
        "dimension_check": json.loads(kmath_mcp.kmath_dimension_check("kN", "kg * m / s^2")),
        "prove_identity": json.loads(kmath_mcp.kmath_prove_identity("(x^2 - 1) / (x - 1)", "x + 1")),
        "interval_eval": json.loads(
            kmath_mcp.kmath_interval_eval(
                "(P * r) / t",
                '{"P":[390000,410000],"r":[1.795,1.805],"t":[0.0049,0.0051]}',
                "t",
            )
        ),
    }

    report = {
        "environment": {
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python": platform.python_version(),
            "rust_bin_name": os.path.basename(rust_bin),
            "rust_bin_mb": bin_size_mb,
        },
        "latencies": latencies,
        "profiles": profiles,
        "sample_outputs": sample_outputs,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
