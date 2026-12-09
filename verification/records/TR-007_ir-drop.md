# TR-007: DC power integrity (IR drop)

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Criterion | Supply-to-ground drop at every consumer < 2 % of the rail at worst-case load |
| Method | padne (atx, 2.5-D FEM over all 6 copper layers and vias, built from source) on a **copy** of the Rev B project with `!padne` directives (`../evidence/TR-007/directives.txt`). Sources: VBAT 25.2 V at J20/C1, +5 V at buck output cap C6, +3V3 at LDO U2. Loads: worst-case flight — 5 V rail 2.6 A (GPS 0.25, TELEM 0.3, RC 0.15, CAN 0.25 + xcvr 0.07, I2C 0.1, CAM 1.0, LDO in 0.45, sensor LDO 0.02), 3.3 V rail 0.6 A (MCU 0.12, ESP32 TX 0.35, SD 0.1, sensors), buck input 0.6 A. Script `../sim/ir_drop_padne.py` |
| Raw outputs | `../evidence/TR-007/` (`solution.padne`, `padne.log`, `summary.txt`) — open with `padne show solution.padne` |
| Solver | relative residual 4.2e-11 |

| Rail | Worst consumer | Drop |
|---|---|---|
| +5 V | J9 CAM (1 A) | **24.0 mV (0.48 %)**; all others 11-22 mV |
| +3V3 | U32 ESP32 (0.35 A) | **5.6 mV (0.17 %)**; MCU 3.0 mV |
| VBAT | U1 buck input | 16.4 mV (0.07 %) |

**Verdict: PASS** (worst 0.48 % vs 2 % budget). The +5V ring / +3V3 island plane on L5 plus solid GND on L2 carry the currents easily.
Notes: pads with a via in their centre (J21, L1.2, ESP32 thermal pad) cannot be padne terminals; adjacent pads were used (documented in the script).
