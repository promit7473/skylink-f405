# TR-006: 16 MHz HSE crystal — start-up margin and frequency accuracy

| Field | Value |
|---|---|
| Date | 2026-10-16 |
| Criterion | AN2867 gain margin ≥ 5; frequency error from load mismatch ≤ ±20 ppm (USB FS allows ±2500 ppm) |
| Method | ST AN2867 Pierce-oscillator equations. Crystal 3225 16 MHz CL 10 pF (ESR ≤ 60 Ω, C0 2 pF, Cm 4 fF assumed — replace with the purchased part's datasheet values); STM32F405 HSE gm 25 mA/V (startup, min). Stray (pin + trace) 3-5 pF. Script `../sim/crystal_an2867.py` |
| Raw output | `../evidence/TR-006_output.txt` |

| Result | Value |
|---|---|
| gm_crit (CL 10-12.5 pF, ESR 60 Ω) | 0.35-0.51 mA/V |
| Gain margin | **49-72** (≥ 5 required) — robust start-up |
| Pulling with the original 15 pF caps | −6.7 … −28.7 ppm (CL 10.5-12.5 pF) |
| Pulling with **12 pF** caps | +15 … −13 ppm (CL 9-11 pF, centred at 0 for 4 pF stray) |

**Verdict: PASS after change.** C30/C31 changed **15 pF → 12 pF C0G** (value only, same 0402 footprint) in `design.py`, schematic
(ERC 0) and board (DRC 0 / parity 0) on 2026-10-16.
**Follow-up (bench):** measure HSE frequency through MCO1 (PA8 is BUZZER_PWM — use the TIM input-capture / USB SOF method or a
frequency counter probe on OSC_OUT with a 10× low-capacitance probe) and confirm ≤ ±30 ppm total including crystal tolerance.
