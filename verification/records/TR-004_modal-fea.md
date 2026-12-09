# TR-004: Modal FEA of the board (CalculiX)

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Board | Rev B, 55 × 55 × 1.558 mm (JLC06161H-3313), 15.6 g populated (estimate) |
| Criterion | First modes not within ±20 % of a dominant excitation; know mode amplitude at the IMUs |
| Method | gmsh 4.8 quadratic shell mesh (10 517 nodes, 5 166 S6), CalculiX 2.17 `*FREQUENCY`; FR-4 E = 22 GPa, ν = 0.15, ρ 1.95 g/cm³; heavy parts as added mass over their courtyards (positions from the board file), rest smeared. Two mounts bracket reality: standoff annuli r ≤ 2.75 mm **clamped** (all DOF) and **pinned** (translations only). Script `../sim/modal_fea.py [clamped|pinned]` |
| Raw outputs | `../evidence/TR-004/{clamped,pinned}/` (mesh, `modal.inp`, `modal.dat`, `modal.frd`, `summary.txt`) |

| Mode | clamped f [Hz] | pinned f [Hz] | IMU amplitude U20 / U21 (of mode max) |
|---|---|---|---|
| 1 (drum) | **1315** | **1250** | **0.95 / 0.91** |
| 2 | 2069 | 1983 | 0.11 / 0.25 |
| 3 | 2090 | 2002 | 0.15 / 0.09 |
| 4 | 2374 | 2274 | 0.01 / 0.04 |
| 5 | 3414 | 3353 | 0.57 / 0.54 |
| 6 | 4702 | 4597 | 0.41 / 0.15 |

**Result.** First mode 1.25-1.32 kHz, a drum mode with both IMUs near its antinode. Versus F450 excitation (TR-002 table):
blade-pass ≤ 317 Hz and 2× blade-pass ≤ 634 Hz are clear (> 2×); **4× blade-pass at 80 % throttle on 4S ≈ 1.27 kHz falls on mode 1.**
The TR-002 plate estimate (576 Hz, point supports with free rotation) was conservative: the standoff contact area restrains the board strongly.

**Verdict: PASS with watch item.** No resonance with the dominant (1st/2nd blade-pass) excitation. Watch the 4th harmonic at high throttle on 4S.
**Follow-up:** TR-012 in-flight FFT (expect the IMU spectrum to show any ~1.25 kHz content first on both IMUs equally — mode-shape symmetry);
ArduPilot harmonic notch with 4 harmonics enabled (INS_HNTCH_HMNCS covering 1st-4th); IMU sampling ≥ 2 kHz so 1.3 kHz is not aliased.
**Research note:** both IMUs share mode 1 almost equally, so vendor diversity protects against sensor faults, not structural vibration — vibration must be handled mechanically/filtering.
