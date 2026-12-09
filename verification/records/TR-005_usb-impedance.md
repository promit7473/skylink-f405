# TR-005: USB D+/D− impedance on the JLC06161H-3313 stackup

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Criterion | Differential 90 Ω ± 15 % (76.5-103.5 Ω) |
| Method | (1) Hammerstad-Jensen microstrip with copper-thickness correction, IPC-2141A edge coupling — `../sim/impedance_analytic.py`; (2) **openEMS FDTD** (built from source, v0.0.36+) full-wave model of a 12 mm L1 microstrip over L2 GND with MSL ports, 0.3-2.5 GHz, ~100 k cells — `../sim/msl_openems.py` |
| Raw outputs | `../evidence/TR-005_analytic.txt`, `../evidence/TR-005_openems/` (per-width `z0.csv` with Z0(f), S11, S21; `summary.txt`) |

| Trace | Analytical (35 µm Cu + plating) | Analytical (zero-thickness) | openEMS (zero-thickness sheet) |
|---|---|---|---|
| 0.20 mm (USB) | 44.9 Ω | 50.3 Ω | **50.9 Ω** (50.4-51.1 across band) |
| 0.15 mm | 51.9 Ω | — | 60.0 Ω |

openEMS and the analytical model agree within 1.2 % for the same geometry, validating both. With real copper thickness the
0.2 mm line is ≈ 45 Ω, so the (loosely coupled) USB pair is **Zdiff ≈ 90-100 Ω**.

**Verdict: PASS** for USB Full-Speed (12 Mb/s). Pair skew (≈ 100 ps, TR-009) is irrelevant at FS edge rates (4-20 ns).
**Rev C requirement:** High-Speed USB (RV1106, modem, hub) needs a coupled 90 Ω pair (≈ 0.2 mm / 0.15 mm gap → 80-84 Ω here,
so use w ≈ 0.17 mm or wider gap; confirm with openEMS) and < 25 ps skew.
**Pending:** gerber2ems on the routed nets needs Python ≥ 3.12 (system has 3.10); set up a 3.12 environment + openEMS bindings for Rev C.
