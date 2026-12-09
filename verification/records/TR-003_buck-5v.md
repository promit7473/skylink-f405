# TR-003: 5 V buck (LMR33630B, 1.4 MHz) — power stage simulation

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Criterion | Output ripple < 30 mVpp; inductor peak well inside the switch current limit and L1 saturation (SRP5030T-2R2M Isat ≈ 9 A); set point 5.0 V ± 2 % |
| Method | ngspice 44.2 (built from source) switching simulation: ideal synchronous switches with Rds_on 75/55 mΩ, 1.4 MHz, loss-corrected duty; L1 2.2 µH / 21 mΩ; C6, C7 22 µF X5R derated to 14 µF at 5 V (ESR 3 mΩ, ESL 0.4 nH) + C8 5 µF; 3 A load; 2S-6S inputs. Set point from the feedback divider. Script `../sim/buck_ngspice.py` |
| Raw outputs | `../evidence/TR-003_buck/` (decks, logs, waveforms `wave_*.txt`, `summary.txt`); kicad-happy sub-circuit SPICE run in `../evidence/TR-003_spice/` |

| Vin | Duty | IL p-p | IL peak | Vout ripple |
|---|---|---|---|---|
| 7.0 V (2S) | 0.756 | 0.41 A | 3.22 A | 1.1 mVpp |
| 11.1 V (3S) | 0.475 | 0.90 A | 3.46 A | 3.0 mVpp |
| 16.8 V (4S) | 0.313 | 1.18 A | 3.61 A | 4.8 mVpp |
| 25.2 V (6S) | 0.209 | 1.37 A | 3.73 A | 6.6 mVpp |

Set point: V_REF 1.0 V × (1 + 100 k / 24.9 k) = **5.016 V**; ±1 % resistors + ±1 % reference → 4.92-5.11 V (±2 %).
Average Vout in the table (5.03-5.09 V) is a fixed-duty artefact; the real converter regulates in closed loop.

**Verdict: PASS** (ripple ≤ 6.6 mVpp, peak current 3.73 A, set point within ±2 %). kicad-happy sub-circuit SPICE: 2 pass, 0 fail (19 skipped by the tool).
**Not simulated:** loop stability / load-step response — TI does not publish the internal compensation, so this is a bench test
(TR-003 part 2: 0.2 → 2.5 A step with an electronic load, scope on C6; expect < 3 % deviation per TI's typical curves).
