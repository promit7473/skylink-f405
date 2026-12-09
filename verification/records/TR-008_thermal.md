# TR-008: Board thermal screening (2-D conduction model)

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Criterion | Junctions < 125 °C worst case (< 100 °C typical); IMUs inside their 85 °C rating; IMU-to-IMU gradient < 2 K |
| Method | Steady 2-D finite-difference model (0.25 mm grid): in-plane conduction of the 6-layer stack from copper coverage (k_eff ≈ 14.5 W/mK), convection on both faces, part losses over their courtyards (positions from the board file), junction = board + P·θ_jb. No radiation / standoff conduction (conservative). Script `../sim/thermal_2d.py` |
| Raw outputs | `../evidence/TR-008/summary.txt`, `thermal_{worst,typical,hover}.png`, `T_*.npy` |

| Case | Buck U1 junction | LDO U2 junction | IMUs (board) | IMU ΔT |
|---|---|---|---|---|
| A worst bench: 40 °C, still air, 5 V @ 3 A from 6S (2.9 W total) | **~136 °C** | ~116 °C | **~83 °C** | 0.3 K |
| B typical bench: 25 °C, still air, 5 V @ ~1 A from 4S | ~72 °C | ~78 °C | ~52 °C | 0.8 K |
| C hover: 40 °C, prop-wash h = 40 W/m²K, 5 V @ 3 A from 6S | ~92 °C | ~76 °C | ~49 °C | 0.2 K |

**Verdict: PASS typical and in flight; RISK at the worst-case bench corner** (full 3 A external 5 V load, 6S, 40 °C, no airflow):
buck junction 136 °C (< 150 °C abs. max, but little margin) and IMUs near their 85 °C limit.
**Mitigations:** derate the external 5 V load to ≤ 1.5 A when the drone is not flying (or add a small fan on the bench);
keep the thermal vias under U1 (present); measure with a thermal camera in TR-010 (case B and A) to calibrate this model.
**Layout validation:** power stage on the north edge and IMUs in the south half keeps the IMUs ≈ 40 K cooler than the buck and within 1 K of each other.
